import csv
import io
import json
import logging
from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional

from .evidence import FinancialFactEvidence
from .historical import (
    HistoricalFilingSnapshot,
    Observation,
    ObservationStatus,
    derive_identity_from_evidence,
    _ev_base_key,
    _derive_context_signature,
    _first_unit_measure,
    _dim_key,
)
from .presentation_profile import load_merged_profile, PresentationProfile, ProfileRow, HierarchyEntry, StatementHierarchy

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class StatementLineItem:
    statement_section: Optional[str]
    label: Optional[str]
    source_concept_qname: str
    identity_id: str
    identity: Any
    observations: dict[int, Observation]


@dataclass(frozen=True, slots=True)
class StatementPanel:
    symbol: str
    basis: str
    audit_status: str
    years: tuple[int, ...]
    sections: tuple[str, ...]
    line_items: list[StatementLineItem]
    snapshot_metadata: tuple[dict, ...]
    hierarchy: Optional[dict[str, HierarchyEntry]] = None

    def to_hierarchical(self) -> Any:
        """Return the hierarchical view of this panel (Phase 5A)."""
        from .statement_hierarchy import build_hierarchical_panel
        return build_hierarchical_panel(self)


def _derive_context_signature_from_profile(
    profile_row: ProfileRow,
) -> str:
    """Derive a stable context signature from the profile's expected context class.
    
    For cross-year alignment, we use the profile's context_class (e.g., "full_financial_year")
    instead of the actual dates from evidence, which differ by year.
    """
    return f"duration|{profile_row.context_class}||||"


def _derive_identity_from_line_item_key(
    line_item_key: str,
    statement_section: Optional[str],
    dimensions: tuple[tuple[str, str, str, str, str], ...],
    unit_measure: Optional[str],
    profile_context_class: str,  # Changed from context_signature
) -> str:
    """Derive a stable identity_id from line_item_key instead of namespace-specific QName.
    
    This ensures the same identity across different taxonomy versions/years.
    """
    import hashlib
    
    # Use profile context class instead of actual context dates for cross-year alignment
    context_signature = f"duration|{profile_context_class}||||"
    
    # Canonical tuple using line_item_key instead of QName
    canonical: tuple = (
        statement_section or "",
        line_item_key,  # Use line_item_key instead of concept_qname
        "",  # namespace_uri - not used for cross-year identity
        line_item_key,  # local_name - use line_item_key
        dimensions,
        unit_measure or "",
        context_signature,
    )
    
    identity_id = hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False).encode("utf-8")
    ).hexdigest()
    
    return identity_id


def _create_identity_object(
    line_item_key: str,
    statement_section: Optional[str],
    dimensions: tuple[tuple[str, str, str, str, str], ...],
    unit_measure: Optional[str],
    profile_context_class: str,  # Changed from context_signature
) -> Any:
    """Create an identity object with line_item_key as the concept_qname.
    
    This is a simple object that mimics HistoricalLineItemIdentity but uses
    line_item_key for the concept fields.
    """
    from types import SimpleNamespace
    
    identity_id = _derive_identity_from_line_item_key(
        line_item_key, statement_section, dimensions, unit_measure, profile_context_class
    )
    context_signature = f"duration|{profile_context_class}||||"
    
    return SimpleNamespace(
        identity_id=identity_id,
        statement_section=statement_section,
        concept_qname=line_item_key,  # Use line_item_key as canonical concept
        namespace_uri="",
        local_name=line_item_key,
        dimensions=dimensions,
        unit_measure=unit_measure,
        context_signature=context_signature,
    )


def _passes_dimension_filter(ev: FinancialFactEvidence, profile_row: ProfileRow) -> bool:
    """Check if an evidence fact passes the profile row's dimension filter.
    
    Default filter (require_no_dimensions=True) excludes facts with any dimensions.
    """
    if not profile_row.dimension_filter:
        return True
    
    filter_dict = profile_row.dimension_filter
    
    # require_no_dimensions: if true, only facts with empty dimensions pass
    if filter_dict.get("require_no_dimensions", True):
        if ev.dimensions:
            return False
    
    # allowed_dimension_axes: only facts with these dimension axes pass
    allowed_axes = filter_dict.get("allowed_dimension_axes", [])
    if allowed_axes:
        ev_axes = {d.dimension_qname for d in ev.dimensions}
        if not ev_axes.issubset(set(allowed_axes)):
            return False
    
    # excluded_dimension_axes: facts with these axes are excluded
    excluded_axes = filter_dict.get("excluded_dimension_axes", [])
    if excluded_axes:
        ev_axes = {d.dimension_qname for d in ev.dimensions}
        if ev_axes.intersection(set(excluded_axes)):
            return False
    
    return True


def assemble_statement_panel(
    snapshots: list[HistoricalFilingSnapshot],
    period_class_filter: str | None = "full_financial_year",
    profile: "PresentationProfile | None" = None,
    hierarchy: "StatementHierarchy | None" = None,
) -> StatementPanel:
    """Assemble a statement panel from snapshots using a presentation profile.

    The profile provides the mapping from HTML labels to XBRL concepts and
    defines the statement structure. This works without requiring iXBRL
    presentation links, making it suitable for NSE filings which lack
    inline XBRL tags.

    Key feature: Uses line_item_key for cross-year identity alignment,
    so the same concept in different taxonomy versions gets the same identity.

    If no profile is provided, the common base Profit and Loss profile
    (profiles/common_indas_pl.json) is used as a safe default; callers that
    need a company-specific profile must pass one explicitly (e.g. via
    load_company_profile or load_merged_profile).

    If a hierarchy is provided, it will be validated against the profile and
    attached to the returned panel for hierarchical rendering.
    """
    if not snapshots:
        return StatementPanel(
            symbol="", basis="", audit_status="", years=(), sections=(), line_items=[],
            snapshot_metadata=(), hierarchy=None,
        )

    financial_years = tuple(sorted({s.financial_year for s in snapshots}))
    symbol = snapshots[0].symbol
    basis = snapshots[0].basis
    audit_status = snapshots[0].audit_status

    # Load the common base P&L profile if not provided.
    if profile is None:
        profile = load_merged_profile("profiles/common_indas_pl.json")

    hierarchy_map = None
    if hierarchy is not None:
        hierarchy.validate_against(profile)
        hierarchy_map = dict(hierarchy.by_key)

    # Build mappings from profile
    # profile_by_line_item_key: line_item_key -> ProfileRow (for data rows only)
    profile_by_line_item_key: dict[str, ProfileRow] = {}
    # qname_to_profile_rows: evidence QName -> list of ProfileRow (for finding profile row from evidence)
    qname_to_profile_rows: dict[str, list[ProfileRow]] = {}
    
    for row in profile.rows:
        if row.line_item_key:
            profile_by_line_item_key[row.line_item_key] = row
            if row.qname_map:
                for version, qname in row.qname_map.items():
                    qname_to_profile_rows.setdefault(qname, []).append(row)
            # Also support old concept_qnames for backward support
            for qname in row.concept_qnames:
                qname_to_profile_rows.setdefault(qname, []).append(row)

    # Collect unique identities from evidence, filtered by period_class_filter
    identity_map: dict[str, Any] = {}  # identity_id -> identity object
    label_map: dict[str, str] = {}  # identity_id -> label
    order_map: dict[str, tuple[str, int, str]] = {}  # identity_id -> (section, order, identity_id)
    sections_list = []

    for s in snapshots:
        if s.status != "OBSERVED":
            continue
        for ev in s.evidence:
            # Apply period_class_filter if specified
            if period_class_filter is not None and ev.period_class != period_class_filter:
                continue

            # Check if this concept is in our profile (by QName)
            if ev.qname not in qname_to_profile_rows:
                continue

            # Find the profile row whose context_class matches the evidence's period_class
            # (or the first one if no match)
            candidate_rows = qname_to_profile_rows[ev.qname]
            profile_row = None
            for r in candidate_rows:
                if r.context_class == ev.period_class:
                    profile_row = r
                    break
            if profile_row is None:
                # Fallback: use the first candidate
                profile_row = candidate_rows[0]
            assert profile_row is not None
            line_item_key = profile_row.line_item_key
            assert line_item_key is not None
            
            # Apply dimension_filter after period_class_filter
            if not _passes_dimension_filter(ev, profile_row):
                continue

            section = profile_row.statement_section or "Statement of Profit and Loss"

            # Derive identity using line_item_key (not ev.qname)
            # Use profile's context_class for cross-year alignment, not actual evidence dates
            profile_context_class = profile_row.context_class
            unit_measure = _first_unit_measure(ev)
            dims = _dim_key(ev.dimensions)
            
            identity_id = _derive_identity_from_line_item_key(
                line_item_key, section, dims, unit_measure, profile_context_class
            )

            if identity_id not in identity_map:
                identity_map[identity_id] = _create_identity_object(
                    line_item_key, section, dims, unit_measure, profile_context_class
                )
                label_map[identity_id] = profile_row.label
                # Use profile order for sorting
                order_map[identity_id] = (section, profile_row.order, identity_id)

    # Sort deterministically by profile order
    sorted_iids = sorted(
        identity_map.keys(),
        key=lambda iid: (
            order_map[iid][0] or "",
            order_map[iid][1],
            iid,
        )
    )

    # Build index: (snapshot.financial_year, identity_id) -> evidence
    year_ev_index: dict[int, dict[str, FinancialFactEvidence]] = {}
    for s in snapshots:
        if s.status != "OBSERVED":
            year_ev_index[s.financial_year] = {}
            continue
        
        ev_by_iid = {}
        for ev in s.evidence:
            # Apply period_class_filter if specified
            if period_class_filter is not None and ev.period_class != period_class_filter:
                continue

            # Check if this concept is in our profile
            if ev.qname not in qname_to_profile_rows:
                continue

# Find the profile row whose context_class matches the evidence's period_class
            candidate_rows = qname_to_profile_rows[ev.qname]
            profile_row = None
            for r in candidate_rows:
                if r.context_class == ev.period_class:
                    profile_row = r
                    break
            if profile_row is None:
                profile_row = candidate_rows[0]
            assert profile_row is not None
            line_item_key = profile_row.line_item_key
            assert line_item_key is not None
            
            # Apply dimension_filter after period_class_filter
            if not _passes_dimension_filter(ev, profile_row):
                continue

            section = profile_row.statement_section or "Statement of Profit and Loss"
            
            # Derive identity using line_item_key
            # Use profile's context_class for cross-year alignment
            profile_context_class = profile_row.context_class
            unit_measure = _first_unit_measure(ev)
            dims = _dim_key(ev.dimensions)
            
            identity_id = _derive_identity_from_line_item_key(
                line_item_key, section, dims, unit_measure, profile_context_class
            )
            ev_by_iid[identity_id] = ev
        
        year_ev_index[s.financial_year] = ev_by_iid

    line_items = []
    sections_list = []

    for iid in sorted_iids:
        identity = identity_map[iid]
        section = identity.statement_section
        if section and section not in sections_list:
            sections_list.append(section)

        # Find the line_item_key for this identity
        line_item_key = identity.concept_qname  # We stored line_item_key here

        obs_dict = {}
        for s in snapshots:
            fy = s.financial_year
            if s.status == "UNAVAILABLE":
                obs_dict[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=s.filing_id,
                    value=None,
                    raw_value=None,
                    status="UNAVAILABLE",
                    unit=None,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=s.xbrl_sha256,
                    period_class=None,
                    dimensions=None,
                    source_concept_qname=None,
                )
                continue

            # Find the evidence for this identity in this snapshot
            ev = None
            if fy in year_ev_index:
                ev = year_ev_index[fy].get(iid)

            if ev:
                obs_dict[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=s.filing_id,
                    value=ev.interpreted_value,
                    raw_value=ev.raw_value,
                    status="OBSERVED",
                    unit=identity.unit_measure,
                    source_ordinal=ev.source_ordinal,
                    evidence_id=ev.evidence_id,
                    xbrl_sha256=s.xbrl_sha256,
                    period_class=ev.period_class,
                    dimensions=identity.dimensions,
                    source_concept_qname=ev.qname,  # Store actual QName for provenance
                )
            else:
                obs_dict[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=s.filing_id,
                    value=None,
                    raw_value=None,
                    status="ABSENT",
                    unit=identity.unit_measure,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=s.xbrl_sha256,
                    period_class=None,
                    dimensions=identity.dimensions,
                    source_concept_qname=None,
                )

        line_items.append(
            StatementLineItem(
                statement_section=section,
                label=label_map[iid],
                source_concept_qname=line_item_key,  # Use line_item_key as canonical source
                identity_id=iid,
                identity=identity,
                observations=obs_dict,
            )
        )

    return StatementPanel(
        symbol=symbol,
        basis=basis,
        audit_status=audit_status,
        years=financial_years,
        sections=tuple(sections_list),
        line_items=line_items,
        snapshot_metadata=tuple(
            {
                "financial_year": s.financial_year,
                "period_end": s.period_end.isoformat(),
                "filing_id": s.filing_id,
                "symbol": s.symbol,
                "company_name": s.company_name,
                "basis": s.basis,
                "audit_status": s.audit_status,
                "submission_type": s.submission_type,
                "xbrl_url": s.xbrl_url,
                "xbrl_sha256": s.xbrl_sha256,
                "status": s.status,
                "evidence_count": len(s.evidence),
                "presentation_item_count": len(s.presentation.items) if s.presentation else 0,
                "presentation_link_count": len(s.presentation_links),
                "warnings": list(s.warnings),
            }
            for s in sorted(snapshots, key=lambda x: x.financial_year)
        ),
        hierarchy=hierarchy_map,
    )


def _with_display_columns(panel: StatementPanel) -> StatementPanel:
    """Decorate the panel with display_value strings (deferred import to avoid cycles)."""
    from .display_format import add_display_columns
    return add_display_columns(panel)


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return str(o)
        return super().default(o)


def panel_to_json(panel: StatementPanel) -> str:
    def _obs_to_dict(o: Observation) -> dict:
        return {
            "identity_id": o.identity_id,
            "financial_year": o.financial_year,
            "filing_id": o.filing_id,
            "value": str(o.value) if o.value is not None else None,
            "raw_value": o.raw_value,
            "display_value": o.display_value,
            "status": o.status,
            "unit": o.unit,
            "source_ordinal": o.source_ordinal,
            "evidence_id": o.evidence_id,
            "xbrl_sha256": o.xbrl_sha256,
            "period_class": o.period_class,
            "dimensions": o.dimensions,
            "source_concept_qname": o.source_concept_qname,
        }

    panel = _with_display_columns(panel)
    out = {
        "symbol": panel.symbol,
        "basis": panel.basis,
        "audit_status": panel.audit_status,
        "years": panel.years,
        "sections": panel.sections,
        "line_items": [
            {
                "statement_section": li.statement_section,
                "label": li.label,
                "source_concept_qname": li.source_concept_qname,
                "identity_id": li.identity_id,
                "observations": {str(y): _obs_to_dict(li.observations[y]) for y in panel.years},
            }
            for li in panel.line_items
        ],
        "snapshot_metadata": [dict(m) for m in panel.snapshot_metadata],
    }
    return json.dumps(out, cls=_DecimalEncoder, indent=2, ensure_ascii=False)


_CSV_COLUMNS: list[str] = [
    "identity_id",
    "statement_section",
    "local_name",
    "concept_qname",
    "namespace_uri",
    "unit_measure",
    "context_signature",
    "dimensions",
    "label",
    "financial_year",
    "status",
    "value",
    "raw_value",
    "display_value",
    "unit",
    "period_class",
    "source_ordinal",
    "evidence_id",
    "xbrl_sha256",
    "filing_id",
    "source_concept_qname",
]


def panel_to_csv(panel: StatementPanel) -> str:
    """Deterministic tabular projection of the panel.
    
    Nested structures are serialized as JSON-encoded strings within a single
    cell (dimensions) or pipe-delimited lists (unit measures). No information
    is silently discarded; empty fields become empty strings.
    """
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(_CSV_COLUMNS)
    panel = _with_display_columns(panel)
    for item in panel.line_items:
        identity = item.identity
        obs = item.observations
        for fy in panel.years:
            obs = item.observations.get(fy)
            if obs is None:
                continue
            row = [
                identity.identity_id,
                identity.statement_section or "",
                identity.local_name,
                identity.concept_qname,
                identity.namespace_uri,
                identity.unit_measure or "",
                identity.context_signature or "",
                json.dumps([list(d) for d in identity.dimensions], sort_keys=True, ensure_ascii=False),
                item.label or "",
                str(fy),
                obs.status,
                str(obs.value) if obs.value is not None else "",
                obs.raw_value or "",
                obs.display_value or "",
                obs.unit or "",
                obs.period_class or "",
                str(obs.source_ordinal) if obs.source_ordinal is not None else "",
                obs.evidence_id or "",
                obs.xbrl_sha256 or "",
                obs.filing_id or "",
                obs.source_concept_qname or "",
            ]
            writer.writerow(row)
    return buf.getvalue()


def panel_to_report(panel: StatementPanel) -> str:
    """Human-readable markdown report of the panel."""
    panel = _with_display_columns(panel)

    lines = []
    lines.append(f"# Financial Statement Panel: {panel.symbol}")
    lines.append(f"**Basis:** {panel.basis} | **Audit Status:** {panel.audit_status}")
    lines.append("")

    # Declare units and scale from observed facts (deterministic: profile order, then year order)
    has_inr = False
    has_inr_per_share = False
    for li in panel.line_items:
        for y in panel.years:
            obs = li.observations.get(y)
            if obs is not None and obs.status == "OBSERVED" and obs.unit:
                unit_lower = obs.unit.lower()
                if "inr" in unit_lower:
                    if "share" in unit_lower:
                        has_inr_per_share = True
                    else:
                        has_inr = True
    unit_parts = []
    if has_inr:
        unit_parts.append("INR")
    if has_inr_per_share:
        unit_parts.append("INR per share")
    unit_display = "; ".join(unit_parts) if unit_parts else "unknown"
    lines.append(f"**Unit:** {unit_display} — raw XBRL value, not lakhs/crores")
    lines.append("**Scale:** 1 (no scaling applied)")
    lines.append("")
    lines.append("DISCLAIMER: Values are raw XBRL facts. No canonical financial mapping has been applied.")
    lines.append("Concept names are observed local names, not financial labels.")
    lines.append("")
    
    years_header = " | ".join(f"FY{y} | FY{y} Display" for y in panel.years)

    for section in panel.sections:
        lines.append(f"## {section}")
        lines.append(f"| Label | Concept | {years_header} |")
        lines.append(f"|---|---|{'|'.join(['---'] * (len(panel.years) * 2))}|")

        section_items = [li for li in panel.line_items if li.statement_section == section]
        for li in section_items:
            row_vals = []
            for y in panel.years:
                obs = li.observations[y]
                if obs.status == "OBSERVED":
                    row_vals.append(str(obs.value))
                    row_vals.append(obs.display_value or "")
                elif obs.status == "ABSENT":
                    row_vals.append("-")
                    row_vals.append("-")
                else:
                    row_vals.append("N/A")
                    row_vals.append("N/A")
            
            label_clean = (li.label or "").replace("\n", " ").replace("|", " ")
            row_str = " | ".join(row_vals)
            # Show the line_item_key as concept, and actual QName in parentheses if different
            concept_display = li.source_concept_qname
            lines.append(f"| {label_clean} | `{concept_display}` | {row_str} |")
        lines.append("")

    return "\n".join(lines)
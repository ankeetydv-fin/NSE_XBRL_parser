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
)
from .presentation_profile import load_profile, PresentationProfile, ProfileRow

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


def assemble_statement_panel(
    snapshots: list[HistoricalFilingSnapshot],
    period_class_filter: str | None = "full_financial_year",
    profile: "PresentationProfile | None" = None,
) -> StatementPanel:
    """Assemble a statement panel from snapshots using a presentation profile.
    
    The profile provides the mapping from HTML labels to XBRL concepts and
    defines the statement structure. This works without requiring iXBRL
    presentation links, making it suitable for NSE filings which lack
    inline XBRL tags.
    """
    if not snapshots:
        return StatementPanel(
            symbol="", basis="", audit_status="", years=(), sections=(), line_items=[],
            snapshot_metadata=(),
        )

    financial_years = tuple(sorted({s.financial_year for s in snapshots}))
    symbol = snapshots[0].symbol
    basis = snapshots[0].basis
    audit_status = snapshots[0].audit_status

    # Load profile if not provided
    if profile is None:
        profile = load_profile("docs/tcs_consolidated_pl_profile.json")

    financial_years = tuple(sorted({s.financial_year for s in snapshots}))
    symbol = snapshots[0].symbol
    basis = snapshots[0].basis
    audit_status = snapshots[0].audit_status

    # Build concept_qname -> profile row mapping for fast lookup
    profile_by_qname: dict[str, ProfileRow] = {}
    for row in profile.rows:
        for qname in row.concept_qnames:
            if qname not in profile_by_qname:
                profile_by_qname[qname] = row

    # Collect unique identities from evidence, filtered by period_class_filter
    identity_map = {}
    label_map = {}
    order_map = {}
    sections_list = []

    # Collect all identities from evidence across all snapshots
    identity_map = {}
    label_map = {}
    order_map = {}

    for s in snapshots:
        if s.status != "OBSERVED":
            continue
        for ev in s.evidence:
            # Apply period_class_filter if specified
            if period_class_filter is not None and ev.period_class != period_class_filter:
                continue

            # Check if this concept is in our profile
            if ev.qname not in profile_by_qname:
                continue

            profile_row = profile_by_qname[ev.qname]
            section = profile_row.statement_section or "Statement of Profit and Loss"

            # No presentation links, so no duplicates from that source
            is_dup = False

            identity = derive_identity_from_evidence(ev, statement_section=section, include_ordinal=False)
            iid = identity.identity_id

            if iid not in identity_map:
                identity_map[iid] = identity
                label_map[iid] = profile_by_qname[ev.qname].label
                # Use profile order for sorting
                profile_order = next((r.order for r in profile.rows if ev.qname in r.concept_qnames), 999999)
                order_map[iid] = (identity.statement_section or "", profile_row.order, iid)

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
    year_ev_index: dict[int, dict[str, Any]] = {}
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
            if ev.qname not in profile_by_qname:
                continue

            profile_row = profile_by_qname[ev.qname]
            section = profile_row.statement_section or "Statement of Profit and Loss"
            is_dup = False
            
            identity = derive_identity_from_evidence(ev, statement_section=section, include_ordinal=False)
            iid = identity.identity_id
            ev_by_iid[iid] = ev
        
        year_ev_index[s.financial_year] = ev_by_iid

    # Sort deterministically by profile order
    sorted_iids = sorted(
        identity_map.keys(),
        key=lambda iid: (
            order_map[iid][0] or "",
            order_map[iid][1],
            iid,
        )
    )

    line_items = []
    sections_list = []

    for iid in sorted_iids:
        identity = identity_map[iid]
        section = identity.statement_section
        if section and section not in sections_list:
            sections_list.append(section)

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
                )

            line_items.append(
                StatementLineItem(
                    statement_section=section,
                    label=label_map[iid],
                    source_concept_qname=identity.concept_qname,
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
    )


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
            "status": o.status,
            "unit": o.unit,
            "source_ordinal": o.source_ordinal,
            "evidence_id": o.evidence_id,
            "xbrl_sha256": o.xbrl_sha256,
            "period_class": o.period_class,
            "dimensions": o.dimensions,
        }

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
    "unit",
    "period_class",
    "source_ordinal",
    "evidence_id",
    "xbrl_sha256",
    "filing_id",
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
                obs.unit or "",
                obs.period_class or "",
                str(obs.source_ordinal) if obs.source_ordinal is not None else "",
                obs.evidence_id or "",
                obs.xbrl_sha256 or "",
                obs.filing_id or "",
            ]
            writer.writerow(row)
    return buf.getvalue()


def panel_to_report(panel: StatementPanel) -> str:
    """Human-readable markdown report of the panel."""
    lines = []
    lines.append(f"# Financial Statement Panel: {panel.symbol}")
    lines.append(f"**Basis:** {panel.basis} | **Audit Status:** {panel.audit_status}")
    lines.append("")
    lines.append("DISCLAIMER: Values are raw XBRL facts. No canonical financial mapping has been applied.")
    lines.append("Concept names are observed local names, not financial labels.")
    lines.append("")
    
    years_header = " | ".join(f"FY{y}" for y in panel.years)
    sep_header = "|".join("---" for _ in panel.years)

    for section in panel.sections:
        lines.append(f"## {section}")
        lines.append(f"| Label | Concept | {years_header} |")
        lines.append(f"|---|---|{'|'.join(['---'] * len(panel.years))}|")

        section_items = [li for li in panel.line_items if li.statement_section == section]
        for li in section_items:
            row_vals = []
            for y in panel.years:
                obs = li.observations[y]
                if obs.status == "OBSERVED":
                    row_vals.append(str(obs.value))
                elif obs.status == "ABSENT":
                    row_vals.append("-")
                else:
                    row_vals.append("N/A")
            
            label_clean = (li.label or "").replace("\n", " ").replace("|", " ")
            row_str = " | ".join(row_vals)
            lines.append(f"| {label_clean} | `{li.source_concept_qname}` | {row_str} |")
        lines.append("")

    return "\n".join(lines)
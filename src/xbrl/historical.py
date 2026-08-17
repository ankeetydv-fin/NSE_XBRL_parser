"""Historical Financial Statement Assembly Layer.

Assembles a side-by-side multi-year panel of XBRL-reported financial facts
for a given company (symbol, basis, audit_status) across multiple Indian
financial years (April → March; e.g. FY2026 = 2025-04-01 → 2026-03-31).

Every cell in the panel is traceable to:

    NSE filing → XBRL URL → downloaded XML → SHA-256
    → RawFact → FinancialFactEvidence

Hard boundaries (plan §2):
  - No canonical mapping ("Revenue", "PAT", "EBITDA" etc.).
  - No statement reconstruction from raw XBRL alone.
  - No calculations or ratios.
  - No LLM or semantic inference.
  - No taxonomy required.
  - Missing values are None with status ABSENT or UNAVAILABLE, never 0.
  - Decimal only; zero float anywhere in this module.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import logging
from dataclasses import dataclass
from datetime import date
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Literal, Optional

from .evidence import (
    EvidenceGenerationError,
    FilingMetadata,
    FinancialFactEvidence,
    build_evidence,
)
from .ixbrl_presentation import (
    IXBRLExtractionResult,
    PresentationLineItem,
    download_ixbrl,
    extract_presentation,
)
from .resolver import ResolvedExtraction, extract_and_resolve

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Literal status / match types
# ---------------------------------------------------------------------------

ObservationStatus = Literal["OBSERVED", "ABSENT", "UNAVAILABLE"]
MatchType = Literal["CONCEPT_AND_CONTEXT", "CONCEPT_ONLY", "CONCEPT_AND_DIMENSIONS"]
MatchConfidence = Literal["HIGH", "LOW"]


# ===========================================================================
# Low-level helpers (no side effects, no network, no float)
# ===========================================================================


def fy_period_end(financial_year: int) -> date:
    """Return the last day of the given Indian financial year.

    FY2026 (April 2025 – March 2026) → ``date(2026, 3, 31)``.
    """
    return date(financial_year, 3, 31)


def _derive_context_signature(ev: FinancialFactEvidence) -> str:
    """Stable context descriptor excluding the raw ``contextRef`` string.

    Built from period classification, period dates, and entity information.
    Two facts with identical semantic context and entity will share the same
    signature regardless of the raw context_id assigned by the XBRL generator.
    """
    parts: list[str] = [
        ev.period_type or "",
        ev.period_class or "",
        ev.start_date.isoformat() if ev.start_date else "",
        ev.end_date.isoformat() if ev.end_date else "",
        ev.instant.isoformat() if ev.instant else "",
        ev.entity_scheme or "",
        ev.entity_identifier or "",
    ]
    return "|".join(parts)


def _first_unit_measure(ev: FinancialFactEvidence) -> Optional[str]:
    """Return a stable, single unit descriptor for *ev*.

    - Simple unit: pipe-joined sorted measures, e.g. ``"iso4217:INR"``.
    - Divide unit: ``"DIVIDE:num/den"`` with sorted measures.
    - No unit: ``None``.

    No float.
    """
    if ev.unit_is_divide and (ev.unit_numerator or ev.unit_denominator):
        num = ",".join(sorted(ev.unit_numerator))
        den = ",".join(sorted(ev.unit_denominator))
        return f"DIVIDE:{num}/{den}"
    if ev.unit_measures:
        return "|".join(sorted(ev.unit_measures))
    return None


def _dim_key(
    dimensions: tuple,
) -> tuple[tuple[str, str, str, str, str], ...]:
    """Convert a DimensionEvidence tuple into a hashable, sorted key.

    Each element of the returned tuple is
    ``(dimension_qname, member_kind, member_qname, member_value, container)``.
    Sorting ensures canonical ordering regardless of XML declaration order.
    """
    rows: list[tuple[str, str, str, str, str]] = []
    for d in dimensions:
        rows.append((
            getattr(d, "dimension_qname", "") or "",
            getattr(d, "member_kind", "") or "",
            getattr(d, "member_qname", "") or "",
            getattr(d, "member_value", "") or "",
            getattr(d, "container", "") or "",
        ))
    return tuple(sorted(rows))


def _ev_base_key(ev: FinancialFactEvidence) -> str:
    """Deterministic JSON key for a fact's structural identity (no source_ordinal).

    Used to detect duplicates within a snapshot and to look up labels / sections
    from presentation links.
    """
    return json.dumps(
        (
            ev.qname,
            ev.namespace_uri,
            ev.local_name,
            _dim_key(ev.dimensions),
            _first_unit_measure(ev) or "",
            _derive_context_signature(ev),
        ),
        ensure_ascii=False,
    )


def _identity_base_key(identity: "HistoricalLineItemIdentity") -> str:
    """Reconstruct the base key from a HistoricalLineItemIdentity.

    Produces the same string as ``_ev_base_key`` for the same logical fact.
    """
    return json.dumps(
        (
            identity.concept_qname,
            identity.namespace_uri,
            identity.local_name,
            identity.dimensions,
            identity.unit_measure or "",
            identity.context_signature,
        ),
        ensure_ascii=False,
    )


def _parse_indian_number(text: str) -> Optional[Decimal]:
    """Parse an Indian comma-formatted number to Decimal.

    Handles:
    - ``"70,69,800.00"``  → ``Decimal("7069800.00")``
    - ``"(25,400.00)"``   → ``Decimal("-25400.00")``

    Returns ``None`` if parsing fails.  No float used.
    """
    if not text:
        return None
    s = text.strip()
    negative = False
    if s.startswith("(") and s.endswith(")"):
        negative = True
        s = s[1:-1].strip()
    s = s.replace(",", "")
    if not s:
        return None
    try:
        val = Decimal(s)
        return -val if negative else val
    except (InvalidOperation, ValueError):
        return None


# ===========================================================================
# Public data models
# ===========================================================================


@dataclass(frozen=True, slots=True)
class HistoricalLineItemIdentity:
    """Stable structural identity for one line item across financial years.

    The ``identity_id`` SHA-256 is derived from a canonical tuple that
    excludes mutable metadata (label, filing_id, source_ordinal, raw
    context_id).  Two facts from different filings that represent the same
    concept × context × dimensions × unit will share the same
    ``identity_id``.

    The canonical tuple (plan §5.1):
        (statement_section or "", concept_qname, namespace_uri, local_name,
         sorted_dimensions, unit_measure or "", context_signature)
    """

    identity_id: str
    """SHA-256 hex of the canonical tuple."""

    statement_section: Optional[str]
    """Statement section from iXBRL presentation, or None if XBRL-only."""

    concept_qname: str
    """Full Clark-notation QName, e.g. ``"{http://…}RevenueFromOperations"``."""

    namespace_uri: str
    local_name: str

    dimensions: tuple[tuple[str, str, str, str, str], ...]
    """Sorted (qname, kind, member_qname, member_value, container) tuples."""

    unit_measure: Optional[str]
    """Stable unit string from :func:`_first_unit_measure`."""

    context_signature: str
    """Stable context descriptor from :func:`_derive_context_signature`."""


@dataclass(frozen=True, slots=True)
class Observation:
    """One cell in the historical panel (plan §5.2).

    ``status`` governs the interpretation of ``value``:

    - ``OBSERVED``    — fact exists; ``value`` is a ``Decimal`` (may be zero).
    - ``ABSENT``      — identity is known from another year but no matching
                        fact was found for this year.
    - ``UNAVAILABLE`` — no XBRL was available for this year (download failed,
                        or no XBRL URL present).

    Missing is never zero.  ``value`` is ``None`` unless status is OBSERVED.
    """

    identity_id: str
    financial_year: int
    filing_id: Optional[str]
    value: Optional[Decimal]
    raw_value: Optional[str]
    status: ObservationStatus
    unit: Optional[str]
    source_ordinal: Optional[int]
    evidence_id: Optional[str]
    xbrl_sha256: Optional[str]
    period_class: Optional[str]
    dimensions: Optional[tuple[tuple[str, str, str, str, str], ...]]
    source_concept_qname: Optional[str] = None
    """The exact namespace-specific QName from the filing's taxonomy.
    Used for provenance. May differ across years for the same line_item_key."""

    display_value: Optional[str] = None
    """Human-readable display string set by :func:`display_format.add_display_columns`.

    Always ``None`` unless the observation is OBSERVED and the panel has been
    decorated. The raw ``value`` / ``raw_value`` fields are never modified.
    """


@dataclass(frozen=True, slots=True)
class PresentationLink:
    """Link between one iXBRL presentation item and one evidence fact (plan §7)."""

    presentation_item_order: int
    """``PresentationLineItem.order`` (document position)."""

    evidence_id: str
    """Linked :class:`FinancialFactEvidence` evidence_id."""

    match_type: MatchType
    confidence: MatchConfidence

    value_match: Optional[bool]
    """True = displayed value reconciles; False = mismatch; None = not checked."""


@dataclass(frozen=True, slots=True)
class HistoricalFilingSnapshot:
    """One financial year's complete data (plan §5.3)."""

    financial_year: int
    period_end: date
    filing_id: Optional[str]
    symbol: str
    company_name: str
    basis: str
    audit_status: str
    submission_type: Optional[str]
    xbrl_url: Optional[str]
    xbrl_sha256: Optional[str]

    evidence: tuple[FinancialFactEvidence, ...]
    """All Phase 3A evidence facts; empty tuple if XBRL is unavailable."""

    presentation: Optional[IXBRLExtractionResult]
    """iXBRL extraction result; None if not downloaded or not available."""

    presentation_links: tuple[PresentationLink, ...]
    """Links from presentation items to evidence facts."""

    status: ObservationStatus
    """OBSERVED if XBRL loaded successfully; UNAVAILABLE otherwise."""

    warnings: tuple[str, ...]
    """Non-fatal issues encountered while building this snapshot."""


@dataclass(frozen=True, slots=True)
class HistoricalLineItem:
    """One row in the historical panel (plan §5.4)."""

    identity: HistoricalLineItemIdentity

    label: Optional[str]
    """From the latest available iXBRL presentation; None if not available."""

    observations: dict[int, Observation]
    """Key = financial_year integer."""


@dataclass(frozen=True, slots=True)
class HistoricalPanel:
    """Final side-by-side multi-year panel (plan §5.4)."""

    symbol: str
    basis: str
    audit_status: str
    financial_years: tuple[int, ...]
    line_items: tuple[HistoricalLineItem, ...]

    snapshot_metadata: tuple[dict, ...]
    """Per-year filing metadata dicts (symbol, period_end, sha256, …)."""


@dataclass(frozen=True, slots=True)
class PanelBuildWarning:
    """Non-fatal issue during panel assembly."""

    code: str
    message: str
    financial_year: Optional[int] = None
    context: Optional[str] = None


@dataclass(frozen=True, slots=True)
class PanelBuildResult:
    """Return value of :func:`assemble_historical_panel`."""

    panel: HistoricalPanel
    warnings: tuple[PanelBuildWarning, ...]


# ===========================================================================
# Identity derivation
# ===========================================================================


def derive_identity_from_evidence(
    ev: FinancialFactEvidence,
    statement_section: Optional[str] = None,
    include_ordinal: bool = False,
) -> HistoricalLineItemIdentity:
    """Derive a stable :class:`HistoricalLineItemIdentity` from one evidence row.

    Args:
        ev:
            A :class:`FinancialFactEvidence` row.
        statement_section:
            Section string from iXBRL presentation when available;
            ``None`` for XBRL-only derivation (contributes ``""`` to hash).
        include_ordinal:
            If ``True``, ``source_ordinal`` is included in the identity hash
            to distinguish duplicate facts that cannot otherwise be told apart
            (e.g. RPT template repetitions within the same filing).
            When this is ``True`` for some years but not others, duplicate
            identities will not align across years — this is intentional per
            plan §9.3.

    Returns:
        A :class:`HistoricalLineItemIdentity` with a deterministic,
        run-independent ``identity_id``.
    """
    context_sig = _derive_context_signature(ev)
    unit_measure = _first_unit_measure(ev)
    dims = _dim_key(ev.dimensions)

    # Canonical tuple per plan §5.1
    canonical: tuple = (
        statement_section or "",
        ev.qname,
        ev.namespace_uri,
        ev.local_name,
        dims,
        unit_measure or "",
        context_sig,
    )
    if include_ordinal:
        canonical = canonical + (str(ev.source_ordinal),)

    identity_id = hashlib.sha256(
        json.dumps(canonical, ensure_ascii=False).encode("utf-8")
    ).hexdigest()

    return HistoricalLineItemIdentity(
        identity_id=identity_id,
        statement_section=statement_section,
        concept_qname=ev.qname,
        namespace_uri=ev.namespace_uri,
        local_name=ev.local_name,
        dimensions=dims,
        unit_measure=unit_measure,
        context_signature=context_sig,
    )


# ===========================================================================
# Presentation ↔ evidence linking  (plan §7)
# ===========================================================================


def _check_value_match(
    displayed: Optional[str],
    interpreted: Optional[Decimal],
) -> Optional[bool]:
    """Sanity-check: does the displayed value reconcile with XBRL interpreted value?

    Returns ``True`` (match), ``False`` (mismatch), or ``None`` (cannot compare).
    A mismatch does NOT break the link — the XBRL fact is authoritative.
    No float used.
    """
    if displayed is None or interpreted is None:
        return None
    parsed = _parse_indian_number(displayed)
    if parsed is None:
        return None
    return parsed == interpreted


def link_presentation_to_evidence(
    presentation_items: list[PresentationLineItem],
    evidence_list: list[FinancialFactEvidence],
) -> list[PresentationLink]:
    """Link iXBRL presentation rows to XBRL evidence facts (plan §7).

    Matching priority:
    1. ``concept_ref`` exactly equals ``evidence.qname`` (primary key).
       a. Also ``context_ref`` matches → CONCEPT_AND_CONTEXT, HIGH.
       b. Also ``unit_ref`` matches   → CONCEPT_AND_DIMENSIONS, HIGH.
       c. Concept only (single candidate) → CONCEPT_ONLY, LOW.
    2. For NSE pure-HTML filings (``concept_ref is None``): no reliable link
       is possible without concept identity.  Value-only matching is NOT
       performed (plan §7: "Never link solely by label similarity").

    A value-match sanity check is always attempted when possible but never
    blocks the link.

    Args:
        presentation_items:
            From :func:`ixbrl_presentation.extract_presentation`.
        evidence_list:
            From :func:`evidence.build_evidence`.

    Returns:
        List of :class:`PresentationLink` objects in presentation order.
        Items with no matching evidence produce no link (not an error).
    """
    if not presentation_items or not evidence_list:
        return []

    # Index evidence by qname for O(1) lookup
    concept_index: dict[str, list[FinancialFactEvidence]] = {}
    for ev in evidence_list:
        concept_index.setdefault(ev.qname, []).append(ev)

    links: list[PresentationLink] = []

    for item in presentation_items:
        if item.row_type not in ("data", "total"):
            continue

        if not item.concept_ref:
            # No concept identifier in HTML → no reliable link possible
            continue

        candidates = concept_index.get(item.concept_ref)
        if not candidates:
            continue

        # ── a. Concept + context ──────────────────────────────────────
        if item.context_ref:
            ctx_matched = [
                ev for ev in candidates
                if ev.context_ref == item.context_ref
            ]
            if ctx_matched:
                ev = ctx_matched[0]
                links.append(PresentationLink(
                    presentation_item_order=item.order,
                    evidence_id=ev.evidence_id,
                    match_type="CONCEPT_AND_CONTEXT",
                    confidence="HIGH",
                    value_match=_check_value_match(
                        item.displayed_value, ev.interpreted_value
                    ),
                ))
                continue

        # ── b. Concept + unit ─────────────────────────────────────────
        if item.unit_ref:
            unit_matched = [
                ev for ev in candidates
                if ev.unit_ref == item.unit_ref
            ]
            if unit_matched:
                ev = unit_matched[0]
                links.append(PresentationLink(
                    presentation_item_order=item.order,
                    evidence_id=ev.evidence_id,
                    match_type="CONCEPT_AND_DIMENSIONS",
                    confidence="HIGH",
                    value_match=_check_value_match(
                        item.displayed_value, ev.interpreted_value
                    ),
                ))
                continue

        # ── c. Concept only (unambiguous single candidate) ────────────
        if len(candidates) == 1:
            ev = candidates[0]
            links.append(PresentationLink(
                presentation_item_order=item.order,
                evidence_id=ev.evidence_id,
                match_type="CONCEPT_ONLY",
                confidence="LOW",
                value_match=_check_value_match(
                    item.displayed_value, ev.interpreted_value
                ),
            ))

    return links


# ===========================================================================
# Snapshot construction (plan §4)
# ===========================================================================


def _build_filing_metadata(
    symbol: str,
    company_name: str,
    period_end: date,
    basis: str,
    audit_status: str,
    xbrl_url: str,
    resolved: ResolvedExtraction,
) -> FilingMetadata:
    """Construct :class:`FilingMetadata` aligned with the resolved extraction.

    ``filing_id`` and ``source_xml_sha256`` are taken directly from
    *resolved* so they exactly match what :func:`evidence.build_evidence`
    expects (it validates both fields).
    """
    return FilingMetadata(
        filing_id=resolved.filing_id,
        symbol=symbol,
        company_name=company_name,
        period_end=period_end,
        basis=basis,
        audit_status=audit_status,
        xbrl_url=xbrl_url,
        source_xml_sha256=resolved.document_sha256,
        source_xml_path=str(resolved.path),
    )


def build_year_snapshot(
    symbol: str,
    basis: str,
    audit_status: str,
    financial_year: int,
    data_dir: "str | Path" = "data",
    verify_urls: bool = False,
    client: "object | None" = None,
) -> "tuple[Optional[HistoricalFilingSnapshot], list[str]]":
    """Build one year's :class:`HistoricalFilingSnapshot` (plan §4).

    Steps:
    1. Discover the NSE filing via Phase 1.
    2. Download XBRL via Phase 2A.
    3. Extract and resolve facts via Phase 2C/2D.
    4. Build Phase 3A evidence.
    5. Download and extract iXBRL presentation if URL available.
    6. Link presentation rows to evidence facts.

    Args:
        symbol: NSE symbol, e.g. ``"TCS"``.
        basis: ``"consolidated"`` or ``"standalone"``.
        audit_status: ``"audited"`` or ``"unaudited"``.
        financial_year: Indian FY end year, e.g. ``2026`` for FY2026.
        data_dir: Base directory for downloaded files.
        verify_urls: Whether to HEAD-probe the XBRL URL during discovery.
        client: Optional :class:`nse.client.NSEClient` instance.

    Returns:
        ``(snapshot, warnings)`` where *snapshot* is ``None`` only if filing
        discovery completely fails.  A download failure returns an
        ``UNAVAILABLE`` snapshot, not ``None``.

    Raises:
        RuntimeError: If the NSE modules cannot be imported at all.
    """
    warnings_out: list[str] = []
    period_end = fy_period_end(financial_year)
    data_dir = Path(data_dir)

    # ── Lazy-import NSE modules to avoid hard cross-package coupling ──
    try:
        from nse.discovery import find_filing as _find_filing  # type: ignore[import]
        from nse.downloader import download_xbrl as _download_xbrl  # type: ignore[import]
    except ImportError:
        try:
            from src.nse.discovery import find_filing as _find_filing  # type: ignore[import,no-redef]
            from src.nse.downloader import download_xbrl as _download_xbrl  # type: ignore[import,no-redef]
        except ImportError as exc:
            raise RuntimeError(
                f"NSE modules not importable (ensure 'src' is on PYTHONPATH): {exc}"
            ) from exc

    # ── 1. Filing discovery ────────────────────────────────────────────
    try:
        filing = _find_filing(
            symbol=symbol,
            period_end=period_end,
            basis=basis,
            audit_status=audit_status,
            client=client,
            verify_urls=verify_urls,
        )
    except Exception as exc:  # noqa: BLE001
        warnings_out.append(f"FY{financial_year}: Filing discovery failed: {exc}")
        return None, warnings_out

    company_name: str = getattr(filing, "company_name", symbol) or symbol
    submission_type: Optional[str] = getattr(filing, "submission_type", None)
    xbrl_url: Optional[str] = getattr(filing, "xbrl_url", None)
    ixbrl_url: Optional[str] = getattr(filing, "ixbrl_url", None)
    filing_id_hint = (
        f"{symbol}/{period_end.isoformat()}/{basis}/{audit_status}"
    )

    def _unavailable(msg: str) -> HistoricalFilingSnapshot:
        return HistoricalFilingSnapshot(
            financial_year=financial_year,
            period_end=period_end,
            filing_id=filing_id_hint,
            symbol=symbol,
            company_name=company_name,
            basis=basis,
            audit_status=audit_status,
            submission_type=submission_type,
            xbrl_url=xbrl_url,
            xbrl_sha256=None,
            evidence=(),
            presentation=None,
            presentation_links=(),
            status="UNAVAILABLE",
            warnings=tuple(warnings_out + [msg]),
        )

    # ── 2. XBRL download ───────────────────────────────────────────────
    try:
        dl_result = _download_xbrl(
            filing=filing,
            data_dir=data_dir,
            client=client,
        )
    except Exception as exc:  # noqa: BLE001
        warnings_out.append(f"FY{financial_year}: XBRL download failed: {exc}")
        return _unavailable(f"XBRL download failed: {exc}"), warnings_out

    xbrl_path = dl_result.file_path
    xbrl_sha256 = dl_result.sha256

    # ── 3. Phase 2C/2D extraction + resolution ─────────────────────────
    try:
        resolved = extract_and_resolve(xbrl_path, basis=basis)
    except Exception as exc:  # noqa: BLE001
        warnings_out.append(
            f"FY{financial_year}: XBRL extraction/resolution failed: {exc}"
        )
        return _unavailable(f"XBRL extraction failed: {exc}"), warnings_out

    # ── 4. Phase 3A evidence ───────────────────────────────────────────
    metadata = _build_filing_metadata(
        symbol=symbol,
        company_name=company_name,
        period_end=period_end,
        basis=basis,
        audit_status=audit_status,
        xbrl_url=xbrl_url or "",
        resolved=resolved,
    )
    try:
        evidence_tuple: tuple[FinancialFactEvidence, ...] = build_evidence(
            resolved, metadata
        )
    except EvidenceGenerationError as exc:
        warnings_out.append(
            f"FY{financial_year}: Evidence generation error (partial results): {exc}"
        )
        evidence_tuple = ()

    # ── 5. iXBRL download + presentation extraction ────────────────────
    ixbrl_result: Optional[IXBRLExtractionResult] = None
    if ixbrl_url:
        ixbrl_target = xbrl_path.parent / "ixbrl.html"
        try:
            ixbrl_path = download_ixbrl(url=ixbrl_url, target_path=ixbrl_target)
            ixbrl_result = extract_presentation(ixbrl_path)
            for w in ixbrl_result.warnings:
                warnings_out.append(
                    f"FY{financial_year} iXBRL [{w.code}]: {w.message}"
                )
        except Exception as exc:  # noqa: BLE001
            warnings_out.append(
                f"FY{financial_year}: iXBRL download/extraction failed: {exc}"
            )

    # ── 6. Link presentation to evidence ──────────────────────────────
    pres_items = list(ixbrl_result.items) if ixbrl_result else []
    pres_links = link_presentation_to_evidence(pres_items, list(evidence_tuple))

    snapshot = HistoricalFilingSnapshot(
        financial_year=financial_year,
        period_end=period_end,
        filing_id=resolved.filing_id,
        symbol=symbol,
        company_name=metadata.company_name,
        basis=basis,
        audit_status=audit_status,
        submission_type=submission_type,
        xbrl_url=xbrl_url,
        xbrl_sha256=xbrl_sha256,
        evidence=evidence_tuple,
        presentation=ixbrl_result,
        presentation_links=tuple(pres_links),
        status="OBSERVED",
        warnings=tuple(warnings_out),
    )
    logger.info(
        "build_year_snapshot: FY%d symbol=%s evidence=%d pres_items=%d links=%d warnings=%d",
        financial_year, symbol,
        len(evidence_tuple), len(pres_items), len(pres_links), len(warnings_out),
    )
    return snapshot, warnings_out


# ===========================================================================
# Panel construction  (plan §8)
# ===========================================================================


def build_historical_panel(
    snapshots: list[HistoricalFilingSnapshot],
) -> HistoricalPanel:
    """Assemble a :class:`HistoricalPanel` from per-year snapshots (plan §8).

    Algorithm:
    1. Compute which (concept × context × dims × unit) combinations are
       duplicated in *any* snapshot (those need ``source_ordinal`` in the
       identity hash for disambiguation).
    2. Build a stable section / label map from the **latest OBSERVED** snapshot's
       presentation links, keyed by structural base-key (not by evidence_id, which
       is filing-specific and changes each year).
    3. Derive a :class:`HistoricalLineItemIdentity` for every evidence fact in
       every OBSERVED snapshot, using consistent ``include_ordinal`` and
       ``statement_section`` across all years.
    4. For each identity × year, fill an :class:`Observation`.
    5. Sort line items deterministically (section → source_ordinal → qname).

    No semantic interpretation, no aggregation, no float.
    """
    if not snapshots:
        return HistoricalPanel(
            symbol="",
            basis="",
            audit_status="",
            financial_years=(),
            line_items=(),
            snapshot_metadata=(),
        )

    financial_years: tuple[int, ...] = tuple(
        sorted({s.financial_year for s in snapshots})
    )
    symbol = snapshots[0].symbol
    basis = snapshots[0].basis
    audit_status = snapshots[0].audit_status

    # ── Phase 1: compute global duplicate keys ─────────────────────────
    # A base_key is "duplicate" if it appears more than once within ANY
    # single snapshot's evidence list.
    global_key_counts: dict[str, int] = {}
    for s in snapshots:
        if s.status != "OBSERVED":
            continue
        local_counts: dict[str, int] = {}
        for ev in s.evidence:
            k = _ev_base_key(ev)
            local_counts[k] = local_counts.get(k, 0) + 1
        for k, cnt in local_counts.items():
            global_key_counts[k] = max(global_key_counts.get(k, 1), cnt)

    global_dup_keys: frozenset[str] = frozenset(
        k for k, v in global_key_counts.items() if v > 1
    )

    # ── Phase 2: build section / label maps from latest snapshot ───────
    latest: Optional[HistoricalFilingSnapshot] = max(
        (s for s in snapshots if s.status == "OBSERVED"),
        key=lambda s: s.financial_year,
        default=None,
    )

    base_key_section: dict[str, str] = {}   # base_key → statement_section
    base_key_label: dict[str, str] = {}     # base_key → label

    if latest is not None and latest.presentation and latest.presentation_links:
        ev_by_id: dict[str, FinancialFactEvidence] = {
            ev.evidence_id: ev for ev in latest.evidence
        }
        pres_by_order: dict[int, PresentationLineItem] = {
            item.order: item
            for item in latest.presentation.items
            if item.row_type in ("data", "total")
        }
        for link in latest.presentation_links:
            ev = ev_by_id.get(link.evidence_id)
            pres = pres_by_order.get(link.presentation_item_order)
            if ev is None or pres is None:
                continue
            bk = _ev_base_key(ev)
            if pres.statement_section and bk not in base_key_section:
                base_key_section[bk] = pres.statement_section
            if pres.label and bk not in base_key_label:
                base_key_label[bk] = pres.label

    # ── Phase 3: helper to derive identity consistently ────────────────
    def _identity_for(ev: FinancialFactEvidence) -> HistoricalLineItemIdentity:
        k = _ev_base_key(ev)
        is_dup = k in global_dup_keys
        section = base_key_section.get(k)
        return derive_identity_from_evidence(
            ev, statement_section=section, include_ordinal=is_dup
        )

    # Collect all identities (map: identity_id → HistoricalLineItemIdentity)
    # and the first source_ordinal seen (used for sorting).
    identity_map: dict[str, HistoricalLineItemIdentity] = {}
    order_map: dict[str, tuple[str, int]] = {}  # identity_id → (section, ordinal)

    for s in snapshots:
        if s.status != "OBSERVED":
            continue
        for ev in s.evidence:
            identity = _identity_for(ev)
            iid = identity.identity_id
            if iid not in identity_map:
                identity_map[iid] = identity
                order_map[iid] = (
                    identity.statement_section or "",
                    ev.source_ordinal,
                )

    # ── Phase 4: build per-year observation index ───────────────────────
    # Maps financial_year → {identity_id → [evidence_facts]}
    year_ev_index: dict[int, dict[str, list[FinancialFactEvidence]]] = {}
    for s in snapshots:
        ev_by_iid: dict[str, list[FinancialFactEvidence]] = {}
        if s.status == "OBSERVED":
            for ev in s.evidence:
                identity = _identity_for(ev)
                ev_by_iid.setdefault(identity.identity_id, []).append(ev)
        year_ev_index[s.financial_year] = ev_by_iid

    year_status: dict[int, ObservationStatus] = {
        s.financial_year: s.status for s in snapshots
    }
    year_sha256: dict[int, Optional[str]] = {
        s.financial_year: s.xbrl_sha256 for s in snapshots
    }
    year_filing_id: dict[int, Optional[str]] = {
        s.financial_year: s.filing_id for s in snapshots
    }

    # ── Phase 5: build line items ──────────────────────────────────────
    line_items: list[HistoricalLineItem] = []

    for iid, identity in identity_map.items():
        # Label: from presentation link (keyed by structural base_key)
        bk = _identity_base_key(identity)
        label = base_key_label.get(bk)

        observations: dict[int, Observation] = {}

        for fy in financial_years:
            snap_status = year_status.get(fy, "UNAVAILABLE")

            if snap_status == "UNAVAILABLE":
                observations[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=year_filing_id.get(fy),
                    value=None,
                    raw_value=None,
                    status="UNAVAILABLE",
                    unit=None,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=None,
                    period_class=None,
                    dimensions=None,
                    source_concept_qname=None,
                )
                continue

            ev_list = year_ev_index.get(fy, {}).get(iid, [])

            if ev_list:
                # Use fact with smallest source_ordinal as the canonical value.
                ev = min(ev_list, key=lambda e: e.source_ordinal)
                observations[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=year_filing_id.get(fy),
                    value=ev.interpreted_value,
                    raw_value=ev.raw_value,
                    status="OBSERVED",
                    unit=_first_unit_measure(ev),
                    source_ordinal=ev.source_ordinal,
                    evidence_id=ev.evidence_id,
                    xbrl_sha256=year_sha256.get(fy),
                    period_class=ev.period_class,
                    dimensions=_dim_key(ev.dimensions),
                    source_concept_qname=ev.qname,
                )
            else:
                # Identity known from another year but absent this year.
                observations[fy] = Observation(
                    identity_id=iid,
                    financial_year=fy,
                    filing_id=year_filing_id.get(fy),
                    value=None,
                    raw_value=None,
                    status="ABSENT",
                    unit=None,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=year_sha256.get(fy),
                    period_class=None,
                    dimensions=None,
                    source_concept_qname=None,
                )

        line_items.append(HistoricalLineItem(
            identity=identity,
            label=label,
            observations=observations,
        ))

    # ── Phase 6: deterministic sort ────────────────────────────────────
    # Primary: statement_section (alphabetical / "" sorts first).
    # Secondary: first source_ordinal seen for this identity.
    # Tertiary: concept_qname, context_signature.
    def _sort_key(item: HistoricalLineItem) -> tuple:
        section, ordinal = order_map.get(item.identity.identity_id, ("", 0))
        return (
            section,
            ordinal,
            item.identity.concept_qname,
            item.identity.context_signature,
        )

    line_items.sort(key=_sort_key)

    # ── Snapshot metadata ──────────────────────────────────────────────
    snap_meta: tuple[dict, ...] = tuple(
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
            "presentation_item_count": (
                len(s.presentation.items) if s.presentation else 0
            ),
            "presentation_link_count": len(s.presentation_links),
            "warnings": list(s.warnings),
        }
        for s in sorted(snapshots, key=lambda x: x.financial_year)
    )

    return HistoricalPanel(
        symbol=symbol,
        basis=basis,
        audit_status=audit_status,
        financial_years=financial_years,
        line_items=tuple(line_items),
        snapshot_metadata=snap_meta,
    )


# ===========================================================================
# Main assembly entry point  (plan §4)
# ===========================================================================


def assemble_historical_panel(
    symbol: str,
    basis: str,
    audit_status: str,
    financial_years: list[int],
    data_dir: "str | Path" = "data",
    verify_urls: bool = False,
    client: "object | None" = None,
) -> PanelBuildResult:
    """Discover, download, extract, and assemble a multi-year historical panel.

    This is the main entry point.  For each year in *financial_years* it
    calls :func:`build_year_snapshot`, then assembles all snapshots via
    :func:`build_historical_panel`.

    Args:
        symbol: NSE symbol, e.g. ``"TCS"``.
        basis: ``"consolidated"`` or ``"standalone"``.
        audit_status: ``"audited"`` or ``"unaudited"``.
        financial_years:
            List of Indian FY end years, e.g. ``[2022, 2023, 2024, 2025, 2026]``.
        data_dir: Base directory for downloaded files (default ``"data"``).
        verify_urls:
            Whether to HEAD-probe XBRL URLs during filing discovery.
        client:
            Optional :class:`nse.client.NSEClient` instance; a new one is
            created per year if not provided.

    Returns:
        :class:`PanelBuildResult` containing the assembled panel and any
        non-fatal warnings.  Never raises for individual year failures; those
        are captured as UNAVAILABLE snapshots.
    """
    all_warnings: list[PanelBuildWarning] = []
    snapshots: list[HistoricalFilingSnapshot] = []

    for fy in sorted(financial_years):
        snapshot, year_warnings = build_year_snapshot(
            symbol=symbol,
            basis=basis,
            audit_status=audit_status,
            financial_year=fy,
            data_dir=data_dir,
            verify_urls=verify_urls,
            client=client,
        )
        for w in year_warnings:
            all_warnings.append(PanelBuildWarning(
                code="SNAPSHOT_WARNING",
                message=w,
                financial_year=fy,
            ))
        if snapshot is not None:
            snapshots.append(snapshot)
        else:
            # Filing not found at all → synthetic UNAVAILABLE snapshot
            all_warnings.append(PanelBuildWarning(
                code="FILING_NOT_FOUND",
                message=(
                    f"FY{fy}: No filing located for {symbol!r} "
                    f"{basis} {audit_status}; year marked UNAVAILABLE."
                ),
                financial_year=fy,
            ))
            snapshots.append(HistoricalFilingSnapshot(
                financial_year=fy,
                period_end=fy_period_end(fy),
                filing_id=None,
                symbol=symbol,
                company_name=symbol,
                basis=basis,
                audit_status=audit_status,
                submission_type=None,
                xbrl_url=None,
                xbrl_sha256=None,
                evidence=(),
                presentation=None,
                presentation_links=(),
                status="UNAVAILABLE",
                warnings=tuple(year_warnings),
            ))

    panel = build_historical_panel(snapshots)
    logger.info(
        "assemble_historical_panel: symbol=%s basis=%s years=%s "
        "line_items=%d warnings=%d",
        symbol, basis, list(financial_years),
        len(panel.line_items), len(all_warnings),
    )
    return PanelBuildResult(panel=panel, warnings=tuple(all_warnings))


# ===========================================================================
# Serialisation helpers
# ===========================================================================


def _observation_to_dict(obs: Observation) -> dict:
    """Lossless dict projection of one Observation.

    ``value`` is encoded as ``str(Decimal)``; no JSON number conversion.
    No float.
    """
    return {
        "identity_id": obs.identity_id,
        "financial_year": obs.financial_year,
        "filing_id": obs.filing_id,
        "value": str(obs.value) if obs.value is not None else None,
        "raw_value": obs.raw_value,
        "status": obs.status,
        "unit": obs.unit,
        "source_ordinal": obs.source_ordinal,
        "evidence_id": obs.evidence_id,
        "xbrl_sha256": obs.xbrl_sha256,
        "period_class": obs.period_class,
        "dimensions": [list(d) for d in obs.dimensions] if obs.dimensions else None,
        "source_concept_qname": obs.source_concept_qname,
    }


def _identity_to_dict(identity: HistoricalLineItemIdentity) -> dict:
    return {
        "identity_id": identity.identity_id,
        "statement_section": identity.statement_section,
        "concept_qname": identity.concept_qname,
        "namespace_uri": identity.namespace_uri,
        "local_name": identity.local_name,
        "dimensions": [list(d) for d in identity.dimensions],
        "unit_measure": identity.unit_measure,
        "context_signature": identity.context_signature,
    }


def _line_item_to_dict(
    item: HistoricalLineItem,
    financial_years: tuple[int, ...],
) -> dict:
    return {
        "identity": _identity_to_dict(item.identity),
        "label": item.label,
        "observations": {
            str(fy): _observation_to_dict(item.observations[fy])
            for fy in financial_years
            if fy in item.observations
        },
    }


def panel_to_json(panel: HistoricalPanel, indent: int = 2) -> str:
    """Lossless JSON serialisation of the panel.

    - ``value`` fields are strings (``str(Decimal)``); no JSON number.
    - Keys are sorted; ``ensure_ascii=False``; deterministic across runs.
    - No float anywhere.
    """
    payload = {
        "symbol": panel.symbol,
        "basis": panel.basis,
        "audit_status": panel.audit_status,
        "financial_years": list(panel.financial_years),
        "line_item_count": len(panel.line_items),
        "line_items": [
            _line_item_to_dict(item, panel.financial_years)
            for item in panel.line_items
        ],
        "snapshot_metadata": [dict(m) for m in panel.snapshot_metadata],
    }
    return json.dumps(payload, indent=indent, sort_keys=True, ensure_ascii=False)


# CSV column order — deterministic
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


def panel_to_csv(panel: HistoricalPanel) -> str:
    """Deterministic tabular projection of the panel.

    One row per ``(line_item × financial_year)``.  Nested structures are
    JSON-encoded strings within a single cell.  Empty fields are empty strings.
    No float.
    """
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(_CSV_COLUMNS)

    for item in panel.line_items:
        ident = item.identity
        dims_json = json.dumps(
            [list(d) for d in ident.dimensions], ensure_ascii=False
        )
        for fy in panel.financial_years:
            obs = item.observations.get(fy)
            if obs is None:
                obs = Observation(
                    identity_id=ident.identity_id,
                    financial_year=fy,
                    filing_id=None,
                    value=None,
                    raw_value=None,
                    status="ABSENT",
                    unit=None,
                    source_ordinal=None,
                    evidence_id=None,
                    xbrl_sha256=None,
                    period_class=None,
                    dimensions=None,
                    source_concept_qname=None,
                )
            writer.writerow([
                ident.identity_id,
                ident.statement_section or "",
                ident.local_name,
                ident.concept_qname,
                ident.namespace_uri,
                ident.unit_measure or "",
                ident.context_signature,
                dims_json,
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
            ])

    return buf.getvalue()


def panel_to_report(panel: HistoricalPanel) -> str:
    """Human-readable side-by-side panel text.

    Displays XBRL local names (or iXBRL label if available) — never
    canonical financial statement labels invented by this code.
    Raw XBRL values are shown.

    Status suffixes: (A) = ABSENT, (U) = UNAVAILABLE.
    """
    years = panel.financial_years
    col_w = 20
    label_w = 52

    divider_len = label_w + col_w * len(years) + 2
    lines: list[str] = []

    lines.append("=" * divider_len)
    lines.append(
        f"{panel.symbol}  —  {panel.basis.capitalize()}"
        f"  —  {panel.audit_status.capitalize()}"
    )
    lines.append(
        "DISCLAIMER: Values are raw XBRL facts.  "
        "No canonical financial mapping has been applied.  "
        "Concept names are observed local names, not financial labels."
    )
    lines.append("=" * divider_len)

    # Header row
    header = f"{'Line item':<{label_w}}" + "".join(
        f"  FY{fy}" + " " * (col_w - 4 - len(str(fy)))
        for fy in years
    )
    lines.append(header)
    lines.append("-" * divider_len)

    for item in panel.line_items:
        display_name = (item.label or item.identity.local_name)[:label_w]
        row = f"{display_name:<{label_w}}"
        for fy in years:
            obs = item.observations.get(fy)
            if obs is None or obs.status == "ABSENT":
                cell = "(A)"
            elif obs.status == "UNAVAILABLE":
                cell = "(U)"
            elif obs.value is None and obs.raw_value is None:
                cell = "nil"
            elif obs.raw_value is not None:
                cell = obs.raw_value[: col_w - 2]
            else:
                cell = ""
            row += f"{cell:>{col_w}}"
        lines.append(row)

    lines.append("=" * divider_len)
    lines.append(
        f"Total line items: {len(panel.line_items)}  |  "
        f"Years: {', '.join('FY' + str(y) for y in years)}"
    )
    lines.append("Legend: (A) = ABSENT  (U) = UNAVAILABLE")
    return "\n".join(lines)

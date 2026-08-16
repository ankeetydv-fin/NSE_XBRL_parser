"""Generic XBRL 2.1 context parser.

Extracts entity, period, and dimension information from xbrli:context elements.
Supports instant, duration, forever, and unknown period types.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from .errors import XBRLParseError, XBRLStructureError
from .loader import XbrlDocument, resolve_qname
from .models import Context, DimensionMember, make_context_fingerprint, PeriodClass, DimensionMemberKind, DimensionContainer

XBRLI_NS = "http://www.xbrl.org/2003/instance"
XBRLDI_NS = "http://xbrl.org/2006/xbrldi"


@dataclass(slots=True)
class _ContextParseResult:
    context_id: str
    entity_scheme: Optional[str]
    entity_identifier: Optional[str]
    period_type: str
    period_class: PeriodClass
    ambiguity_note: Optional[str]
    instant: Optional[date]
    start_date: Optional[date]
    end_date: Optional[date]
    dimensions: list[DimensionMember]
    raw_xml_snippet: str


def _parse_date(text: str) -> Optional[date]:
    if not text:
        return None
    try:
        return date.fromisoformat(text.strip())
    except ValueError:
        return None


def _extract_context_snippet(doc: XbrlDocument, context_id: str) -> str:
    return doc.context_snippet_index.get(context_id, "")


def _classify_instant(instant_date: date, reporting_period_end: date) -> PeriodClass:
    """Classify an instant context according to the decision tree."""
    if instant_date == reporting_period_end:
        return "fy_end_instant"
    prev_fy_end = date(reporting_period_end.year - 1, reporting_period_end.month, reporting_period_end.day)
    if instant_date == prev_fy_end:
        return "previous_fy_end_instant"
    # Check if inside current FY (reporting_period_end - 1 year < instant < reporting_period_end)
    fy_start = date(reporting_period_end.year - 1, reporting_period_end.month, reporting_period_end.day)
    if fy_start < instant_date < reporting_period_end:
        return "interim_instant"
    # Check if inside previous FY
    prev_fy_start = date(reporting_period_end.year - 2, reporting_period_end.month, reporting_period_end.day)
    if prev_fy_start < instant_date < prev_fy_end:
        return "interim_instant"
    return "other_instant"


def _classify_duration(start: date, end: date, reporting_period_end: date | None) -> PeriodClass:
    """Classify a duration context according to the decision tree.

    Full-year 01-Apr -> 31-Mar spans are resolved relative to the filing's
    reporting_period_end: a span ending at reporting_period_end is the full
    financial year; a span ending one year earlier is the previous year duration.
    Without reporting_period_end these are conservatively not guessed.
    """
    # Full-year span 01-Apr -> 31-Mar (current or previous FY, resolved via reporting_period_end)
    if start.month == 4 and start.day == 1 and end.month == 3 and end.day == 31:
        if reporting_period_end is not None:
            if end == reporting_period_end:
                return "full_financial_year"
            prev_end = date(reporting_period_end.year - 1, reporting_period_end.month, reporting_period_end.day)
            if end == prev_end:
                return "previous_year_duration"
        return "other_duration"
    # Quarter
    if start.month == 4 and start.day == 1 and end.month == 6 and end.day == 30:
        return "quarter"
    if start.month == 7 and start.day == 1 and end.month == 9 and end.day == 30:
        return "quarter"
    if start.month == 10 and start.day == 1 and end.month == 12 and end.day == 31:
        return "quarter"
    if start.month == 1 and start.day == 1 and end.month == 3 and end.day == 31:
        return "quarter"
    # Year-to-date: starts 01-Apr, ends at a quarter boundary within the same FY (30-Sep or 31-Dec)
    if start.month == 4 and start.day == 1 and (end.month, end.day) in [(9, 30), (12, 31)]:
        return "year_to_date"
    return "other_duration"


def _parse_context_element(
    elem, nsmap: dict[str, str], doc: XbrlDocument, reporting_period_end: date | None = None
) -> Optional[_ContextParseResult]:
    context_id = elem.attrib.get("id")
    if not context_id:
        return None

    raw_snippet = _extract_context_snippet(doc, context_id)

    entity_scheme = None
    entity_identifier = None
    period_type: str = "unknown"
    period_class: PeriodClass = "unknown"
    instant = None
    start_date = None
    end_date = None
    dimensions: list[DimensionMember] = []

    # Track if we've seen entity and period for validation
    has_entity = False
    has_period = False

    for child in elem:
        if child.tag == f"{{{XBRLI_NS}}}entity":
            has_entity = True
            for echild in child:
                if echild.tag == f"{{{XBRLI_NS}}}identifier":
                    entity_scheme = echild.attrib.get("scheme")
                    entity_identifier = echild.text
        elif child.tag == f"{{{XBRLI_NS}}}period":
            has_period = True
            for pchild in child:
                if pchild.tag == f"{{{XBRLI_NS}}}instant":
                    period_type = "instant"
                    instant = _parse_date(pchild.text or "")
                    if instant is None:
                        period_type = "unknown"
                elif pchild.tag == f"{{{XBRLI_NS}}}startDate":
                    period_type = "duration"
                    start_date = _parse_date(pchild.text or "")
                    if start_date is None:
                        period_type = "unknown"
                elif pchild.tag == f"{{{XBRLI_NS}}}endDate":
                    period_type = "duration"
                    end_date = _parse_date(pchild.text or "")
                    if end_date is None:
                        period_type = "unknown"
                elif pchild.tag == f"{{{XBRLI_NS}}}forever":
                    period_type = "forever"
                    period_class = "forever"
        elif child.tag in (f"{{{XBRLI_NS}}}segment", f"{{{XBRLI_NS}}}scenario"):
            container: DimensionContainer = "segment" if child.tag.endswith("segment") else "scenario"
            for dim_elem in child:
                dim_attr = dim_elem.attrib.get("dimension")
                axis_qname = resolve_qname(dim_attr, nsmap) if dim_attr is not None else None
                if dim_attr is not None:
                    if dim_elem.tag.endswith("explicitMember"):
                        member_qname = resolve_qname(dim_elem.text or "", nsmap)
                        member_kind: DimensionMemberKind = "explicit"
                        member_value = None
                    else:
                        # typedMember: value lives in the child typed element's text
                        member_kind = "typed"
                        member_qname = None
                        typed_value = (dim_elem.text or "").strip()
                        if not typed_value:
                            for sub in dim_elem:
                                typed_value = (sub.text or "").strip()
                                if typed_value:
                                    break
                        member_value = typed_value
                    dimensions.append(
                        DimensionMember(
                            dimension_qname=resolve_qname(dim_attr, nsmap),
                            member_kind=member_kind,
                            member_qname=member_qname,
                            member_value=member_value,
                            container=container,
                            axis_qname=axis_qname,
                        )
                    )
                else:
                    # Element without dimension attr - treat as typed dimension
                    member_kind = "typed"
                    member_qname = None
                    member_value = (dim_elem.text or "").strip()
                    dimensions.append(
                        DimensionMember(
                            dimension_qname=resolve_qname(dim_elem.tag, nsmap),
                            member_kind=member_kind,
                            member_qname=member_qname,
                            member_value=member_value,
                            container=container,
                            axis_qname=None,
                        )
                    )

    # Validation: missing entity or period
    if not has_entity and entity_identifier is None:
        raise XBRLStructureError(f"Context {context_id}: missing entity")
    if not has_period:
        raise XBRLStructureError(f"Context {context_id}: missing period")

    # A duration requires both dates; otherwise it is malformed -> unknown
    if period_type == "duration" and not (start_date and end_date):
        period_type = "unknown"

    # Classify instant if we have a valid date
    ambiguity_note = None
    if period_type == "instant" and instant and reporting_period_end:
        period_class = _classify_instant(instant, reporting_period_end)
        if period_class == "other_instant":
            ambiguity_note = f"instant_date={instant.isoformat()}; falls outside current and previous FY"
    elif period_type == "instant":
        period_class = "other_instant"
        if instant:
            ambiguity_note = f"instant_date={instant.isoformat()}; no reporting_period_end for classification"

    # Classify duration if we have both dates
    if period_type == "duration" and start_date and end_date and reporting_period_end:
        period_class = _classify_duration(start_date, end_date, reporting_period_end)
        if period_class == "other_duration":
            ambiguity_note = f"start={start_date.isoformat()}, end={end_date.isoformat()}; does not align to FY/quarter/YTD boundaries"
    elif period_type == "duration":
        period_class = "other_duration"
        if start_date and end_date:
            ambiguity_note = f"start={start_date.isoformat()}, end={end_date.isoformat()}; no reporting_period_end for classification"

    # Sort dimensions for canonical fingerprint: (dim_qname, member_kind, member_qname/value, container)
    dimensions.sort(key=lambda d: (d.dimension_qname, d.member_kind, d.member_qname or "", d.member_value or "", d.container))

    return _ContextParseResult(
        context_id=context_id,
        entity_scheme=entity_scheme,
        entity_identifier=entity_identifier,
        period_type=period_type,
        period_class=period_class,
        ambiguity_note=ambiguity_note,
        instant=instant,
        start_date=start_date,
        end_date=end_date,
        dimensions=dimensions,
        raw_xml_snippet=raw_snippet,
    )


def parse_contexts(
    doc: XbrlDocument,
    nsmap: dict[str, str],
    reporting_period_end: date | None = None,
    basis: str | None = None,
) -> list[Context]:
    """Parse all xbrli:context elements from the document.

    Args:
        doc: XbrlDocument with root element
        nsmap: namespace prefix map
        reporting_period_end: filing's period end date for classification
        basis: caller-supplied basis hint (consolidated/standalone)
    """
    contexts = []
    seen_ids = set()
    ordinal = 0
    for elem in doc.root:
        if elem.tag == f"{{{XBRLI_NS}}}context":
            context_id = elem.attrib.get("id")
            if not context_id:
                continue
            if context_id in seen_ids:
                raise XBRLStructureError(f"Duplicate context ID: {context_id}")
            seen_ids.add(context_id)

            result = _parse_context_element(elem, nsmap, doc, reporting_period_end)
            if result:
                fingerprint, fingerprint_key = make_context_fingerprint(
                    Context(
                        context_id=result.context_id,
                        entity_scheme=result.entity_scheme,
                        entity_identifier=result.entity_identifier,
                        period_type=result.period_type,  # type: ignore
                        period_class=result.period_class,
                        instant=result.instant,
                        start_date=result.start_date,
                        end_date=result.end_date,
                        dimensions=tuple(result.dimensions),
                        fingerprint="",  # placeholder
                        fingerprint_key=(),  # placeholder
                        raw_xml_snippet=result.raw_xml_snippet,
                        source_ordinal=ordinal,
                        basis=basis,
                        ambiguity_note=None,
                    )
                )
                ctx = Context(
                    context_id=result.context_id,
                    entity_scheme=result.entity_scheme,
                    entity_identifier=result.entity_identifier,
                    period_type=result.period_type,  # type: ignore[arg-type]
                    period_class=result.period_class,
                    instant=result.instant,
                    start_date=result.start_date,
                    end_date=result.end_date,
                    dimensions=tuple(result.dimensions),
                    fingerprint=fingerprint,
                    fingerprint_key=fingerprint_key,
                    raw_xml_snippet=result.raw_xml_snippet,
                    source_ordinal=ordinal,
                    basis=basis,
                    ambiguity_note=result.ambiguity_note,
                )
                contexts.append(ctx)
                ordinal += 1
    return contexts
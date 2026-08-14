"""Generic XBRL 2.1 context parser.

Extracts entity, period, and dimension information from xbrli:context elements.
Supports instant, duration, forever, and unknown period types.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from typing import Optional

from .errors import XBRLParseError
from .loader import XbrlDocument, resolve_qname
from .models import Context, DimensionMember, make_context_fingerprint

XBRLI_NS = "http://www.xbrl.org/2003/instance"
XBRLDI_NS = "http://xbrl.org/2006/xbrldi"


@dataclass(slots=True)
class _ContextParseResult:
    context_id: str
    entity_scheme: Optional[str]
    entity_identifier: Optional[str]
    period_type: str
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
    raw = doc.path.read_text(encoding="utf-8", errors="replace")
    import re
    # Find the context element with this id
    pattern = rf'<xbrli:context[^>]*id="{re.escape(context_id)}"[^>]*>.*?</xbrli:context>'
    m = re.search(pattern, raw, re.DOTALL)
    if m:
        return m.group(0)
    # Fallback: search with namespace-qualified tag
    pattern2 = rf'<\w+:context[^>]*id="{re.escape(context_id)}"[^>]*>.*?</\w+:context>'
    m = re.search(pattern2, raw, re.DOTALL)
    return m.group(0) if m else ""


def parse_contexts(doc: XbrlDocument, nsmap: dict[str, str]) -> list[Context]:
    """Parse all xbrli:context elements from the document."""
    contexts = []
    ordinal = 0
    for elem in doc.root:
        if elem.tag == f"{{{XBRLI_NS}}}context":
            result = _parse_context_element(elem, nsmap, doc)
            if result:
                fingerprint, fingerprint_key = make_context_fingerprint(
                    Context(
                        context_id=result.context_id,
                        entity_scheme=result.entity_scheme,
                        entity_identifier=result.entity_identifier,
                        period_type=result.period_type,  # type: ignore
                        instant=result.instant,
                        start_date=result.start_date,
                        end_date=result.end_date,
                        dimensions=tuple(result.dimensions),
                        fingerprint="",  # placeholder
                        fingerprint_key=(),  # placeholder
                        raw_xml_snippet=result.raw_xml_snippet,
                        source_ordinal=ordinal,
                    )
                )
                ctx = Context(
                    context_id=result.context_id,
                    entity_scheme=result.entity_scheme,
                    entity_identifier=result.entity_identifier,
                    period_type=result.period_type,
                    instant=result.instant,
                    start_date=result.start_date,
                    end_date=result.end_date,
                    dimensions=tuple(result.dimensions),
                    fingerprint=fingerprint,
                    fingerprint_key=fingerprint_key,
                    raw_xml_snippet=result.raw_xml_snippet,
                    source_ordinal=ordinal,
                )
                contexts.append(ctx)
                ordinal += 1
    return contexts


def _parse_context_element(
    elem, nsmap: dict[str, str], doc: XbrlDocument
) -> Optional[_ContextParseResult]:
    context_id = elem.attrib.get("id")
    if not context_id:
        return None

    raw_snippet = _extract_context_snippet(doc, context_id)

    entity_scheme = None
    entity_identifier = None
    period_type: str = "unknown"
    instant = None
    start_date = None
    end_date = None
    dimensions: list[DimensionMember] = []

    for child in elem:
        if child.tag == f"{{{XBRLI_NS}}}entity":
            for echild in child:
                if echild.tag == f"{{{XBRLI_NS}}}identifier":
                    entity_scheme = echild.attrib.get("scheme")
                    entity_identifier = echild.text
        elif child.tag == f"{{{XBRLI_NS}}}period":
            for pchild in child:
                if pchild.tag == f"{{{XBRLI_NS}}}instant":
                    period_type = "instant"
                    instant = _parse_date(pchild.text or "")
                elif pchild.tag == f"{{{XBRLI_NS}}}startDate":
                    period_type = "duration"
                    start_date = _parse_date(pchild.text or "")
                elif pchild.tag == f"{{{XBRLI_NS}}}endDate":
                    period_type = "duration"
                    end_date = _parse_date(pchild.text or "")
                elif pchild.tag == f"{{{XBRLI_NS}}}forever":
                    period_type = "forever"
        elif child.tag in (f"{{{XBRLI_NS}}}segment", f"{{{XBRLI_NS}}}scenario"):
            for dim_elem in child:
                dim_attr = dim_elem.attrib.get("dimension")
                if dim_attr is not None:
                    if dim_elem.tag == f"{{{XBRLI_NS}}}explicitMember":
                        # Note: explicitMember is from XBRL Dimensions (xbrldi)
                        # The element tag might be xbrldi:explicitMember
                        pass
                    # Handle both xbrldi:explicitMember and any element with dimension attribute
                    member_qname = None
                    typed_value = None
                    if dim_elem.tag.endswith("explicitMember"):
                        member_qname = resolve_qname(dim_elem.text or "", nsmap)
                    else:
                        # typedMember: value lives in the child typed element's text,
                        # not on the typedMember element itself
                        typed_value = dim_elem.text or ""
                        if not typed_value:
                            for sub in dim_elem:
                                typed_value = sub.text or ""
                                if typed_value:
                                    break
                    dimensions.append(
                        DimensionMember(
                            dimension_qname=resolve_qname(dim_attr, nsmap),
                            member_qname=member_qname,
                            typed_value=typed_value,
                        )
                    )
                else:
                    # Element without dimension attr - treat as typed dimension
                    dimensions.append(
                        DimensionMember(
                            dimension_qname=resolve_qname(dim_elem.tag, nsmap),
                            member_qname=None,
                            typed_value=dim_elem.text or "",
                        )
                    )

    # Sort dimensions for canonical fingerprint
    dimensions.sort(key=lambda d: (d.dimension_qname, d.member_qname or "", d.typed_value or ""))

    return _ContextParseResult(
        context_id=context_id,
        entity_scheme=entity_scheme,
        entity_identifier=entity_identifier,
        period_type=period_type,
        instant=instant,
        start_date=start_date,
        end_date=end_date,
        dimensions=dimensions,
        raw_xml_snippet=raw_snippet,
    )
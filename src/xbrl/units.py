"""Generic XBRL 2.1 unit parser.

Extracts unit definitions from xbrli:unit elements.
Supports simple units and divide (numerator/denominator) units.
"""

from __future__ import annotations

from typing import Optional

from .errors import XBRLParseError
from .loader import XbrlDocument, resolve_qname
from .models import Unit, make_unit_fingerprint

XBRLI_NS = "http://www.xbrl.org/2003/instance"


def _extract_unit_snippet(doc: XbrlDocument, unit_id: str) -> str:
    raw = doc.path.read_text(encoding="utf-8", errors="replace")
    import re
    pattern = rf'<xbrli:unit[^>]*id="{re.escape(unit_id)}"[^>]*>.*?</xbrli:unit>'
    m = re.search(pattern, raw, re.DOTALL)
    if m:
        return m.group(0)
    pattern2 = rf'<\w+:unit[^>]*id="{re.escape(unit_id)}"[^>]*>.*?</\w+:unit>'
    m = re.search(pattern2, raw, re.DOTALL)
    return m.group(0) if m else ""


def parse_units(doc: XbrlDocument, nsmap: dict[str, str]) -> list[Unit]:
    """Parse all xbrli:unit elements from the document."""
    units = []
    ordinal = 0
    for elem in doc.root:
        if elem.tag == f"{{{XBRLI_NS}}}unit":
            unit = _parse_unit_element(elem, nsmap, doc)
            if unit:
                # _parse_unit_element already computes and sets fingerprint/fingerprint_key
                unit = Unit(
                    unit_id=unit.unit_id,
                    measures=unit.measures,
                    numerator=unit.numerator,
                    denominator=unit.denominator,
                    is_divide=unit.is_divide,
                    fingerprint=unit.fingerprint,
                    fingerprint_key=unit.fingerprint_key,
                    raw_xml_snippet=unit.raw_xml_snippet,
                    source_ordinal=ordinal,
                )
                units.append(unit)
                ordinal += 1
    return units


def _parse_unit_element(elem, nsmap: dict[str, str], doc: XbrlDocument) -> Optional[Unit]:
    unit_id = elem.attrib.get("id")
    if not unit_id:
        return None

    measures: list[str] = []
    numerator: list[str] = []
    denominator: list[str] = []
    is_divide = False

    for child in elem:
        if child.tag == f"{{{XBRLI_NS}}}measure":
            measures.append(resolve_qname(child.text or "", nsmap))
        elif child.tag == f"{{{XBRLI_NS}}}divide":
            is_divide = True
            for part in child:
                if part.tag == f"{{{XBRLI_NS}}}unitNumerator":
                    for m in part:
                        if m.tag == f"{{{XBRLI_NS}}}measure":
                            numerator.append(resolve_qname(m.text or "", nsmap))
                elif part.tag == f"{{{XBRLI_NS}}}unitDenominator":
                    for m in part:
                        if m.tag == f"{{{XBRLI_NS}}}measure":
                            denominator.append(resolve_qname(m.text or "", nsmap))

    # Build the Unit and compute fingerprint
    unit = Unit(
        unit_id=unit_id,
        measures=tuple(sorted(measures)),
        numerator=tuple(sorted(numerator)),
        denominator=tuple(sorted(denominator)),
        is_divide=is_divide,
        fingerprint="",  # placeholder
        fingerprint_key=(),
        raw_xml_snippet=_extract_unit_snippet(doc, unit_id),
        source_ordinal=0,
    )
    # Compute fingerprint for the newly created unit
    fingerprint, fingerprint_key = make_unit_fingerprint(unit)
    # Use object.__setattr__ to bypass frozen restriction
    object.__setattr__(unit, "fingerprint", fingerprint)
    object.__setattr__(unit, "fingerprint_key", fingerprint_key)
    return unit
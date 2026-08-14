"""Generic XBRL 2.1 fact extraction.

Extracts facts from the instance document preserving raw lexical values.
Handles numeric, text, and nil facts. Assigns deterministic ordinals.
"""

from __future__ import annotations

from decimal import Decimal, InvalidOperation
from typing import Optional

from .loader import XbrlDocument, resolve_qname
from .models import (
    Context,
    DimensionMember,
    RawFact,
    Unit,
    make_fact_id,
)

XBRLI_NS = "http://www.xbrl.org/2003/instance"
XSI_NS = "http://www.w3.org/2001/XMLSchema-instance"


def _is_structural_element(tag: str) -> bool:
    """Check if element is a structural XBRL element, not a fact."""
    structural = {
        f"{{{XBRLI_NS}}}context",
        f"{{{XBRLI_NS}}}unit",
        f"{{{XBRLI_NS}}}schemaRef",
        f"{{{XBRLI_NS}}}linkbaseRef",
        f"{{{XBRLI_NS}}}roleRef",
        f"{{{XBRLI_NS}}}footnoteLink",
        f"{{{XBRLI_NS}}}loc",
        f"{{{XBRLI_NS}}}definitionArc",
        f"{{{XBRLI_NS}}}presentationArc",
        f"{{{XBRLI_NS}}}calculationArc",
    }
    return tag in structural


def _extract_fact_snippet(doc_path, concept_qname: str, context_ref: str) -> Optional[str]:
    import re
    raw = doc_path.read_text(encoding="utf-8", errors="replace")
    local = concept_qname
    if local.startswith("{") and "}" in local:
        local = local[local.index("}") + 1:]
    pattern = rf'<\w+:{re.escape(local)}[^>]*contextRef="{re.escape(context_ref)}"[^>]*>.*?</\w+:{re.escape(local)}>'
    m = re.search(pattern, raw, re.DOTALL)
    return m.group(0) if m else None


def _compute_interpreted_value(raw_value: str, scale: str | None) -> Decimal | None:
    if not raw_value or raw_value.strip() == "":
        return None
    try:
        s = scale
        if s is None or s.strip() == "":
            scale_val = 0
        else:
            scale_val = int(s)
        return Decimal(raw_value.strip()) * (Decimal(10) ** Decimal(scale_val))
    except (InvalidOperation, ValueError):
        return None


def extract_facts(
    doc,
    contexts: dict[str, object],
    units: dict[str, object],
    filing_id: str,
) -> list:
    """Extract all facts from the instance document.

    Args:
        doc: XbrlDocument with root element
        contexts: dict mapping context_id -> Context
        units: dict mapping unit_id -> Unit
        filing_id: identifier for the filing

    Returns:
        List of RawFact objects
    """
    facts = []
    ordinal = 0

    # First pass: collect all fact-like elements with their ordinals
    fact_elements = []
    for child in doc.root:
        if "contextRef" in child.attrib and not _is_structural_element(child.tag):
            fact_elements.append((ordinal, child))
            ordinal += 1

    # Second pass: extract facts with resolved references
    for source_ordinal, elem in fact_elements:
        concept_qname = elem.tag
        if concept_qname.startswith("{") and "}" in concept_qname:
            namespace_uri = concept_qname[1:concept_qname.index("}")]
            local_name = concept_qname[concept_qname.index("}") + 1:]
        else:
            namespace_uri = ""
            local_name = concept_qname

        context_ref = elem.attrib.get("contextRef")
        unit_ref = elem.attrib.get("unitRef")
        decimals = elem.attrib.get("decimals")
        scale = elem.attrib.get("scale")
        sign = elem.attrib.get("sign")
        raw_value = elem.text if elem.text is not None else ""
        nil_attr = elem.attrib.get(f"{{{XSI_NS}}}nil")
        nil = nil_attr == "true"

        # Determine value type
        if nil:
            value_type = "nil"
            raw_value = ""
        elif unit_ref is not None:
            value_type = "numeric"
        else:
            value_type = "text"

        context = contexts.get(context_ref)
        unit = units.get(unit_ref) if unit_ref else None

        # Resolve dimensions from context
        dimensions = ()
        context_fp = None
        if context is not None:
            context_fp = context.fingerprint
            dimensions = context.dimensions

        unit_fp = None
        if unit is not None:
            unit_fp = unit.fingerprint

        lexical_negative = raw_value.strip().startswith("-") if raw_value else False

        interpreted_value = None
        if value_type == "numeric":
            interpreted_value = _compute_interpreted_value(raw_value, scale)

        fact_id = make_fact_id(
            filing_id=filing_id,
            concept_qname=concept_qname,
            context_ref=context_ref,
            unit_ref=unit_ref,
            decimals=decimals,
            scale=scale,
            sign=sign,
            raw_value=raw_value,
            source_ordinal=source_ordinal,
        )

        # Extract raw XML snippet
        raw_snippet = _extract_fact_snippet(doc.path, concept_qname, context_ref or "")

        fact = RawFact(
            fact_id=fact_id,
            filing_id=filing_id,
            concept_qname=concept_qname,
            namespace_uri=namespace_uri,
            local_name=local_name,
            raw_value=raw_value,
            value_type=value_type,
            context_ref=context_ref,
            context_fingerprint=context_fp,
            unit_ref=unit_ref,
            unit_fingerprint=unit_fp,
            decimals=decimals,
            scale=scale,
            sign=sign,
            nil=nil,
            dimensions=dimensions,
            interpreted_value=interpreted_value,
            lexical_negative=lexical_negative,
            source_element=local_name,
            source_line=None,
            source_ordinal=source_ordinal,
            raw_xml_snippet=raw_snippet,
        )
        facts.append(fact)

    return facts
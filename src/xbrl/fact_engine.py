"""Fact engine orchestrator with count validation.

Entry point for extracting facts from XBRL instance documents.
Performs independent count validation and raises on mismatch.
"""

from __future__ import annotations

from datetime import date
from pathlib import Path
from typing import Optional

from .contexts import parse_contexts
from .errors import XBRLParseError, XBRLStructureError
from .facts import extract_facts
from .loader import XbrlDocument, load_document, resolve_qname
from .models import (
    Context,
    DimensionMember,
    FactExtractionResult,
    ExtractionValidation,
    RawFact,
    Unit,
)
from .units import parse_units

XBRLI_NS = "http://www.xbrl.org/2003/instance"


def _count_xml_elements(doc: XbrlDocument) -> tuple[int, int, int]:
    """Count contexts, units, and fact-like elements directly from XML."""
    context_count = 0
    unit_count = 0
    fact_count = 0
    for child in doc.root:
        if child.tag == f"{{{XBRLI_NS}}}context":
            context_count += 1
        elif child.tag == f"{{{XBRLI_NS}}}unit":
            unit_count += 1
        elif "contextRef" in child.attrib:
            fact_count += 1
    return context_count, unit_count, fact_count


def _build_filing_id(path: Path) -> str:
    """Generate a filing identifier from the path."""
    # Path format: data/raw/nse/xbrl/<symbol>/<period>/<basis>/<audit>/<submission>/filing.xml
    parts = path.parts
    try:
        idx = parts.index("xbrl")
        return "/".join(parts[idx + 1 : -1])
    except ValueError:
        return path.stem


def _infer_reporting_period_end(contexts: list[Context]) -> Optional[date]:
    """Infer the reporting period end from contexts.

    Looks for 31-Mar instants and picks the maximum one as the current FY end.
    """
    from datetime import date
    march_31_instants = [
        ctx.instant for ctx in contexts
        if ctx.period_type == "instant" and ctx.instant and ctx.instant.month == 3 and ctx.instant.day == 31
    ]
    if march_31_instants:
        return max(march_31_instants)
    return None


def extract_document(
    path: str | Path,
    filing_id: Optional[str] = None,
    reporting_period_end: Optional[date] = None,
    basis: Optional[str] = None,
) -> FactExtractionResult:
    """Extract all facts from an XBRL instance document with validation.

    Args:
        path: Path to the XBRL instance XML file.
        filing_id: Optional filing identifier. If not provided, derived from path.
        reporting_period_end: Filing's period end date for period classification.
                              If not provided, inferred from contexts.
        basis: Caller-supplied basis hint (consolidated/standalone). Not inferred.

    Returns:
        FactExtractionResult with contexts, units, facts, and validation.

    Raises:
        XBRLParseError: Document is not well-formed XML.
        XBRLStructureError: Parsed counts don't match XML element counts.
    """
    from datetime import date
    doc = load_document(path)

    if filing_id is None:
        filing_id = _build_filing_id(doc.path)

    nsmap = doc.namespace_map

    # Parse contexts and units - first pass to get reporting_period_end if needed
    # We need to parse twice if reporting_period_end is not provided
    if reporting_period_end is None:
        # First pass without classification
        temp_contexts = parse_contexts(doc, nsmap, reporting_period_end=None, basis=basis)
        reporting_period_end = _infer_reporting_period_end(temp_contexts)

    # Final parse with classification
    contexts_list = parse_contexts(doc, nsmap, reporting_period_end=reporting_period_end, basis=basis)
    units_list = parse_units(doc, nsmap)

    # Assign ordinals and build lookup dicts
    contexts = {}
    for i, ctx in enumerate(contexts_list):
        # Recreate with updated ordinal
        ctx_with_ordinal = Context(
            context_id=ctx.context_id,
            entity_scheme=ctx.entity_scheme,
            entity_identifier=ctx.entity_identifier,
            period_type=ctx.period_type,
            period_class=ctx.period_class,
            instant=ctx.instant,
            start_date=ctx.start_date,
            end_date=ctx.end_date,
            dimensions=ctx.dimensions,
            fingerprint=ctx.fingerprint,
            fingerprint_key=ctx.fingerprint_key,
            raw_xml_snippet=ctx.raw_xml_snippet,
            source_ordinal=i,
            basis=ctx.basis,
            ambiguity_note=ctx.ambiguity_note,
        )
        contexts[ctx.context_id] = ctx_with_ordinal

    units = {}
    for i, unit in enumerate(units_list):
        from .models import Unit
        unit_with_ordinal = Unit(
            unit_id=unit.unit_id,
            measures=unit.measures,
            numerator=unit.numerator,
            denominator=unit.denominator,
            is_divide=unit.is_divide,
            fingerprint=unit.fingerprint,
            fingerprint_key=unit.fingerprint_key,
            raw_xml_snippet=unit.raw_xml_snippet,
            source_ordinal=i,
        )
        units[unit.unit_id] = unit_with_ordinal

    # Extract facts
    from .facts import extract_facts
    facts = extract_facts(doc, contexts, units, filing_id or _build_filing_id(doc.path))

    # Validation: independent count pass
    xml_ctx, xml_unit, xml_fact = _count_xml_elements(doc)
    mismatches = []
    if len(contexts) != xml_ctx:
        mismatches.append(
            f"context count mismatch: parsed={len(contexts)} xml={xml_ctx}"
        )
    if len(units) != xml_unit:
        mismatches.append(f"unit count mismatch: parsed={len(units)} xml={xml_unit}")
    if len(facts) != xml_fact:
        mismatches.append(f"fact count mismatch: parsed={len(facts)} xml={xml_fact}")

    validation = ExtractionValidation(
        xml_context_count=xml_ctx,
        xml_unit_count=xml_unit,
        xml_fact_count=xml_fact,
        mismatches=tuple(mismatches),
    )

    if mismatches:
        raise XBRLStructureError(
            "Count validation failed: " + "; ".join(mismatches),
            mismatches=mismatches,
        )

    return FactExtractionResult(
        filing_id=filing_id or _build_filing_id(doc.path),
        path=doc.path,
        document_sha256=doc.sha256,
        contexts=tuple(contexts.values()),
        units=tuple(units.values()),
        facts=tuple(facts),
        validation=validation,
    )
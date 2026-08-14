"""Deterministic reconnaissance collectors for XBRL instance documents.

Collects raw facts, contexts, units, dimensions and duplicate classification
without any canonical financial interpretation. Raw lexical values are
preserved exactly; numeric interpretation uses ``Decimal`` only.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal, InvalidOperation
from pathlib import Path

from .errors import XBRLParseError
from .fingerprint import context_fingerprint, unit_fingerprint
from .loader import XbrlDocument, load_document, resolve_qname

XBRLI_NS = "http://www.xbrl.org/2003/instance"
XBRLDI_NS = "http://xbrl.org/2006/xbrldi"
XBRL_LINKBASE_NS = "http://www.xbrl.org/2003/linkbase"
XLINK_NS = "http://www.w3.org/1999/xlink"


@dataclass
class ContextInfo:
    """A single ``xbrli:context`` element, semantically fingerprinted."""

    id: str
    entity_scheme: str | None
    entity_identifier: str | None
    period_type: str | None
    start_date: str | None
    end_date: str | None
    instant: str | None
    dimensions: tuple[tuple[str, str], ...]
    fingerprint: tuple


@dataclass
class UnitInfo:
    """A single ``xbrli:unit`` element."""

    id: str
    fingerprint: tuple
    divide: bool
    measures: tuple[str, ...] = ()
    numerator: tuple[str, ...] = ()
    denominator: tuple[str, ...] = ()


@dataclass
class FactInfo:
    """A raw fact exactly as written in the instance document."""

    concept: str
    context_ref: str
    context_fingerprint: tuple | None
    unit_ref: str | None
    unit_fingerprint: tuple | None
    decimals: str | None
    scale: int
    raw_value: str
    is_numeric: bool
    lexical_negative: bool
    sign_attribute: str | None

    @property
    def interpreted_value(self) -> Decimal | None:
        """Interpreted value = Decimal(raw) * 10**scale.

        ``decimals`` is a precision marker, never a multiplier. Returns
        None for non-numeric facts or if the lexical value is not a
        valid decimal.
        """
        if not self.is_numeric:
            return None
        try:
            return Decimal(self.raw_value.strip()) * (Decimal(10) ** Decimal(self.scale))
        except (InvalidOperation, ValueError):
            return None


@dataclass
class ReconReport:
    """Full reconnaissance output for one instance document."""

    document: XbrlDocument
    root_tag: str
    namespace_map: dict[str, str]
    schema_ref_href: str | None
    contexts: list[ContextInfo]
    units: list[UnitInfo]
    facts: list[FactInfo]
    concept_inventory: list[str]
    dimension_inventory: list[tuple[str, str]]
    exact_duplicates: list[dict]
    semantic_duplicates: list[dict]
    interpretation_failures: int

    @property
    def numeric_facts(self) -> list[FactInfo]:
        return [f for f in self.facts if f.is_numeric]

    @property
    def nonnumeric_facts(self) -> list[FactInfo]:
        return [f for f in self.facts if not f.is_numeric]

    @property
    def unique_context_fingerprints(self) -> set[tuple]:
        return {c.fingerprint for c in self.contexts}


def _parse_context(ctx_elem, nsmap: dict[str, str]) -> ContextInfo:
    cid = ctx_elem.attrib.get("id", "")

    entity = None
    for child in ctx_elem:
        if child.tag == f"{{{XBRLI_NS}}}entity":
            entity = child
            break

    entity_scheme = None
    entity_identifier = None
    if entity is not None:
        for child in entity:
            if child.tag == f"{{{XBRLI_NS}}}identifier":
                entity_scheme = child.attrib.get("scheme")
                entity_identifier = child.text

    period_type = None
    start_date = None
    end_date = None
    instant = None
    dimensions = []
    for child in ctx_elem:
        if child.tag == f"{{{XBRLI_NS}}}period":
            for p in child:
                if p.tag == f"{{{XBRLI_NS}}}instant":
                    period_type = "instant"
                    instant = p.text
                elif p.tag == f"{{{XBRLI_NS}}}startDate":
                    period_type = "duration"
                    start_date = p.text
                elif p.tag == f"{{{XBRLI_NS}}}endDate":
                    period_type = "duration"
                    end_date = p.text
        elif child.tag in (f"{{{XBRLI_NS}}}segment", f"{{{XBRLI_NS}}}scenario"):
            for dim_elem in child:
                dim_attr = dim_elem.attrib.get("dimension")
                if dim_attr is not None:
                    if dim_elem.tag == f"{{{XBRLDI_NS}}}explicitMember":
                        member = resolve_qname(dim_elem.text or "", nsmap)
                    elif dim_elem.tag == f"{{{XBRLDI_NS}}}typedMember":
                        member = dim_elem.text or ""
                    else:
                        member = dim_elem.text or resolve_qname(dim_elem.tag, nsmap)
                    dimensions.append((resolve_qname(dim_attr, nsmap), member))
                else:
                    dimensions.append((resolve_qname(dim_elem.tag, nsmap), dim_elem.text or ""))

    fp = context_fingerprint(
        entity_scheme,
        entity_identifier,
        period_type,
        start_date,
        end_date,
        instant,
        dimensions,
    )
    return ContextInfo(
        id=cid,
        entity_scheme=entity_scheme,
        entity_identifier=entity_identifier,
        period_type=period_type,
        start_date=start_date,
        end_date=end_date,
        instant=instant,
        dimensions=tuple(sorted(tuple(d) for d in dimensions)),
        fingerprint=fp,
    )


def _parse_unit(unit_elem, nsmap: dict[str, str]) -> UnitInfo:
    uid = unit_elem.attrib.get("id", "")
    divide = False
    measures = []
    numerator = []
    denominator = []
    for child in unit_elem:
        if child.tag == f"{{{XBRLI_NS}}}measure":
            measures.append(resolve_qname(child.text or "", nsmap))
        elif child.tag == f"{{{XBRLI_NS}}}divide":
            divide = True
            for part in child:
                if part.tag == f"{{{XBRLI_NS}}}unitNumerator":
                    for m in part:
                        if m.tag == f"{{{XBRLI_NS}}}measure":
                            numerator.append(resolve_qname(m.text or "", nsmap))
                elif part.tag == f"{{{XBRLI_NS}}}unitDenominator":
                    for m in part:
                        if m.tag == f"{{{XBRLI_NS}}}measure":
                            denominator.append(resolve_qname(m.text or "", nsmap))
    return UnitInfo(
        id=uid,
        fingerprint=unit_fingerprint(measures, divide, numerator, denominator),
        divide=divide,
        measures=tuple(measures),
        numerator=tuple(numerator),
        denominator=tuple(denominator),
    )


def recon_document(path: str | Path) -> ReconReport:
    """Run full reconnaissance on one XBRL instance document.

    Raises:
        XBRLParseError: the document is not well-formed XML.
    """
    doc = load_document(path)
    root = doc.root
    nsmap = doc.namespace_map

    if root.tag != f"{{{XBRLI_NS}}}xbrl":
        raise XBRLParseError(
            f"Root element is {root.tag}, expected {{http://www.xbrl.org/2003/instance}}xbrl",
            file_path=str(path),
        )

    contexts = []
    units = []
    facts = []
    schema_ref_href = None

    for elem in root:
        tag = elem.tag
        if tag == f"{{{XBRLI_NS}}}context":
            contexts.append(_parse_context(elem, nsmap))
        elif tag == f"{{{XBRLI_NS}}}unit":
            units.append(_parse_unit(elem, nsmap))
        elif tag == f"{{{XBRL_LINKBASE_NS}}}schemaRef":
            schema_ref_href = elem.attrib.get(f"{{{XLINK_NS}}}href")
        elif "contextRef" in elem.attrib:
            raw = elem.text if elem.text is not None else ""
            unit_ref = elem.attrib.get("unitRef")
            is_numeric = unit_ref is not None
            decimals = elem.attrib.get("decimals")
            scale_attr = elem.attrib.get("scale")
            scale = 0
            if scale_attr is not None:
                try:
                    scale = int(scale_attr)
                except ValueError:
                    scale = 0
            sign_attr = elem.attrib.get("sign")
            stripped = raw.strip()
            facts.append(
                FactInfo(
                    concept=tag,
                    context_ref=elem.attrib.get("contextRef", ""),
                    context_fingerprint=None,
                    unit_ref=unit_ref,
                    unit_fingerprint=None,
                    decimals=decimals,
                    scale=scale,
                    raw_value=raw,
                    is_numeric=is_numeric,
                    lexical_negative=stripped.startswith("-"),
                    sign_attribute=sign_attr,
                )
            )

    ctx_by_id = {c.id: c for c in contexts}
    unit_by_id = {u.id: u for u in units}

    interpretation_failures = 0
    for fact in facts:
        ctx = ctx_by_id.get(fact.context_ref)
        if ctx is not None:
            fact.context_fingerprint = ctx.fingerprint
        if fact.unit_ref is not None:
            u = unit_by_id.get(fact.unit_ref)
            if u is not None:
                fact.unit_fingerprint = u.fingerprint
        if fact.is_numeric and fact.interpreted_value is None:
            interpretation_failures += 1

    concept_inventory = sorted({f.concept for f in facts})
    dimension_inventory = sorted(
        {dim for c in contexts for dim in c.dimensions}
    )

    exact_duplicates, semantic_duplicates = _classify_duplicates(facts)

    return ReconReport(
        document=doc,
        root_tag=root.tag,
        namespace_map=nsmap,
        schema_ref_href=schema_ref_href,
        contexts=contexts,
        units=units,
        facts=facts,
        concept_inventory=concept_inventory,
        dimension_inventory=dimension_inventory,
        exact_duplicates=exact_duplicates,
        semantic_duplicates=semantic_duplicates,
        interpretation_failures=interpretation_failures,
    )


def _classify_duplicates(facts: list[FactInfo]) -> tuple[list[dict], list[dict]]:
    """Classify duplicate facts.

    Exact duplicate: same concept QName, context fingerprint, unit
    fingerprint, raw lexical value, decimals, scale and sign.

    Semantic duplicate: same concept and context fingerprint but differing
    raw lexical value, unit or decimals.
    """
    groups: dict[tuple, list[FactInfo]] = {}
    for fact in facts:
        if fact.context_fingerprint is None:
            continue
        groups.setdefault((fact.concept, fact.context_fingerprint), []).append(fact)

    exact = []
    semantic = []
    for (concept, ctx_fp), group in groups.items():
        if len(group) < 2:
            continue
        signatures = {}
        for f in group:
            sig = (
                f.unit_fingerprint,
                f.raw_value,
                f.decimals,
                f.scale,
                f.lexical_negative,
                f.sign_attribute,
            )
            signatures.setdefault(sig, []).append(f)
        for sig, members in signatures.items():
            if len(members) > 1:
                exact.append(
                    {
                        "concept": concept,
                        "context_fingerprint": ctx_fp,
                        "signature": sig,
                        "count": len(members),
                        "example_context_refs": [m.context_ref for m in members[:3]],
                    }
                )
        distinct_representation = {
            (f.unit_fingerprint, f.raw_value, f.decimals, f.scale) for f in group
        }
        if len(distinct_representation) > 1:
            semantic.append(
                {
                    "concept": concept,
                    "context_fingerprint": ctx_fp,
                    "distinct_representations": len(distinct_representation),
                    "count": len(group),
                    "example_raw_values": [f.raw_value for f in group[:3]],
                }
            )
    return exact, semantic
"""Phase 3A: Financial Fact Evidence Layer.

Transforms Phase 2D ResolvedFact representations into complete, auditable,
machine-readable FinancialFactEvidence records. Preserves all original XBRL
information and provenance. Assigns NO financial meaning.

Architectural boundary (docs/phase3a_design.md):
    Phase 3A = evidence layer
    Phase 3B = future semantic mapping
    Phase 3C/3D = future statement reconstruction
"""

from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from typing import Iterable, Optional

from .models import RawFact
from .resolver import ResolvedContext, ResolvedExtraction

ALLOWED_VALUE_TYPES = ("numeric", "text", "nil", "unknown")


class EvidenceGenerationError(ValueError):
    """Raised when a fact cannot be fully represented as evidence.

    Per docs/phase3a_design.md section 16, evidence generation fails loudly
    rather than emitting partial or incomplete evidence rows.
    """


@dataclass(frozen=True, slots=True)
class FilingMetadata:
    """Phase 2A filing metadata supplied to build_evidence().

    Must be passed explicitly (from Phase 2A metadata.json or a wrapper);
    never inferred from XML contents.
    """

    filing_id: str
    symbol: str
    company_name: str
    period_end: date
    basis: str
    audit_status: str
    xbrl_url: str
    source_xml_sha256: str
    source_xml_path: str


@dataclass(frozen=True, slots=True)
class DimensionEvidence:
    """One dimension-member pair with full structural preservation."""

    dimension_qname: str
    member_kind: str
    member_qname: Optional[str]
    member_value: Optional[str]
    raw_typed_value: Optional[str]
    container: str
    axis_qname: Optional[str]


@dataclass(frozen=True, slots=True)
class FinancialFactEvidence:
    """A single auditable evidence record for one XBRL fact.

    Carries the complete original XBRL information and provenance chain.
    No financial meaning is assigned.
    """

    evidence_id: str
    fact_id: str
    filing_id: str
    source_ordinal: int

    qname: str
    namespace_uri: str
    local_name: str

    raw_value: Optional[str]
    interpreted_value: Optional[Decimal]
    decimals: Optional[str]
    scale: Optional[str]
    nil: bool
    value_type: str

    context_ref: Optional[str]
    context_fingerprint: Optional[str]
    period_type: Optional[str]
    period_class: Optional[str]
    start_date: Optional[date]
    end_date: Optional[date]
    instant: Optional[date]

    entity_scheme: Optional[str]
    entity_identifier: Optional[str]

    dimensions: tuple[DimensionEvidence, ...]

    unit_ref: Optional[str]
    unit_fingerprint: Optional[str]
    unit_measures: tuple[str, ...]
    unit_numerator: tuple[str, ...]
    unit_denominator: tuple[str, ...]
    unit_is_divide: bool

    symbol: str
    company_name: str
    period_end: date
    basis: str
    audit_status: str
    xbrl_url: str
    source_xml_sha256: str
    source_xml_path: str

    raw_fact_xml: Optional[str]
    raw_context_xml: Optional[str]
    raw_unit_xml: Optional[str]


def _validate_metadata(metadata: FilingMetadata) -> None:
    missing = [
        name
        for name, value in (
            ("filing_id", metadata.filing_id),
            ("symbol", metadata.symbol),
            ("company_name", metadata.company_name),
            ("basis", metadata.basis),
            ("audit_status", metadata.audit_status),
            ("xbrl_url", metadata.xbrl_url),
            ("source_xml_sha256", metadata.source_xml_sha256),
            ("source_xml_path", metadata.source_xml_path),
        )
        if not value
    ]
    if missing:
        raise EvidenceGenerationError(
            "Missing required provenance metadata: " + ", ".join(missing)
        )


def _local_name_of(qname: str) -> str:
    if qname.startswith("{") and "}" in qname:
        return qname[qname.index("}") + 1 :]
    return qname.rsplit(":", 1)[-1]


def _inner_xml_until_close(text: str, pos: int, start_name: str) -> Optional[str]:
    """Verbatim inner XML of the element opened at `start_name`.

    `pos` is the character just after the start tag's closing '>'.
    Balanced-tag scan that respects comments, CDATA, processing
    instructions, and self-closing elements.
    """
    depth = 0
    n = len(text)
    i = pos
    while i < n:
        lt = text.find("<", i)
        if lt == -1 or lt + 1 >= n:
            return None
        nxt = text[lt + 1]
        if nxt == "/":
            gt = text.find(">", lt)
            if gt == -1:
                return None
            close_name = text[lt + 2 : gt].strip()
            if close_name:
                close_name = close_name.split(None, 1)[0]
            if depth == 0:
                return text[pos:lt] if close_name == start_name else None
            depth -= 1
            i = gt + 1
        elif nxt == "!":
            if text.startswith("<!--", lt):
                end = text.find("-->", lt)
                i = end + 3 if end != -1 else n
            elif text.startswith("<![CDATA[", lt):
                end = text.find("]]>", lt)
                i = end + 3 if end != -1 else n
            else:
                gt = text.find(">", lt)
                i = gt + 1 if gt != -1 else n
        elif nxt == "?":
            gt = text.find(">", lt)
            i = gt + 1 if gt != -1 else n
        else:
            gt = text.find(">", lt)
            if gt == -1:
                return None
            tag = text[lt + 1 : gt]
            if tag.endswith("/"):
                i = gt + 1
                continue
            depth += 1
            i = gt + 1
    return None


def _extract_typed_inner_xml(
    context_snippet: str,
    dimension_local: str,
    dimension_attr_local: Optional[str],
) -> Optional[str]:
    """Verbatim inner XML of the typed member for a dimension.

    Handles both lexical forms observed in the NSE corpus:
      - <PREFIX:typedMember dimension="P:Local">...</PREFIX:typedMember>
      - <P:Element dimension="P:Local">...</P:Element> (typed element
        carrying the dimension attribute directly)
      - <P:Element>...</P:Element> (typed element without a dimension
        attribute; matched by element local name)
    """
    pos = 0
    n = len(context_snippet)
    while pos < n:
        lt = context_snippet.find("<", pos)
        if lt == -1 or lt + 1 >= n:
            return None
        nxt = context_snippet[lt + 1]
        if nxt in ("/", "!", "?"):
            gt = context_snippet.find(">", lt)
            if gt == -1:
                return None
            pos = gt + 1
            continue
        gt = context_snippet.find(">", lt)
        if gt == -1:
            return None
        tag_text = context_snippet[lt + 1 : gt]
        if tag_text.endswith("/"):
            pos = gt + 1
            continue
        name = tag_text.split(None, 1)[0]
        if dimension_attr_local is not None:
            m = re.search(r'dimension\s*=\s*"([^"]*)"', tag_text)
            if m and m.group(1).split(":", 1)[-1] == dimension_attr_local:
                inner = _inner_xml_until_close(context_snippet, gt + 1, name)
                if inner is not None:
                    return inner
        else:
            local = name.split(":", 1)[-1]
            if local == dimension_local:
                inner = _inner_xml_until_close(context_snippet, gt + 1, name)
                if inner is not None:
                    return inner
        pos = gt + 1
    return None


def _build_dimensions(
    fact: RawFact, ctx: Optional[ResolvedContext]
) -> tuple[DimensionEvidence, ...]:
    if not fact.dimensions:
        return ()
    if ctx is None or not ctx.raw_xml_snippet:
        raise EvidenceGenerationError(
            f"Fact {fact.fact_id} has dimensions but its context "
            f"{fact.context_ref!r} has no raw XML snippet"
        )
    out = []
    for d in fact.dimensions:
        raw_typed_value = None
        if d.member_kind == "typed":
            attr_local = (
                _local_name_of(d.axis_qname) if d.axis_qname is not None else None
            )
            raw_typed_value = _extract_typed_inner_xml(
                ctx.raw_xml_snippet, _local_name_of(d.dimension_qname), attr_local
            )
            if raw_typed_value is None:
                raise EvidenceGenerationError(
                    f"Fact {fact.fact_id}: cannot recover typed member inner XML "
                    f"for dimension {d.dimension_qname} from context "
                    f"{fact.context_ref!r}"
                )
        out.append(
            DimensionEvidence(
                dimension_qname=d.dimension_qname,
                member_kind=d.member_kind,
                member_qname=d.member_qname,
                member_value=d.member_value,
                raw_typed_value=raw_typed_value,
                container=d.container,
                axis_qname=d.axis_qname,
            )
        )
    return tuple(out)


def build_evidence(
    resolved: ResolvedExtraction,
    metadata: FilingMetadata,
) -> tuple[FinancialFactEvidence, ...]:
    """Transform a Phase 2D ResolvedExtraction into evidence rows.

    One evidence row per ResolvedFact, ordered by source_ordinal.
    O(n) with respect to fact count; no disk I/O; no XML rescans.

    Raises:
        EvidenceGenerationError: any fact cannot be fully represented
            (unresolved context/unit, invalid Decimal, unsupported value
            type, provenance inconsistency).
    """
    _validate_metadata(metadata)
    if resolved.document_sha256 != metadata.source_xml_sha256:
        raise EvidenceGenerationError(
            "Provenance SHA-256 mismatch: resolved document is "
            f"{resolved.document_sha256}, metadata declares "
            f"{metadata.source_xml_sha256}"
        )

    ctx_map = {rc.context_id: rc for rc in resolved.contexts}
    unit_map = {u.unit_id: u for u in resolved.units}
    rows: list[FinancialFactEvidence] = []
    for rf in sorted(resolved.facts, key=lambda x: x.fact.source_ordinal):
        fact = rf.fact
        ctx = rf.resolved_context
        unit = rf.resolved_unit

        if fact.value_type not in ALLOWED_VALUE_TYPES:
            raise EvidenceGenerationError(
                f"Fact {fact.fact_id}: unsupported value type {fact.value_type!r}"
            )
        if fact.value_type == "numeric" and fact.interpreted_value is None:
            raise EvidenceGenerationError(
                f"Fact {fact.fact_id}: numeric fact without a valid interpreted "
                f"Decimal value (raw_value={fact.raw_value!r})"
            )
        if fact.context_ref is not None and ctx is None:
            raise EvidenceGenerationError(
                f"Fact {fact.fact_id}: unresolved context {fact.context_ref!r}"
            )
        if fact.unit_ref is not None and unit is None:
            raise EvidenceGenerationError(
                f"Fact {fact.fact_id}: unresolved unit {fact.unit_ref!r}"
            )
        if fact.filing_id != metadata.filing_id:
            raise EvidenceGenerationError(
                f"Fact {fact.fact_id}: filing_id {fact.filing_id!r} does not match "
                f"metadata filing_id {metadata.filing_id!r}"
            )

        raw_value = None if fact.nil else fact.raw_value
        dimensions = _build_dimensions(fact, ctx)

        rows.append(
            FinancialFactEvidence(
                evidence_id=fact.fact_id,
                fact_id=fact.fact_id,
                filing_id=fact.filing_id,
                source_ordinal=fact.source_ordinal,
                qname=fact.concept_qname,
                namespace_uri=fact.namespace_uri,
                local_name=fact.local_name,
                raw_value=raw_value,
                interpreted_value=fact.interpreted_value,
                decimals=fact.decimals,
                scale=fact.scale,
                nil=fact.nil,
                value_type=fact.value_type,
                context_ref=fact.context_ref,
                context_fingerprint=fact.context_fingerprint,
                period_type=ctx.period_type if ctx else None,
                period_class=ctx.period_class if ctx else None,
                start_date=ctx.start_date if ctx else None,
                end_date=ctx.end_date if ctx else None,
                instant=ctx.instant_date if ctx else None,
                entity_scheme=ctx.entity_scheme if ctx else None,
                entity_identifier=ctx.entity_identifier if ctx else None,
                dimensions=dimensions,
                unit_ref=fact.unit_ref,
                unit_fingerprint=fact.unit_fingerprint,
                unit_measures=unit.measures if unit else (),
                unit_numerator=unit.numerator if unit else (),
                unit_denominator=unit.denominator if unit else (),
                unit_is_divide=unit.is_divide if unit else False,
                symbol=metadata.symbol,
                company_name=metadata.company_name,
                period_end=metadata.period_end,
                basis=metadata.basis,
                audit_status=metadata.audit_status,
                xbrl_url=metadata.xbrl_url,
                source_xml_sha256=metadata.source_xml_sha256,
                source_xml_path=str(resolved.path),
                raw_fact_xml=fact.raw_xml_snippet,
                raw_context_xml=ctx.raw_xml_snippet if ctx else None,
                raw_unit_xml=unit.raw_xml_snippet if unit else None,
            )
        )
    return tuple(rows)


def _iso(value: Optional[date]) -> Optional[str]:
    return value.isoformat() if value is not None else None


def evidence_to_dict(evidence: FinancialFactEvidence) -> dict:
    """Deterministic dict projection of one evidence row (lossless)."""
    return {
        "evidence_id": evidence.evidence_id,
        "fact_id": evidence.fact_id,
        "filing_id": evidence.filing_id,
        "source_ordinal": evidence.source_ordinal,
        "qname": evidence.qname,
        "namespace_uri": evidence.namespace_uri,
        "local_name": evidence.local_name,
        "raw_value": evidence.raw_value,
        "interpreted_value": (
            str(evidence.interpreted_value)
            if evidence.interpreted_value is not None
            else None
        ),
        "decimals": evidence.decimals,
        "scale": evidence.scale,
        "nil": evidence.nil,
        "value_type": evidence.value_type,
        "context_ref": evidence.context_ref,
        "context_fingerprint": evidence.context_fingerprint,
        "period_type": evidence.period_type,
        "period_class": evidence.period_class,
        "start_date": _iso(evidence.start_date),
        "end_date": _iso(evidence.end_date),
        "instant": _iso(evidence.instant),
        "entity_scheme": evidence.entity_scheme,
        "entity_identifier": evidence.entity_identifier,
        "dimensions": [
            {
                "dimension_qname": d.dimension_qname,
                "member_kind": d.member_kind,
                "member_qname": d.member_qname,
                "member_value": d.member_value,
                "raw_typed_value": d.raw_typed_value,
                "container": d.container,
                "axis_qname": d.axis_qname,
            }
            for d in evidence.dimensions
        ],
        "unit_ref": evidence.unit_ref,
        "unit_fingerprint": evidence.unit_fingerprint,
        "unit_measures": list(evidence.unit_measures),
        "unit_numerator": list(evidence.unit_numerator),
        "unit_denominator": list(evidence.unit_denominator),
        "unit_is_divide": evidence.unit_is_divide,
        "symbol": evidence.symbol,
        "company_name": evidence.company_name,
        "period_end": _iso(evidence.period_end),
        "basis": evidence.basis,
        "audit_status": evidence.audit_status,
        "xbrl_url": evidence.xbrl_url,
        "source_xml_sha256": evidence.source_xml_sha256,
        "source_xml_path": evidence.source_xml_path,
        "raw_fact_xml": evidence.raw_fact_xml,
        "raw_context_xml": evidence.raw_context_xml,
        "raw_unit_xml": evidence.raw_unit_xml,
    }


def evidence_to_json(rows: Iterable[FinancialFactEvidence], indent: int = 2) -> str:
    """Lossless JSON serialization of evidence rows.

    interpreted_value is encoded as a string (str(Decimal)); no JSON number
    conversion occurs. Keys sorted; ensure_ascii=False; deterministic.
    """
    return json.dumps(
        [evidence_to_dict(e) for e in rows],
        indent=indent,
        sort_keys=True,
        ensure_ascii=False,
    )


_CSV_COLUMNS = [
    "evidence_id",
    "fact_id",
    "filing_id",
    "source_ordinal",
    "qname",
    "namespace_uri",
    "local_name",
    "raw_value",
    "interpreted_value",
    "decimals",
    "scale",
    "nil",
    "value_type",
    "context_ref",
    "context_fingerprint",
    "period_type",
    "period_class",
    "start_date",
    "end_date",
    "instant",
    "entity_scheme",
    "entity_identifier",
    "dimensions",
    "unit_ref",
    "unit_fingerprint",
    "unit_measures",
    "unit_numerator",
    "unit_denominator",
    "unit_is_divide",
    "symbol",
    "company_name",
    "period_end",
    "basis",
    "audit_status",
    "xbrl_url",
    "source_xml_sha256",
    "source_xml_path",
    "raw_fact_xml",
    "raw_context_xml",
    "raw_unit_xml",
]


def evidence_to_csv(rows: Iterable[FinancialFactEvidence]) -> str:
    """Deterministic tabular projection of evidence rows.

    Nested structures are serialized as JSON-encoded strings within a single
    cell (dimensions) or pipe-delimited lists (unit measures). No information
    is silently discarded; empty fields become empty strings.
    """
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(_CSV_COLUMNS)
    for evidence in rows:
        d = evidence_to_dict(evidence)
        row = []
        for col in _CSV_COLUMNS:
            if col == "dimensions":
                row.append(json.dumps(d["dimensions"], sort_keys=True, ensure_ascii=False))
            elif col in ("unit_measures", "unit_numerator", "unit_denominator"):
                row.append("|".join(d[col]))
            else:
                value = d[col]
                if value is None:
                    row.append("")
                elif isinstance(value, bool):
                    row.append("true" if value else "false")
                elif isinstance(value, (int, str)):
                    row.append(str(value))
                else:
                    row.append(str(value))
        writer.writerow(row)
    return buf.getvalue()


def write_evidence_report(
    rows: Iterable[FinancialFactEvidence], limit: int = 50
) -> str:
    """Human-readable evidence report.

    Displays facts as XBRL concepts (qnames), never as canonical financial
    line items. Includes the required disclaimer.
    """
    all_rows = list(rows)
    lines: list[str] = []
    lines.append("=" * 72)
    lines.append("PHASE 3A FINANCIAL FACT EVIDENCE REPORT")
    lines.append("=" * 72)
    if all_rows:
        head = all_rows[0]
        lines.append(f"Filing: {head.filing_id}")
        lines.append(f"Symbol: {head.symbol} | Company: {head.company_name}")
        lines.append(
            f"Period end: {head.period_end.isoformat()} | Basis: {head.basis} "
            f"| Audit: {head.audit_status}"
        )
        lines.append(f"Source: {head.source_xml_path}")
        lines.append(f"SHA-256: {head.source_xml_sha256}")
        lines.append(f"XBRL URL: {head.xbrl_url}")
    lines.append(
        f"Total evidence rows: {len(all_rows)} | Shown: {min(len(all_rows), limit)}"
    )
    lines.append("")
    lines.append("DISCLAIMER: The displayed facts are XBRL facts, NOT canonical")
    lines.append("financial statement line items. No semantic mapping has been")
    lines.append("applied. Concept names are observed local names, not financial")
    lines.append("labels.")
    lines.append("")
    for index, e in enumerate(all_rows[:limit], start=1):
        lines.append(
            f"--- Evidence Row {index} (evidence_id={e.evidence_id}) "
            f"---------------------"
        )
        lines.append(f"XBRL concept: {e.qname}")
        if e.raw_value is not None:
            lines.append(f"Raw value: {e.raw_value}")
        if e.interpreted_value is not None:
            lines.append(f"Interpreted: {str(e.interpreted_value)}")
        if e.nil:
            lines.append("Nil: true")
        if e.decimals is not None:
            lines.append(f"Decimals: {e.decimals}")
        if e.unit_ref is not None:
            lines.append(f"Unit: {e.unit_ref} (fp={e.unit_fingerprint})")
        period = e.period_class or e.period_type or "unknown"
        if e.start_date and e.end_date:
            period += f" ({e.start_date.isoformat()} -> {e.end_date.isoformat()})"
        elif e.instant:
            period += f" ({e.instant.isoformat()})"
        lines.append(f"Period: {period}")
        if e.entity_scheme or e.entity_identifier:
            lines.append(f"Entity: {e.entity_scheme} / {e.entity_identifier}")
        if e.dimensions:
            for d in e.dimensions:
                member = (
                    d.member_qname
                    or d.member_value
                    or (d.raw_typed_value or "").strip()
                    or "<empty>"
                )
                lines.append(
                    f"Dimension: {d.dimension_qname} = {member} "
                    f"({d.member_kind}, {d.container})"
                )
        else:
            lines.append("Dimensions: none")
        lines.append(f"Source ordinal: {e.source_ordinal}")
        lines.append("")
    return "\n".join(lines)

"""Core data models for the XBRL fact engine (generic layer).

All types are frozen, slotted, and use Decimal for numeric interpretation.
No float anywhere. Canonical fingerprints are transparent tuples + sha256 hex.
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Literal, Tuple


@dataclass(frozen=True, slots=True)
class DimensionMember:
    """A single dimension-member pair from segment/scenario."""

    dimension_qname: str            # resolved Clark notation "{uri}local"
    member_qname: str | None        # explicitMember text (resolved); None for typedMember
    typed_value: str | None         # typedMember text; None for explicitMember


@dataclass(frozen=True, slots=True)
class Context:
    """A parsed xbrli:context with canonical fingerprints."""

    context_id: str
    entity_scheme: str | None
    entity_identifier: str | None
    period_type: Literal["instant", "duration", "forever", "unknown"]
    instant: date | None
    start_date: date | None
    end_date: date | None
    dimensions: Tuple[DimensionMember, ...]        # sorted by (dim_qname, member/typed)
    fingerprint: str                               # sha256 hex of canonical serialization
    fingerprint_key: Tuple                          # transparent canonical tuple
    raw_xml_snippet: str | None
    source_ordinal: int                            # document position of context element


@dataclass(frozen=True, slots=True)
class Unit:
    """A parsed xbrli:unit with canonical fingerprints."""

    unit_id: str
    measures: Tuple[str, ...]                      # simple units
    numerator: Tuple[str, ...]
    denominator: Tuple[str, ...]
    is_divide: bool
    fingerprint: str
    fingerprint_key: Tuple
    raw_xml_snippet: str | None
    source_ordinal: int


@dataclass(frozen=True, slots=True)
class RawFact:
    """A single fact exactly as written in the instance document."""

    fact_id: str                     # deterministic per element
    filing_id: str
    concept_qname: str
    namespace_uri: str
    local_name: str
    raw_value: str                   # exact lexical, never trimmed; "" for nil
    value_type: Literal["numeric", "text", "nil", "unknown"]   # numeric <=> unitRef present
    context_ref: str | None
    context_fingerprint: str | None
    unit_ref: str | None
    unit_fingerprint: str | None
    decimals: str | None             # original string ("-7", "INF")
    scale: str | None                # original string if present, else None
    sign: str | None
    nil: bool
    dimensions: Tuple[DimensionMember, ...]
    interpreted_value: Decimal | None    # Decimal(raw)*10**scale(0); numeric only; never float
    lexical_negative: bool
    source_element: str
    source_line: int | None          # None for single-line docs
    source_ordinal: int              # positional-pairing key
    raw_xml_snippet: str | None


@dataclass(frozen=True, slots=True)
class FactExtractionResult:
    """Complete extraction output for one instance document."""

    filing_id: str
    path: Path
    document_sha256: str
    contexts: Tuple[Context, ...]
    units: Tuple[Unit, ...]
    facts: Tuple[RawFact, ...]
    validation: ExtractionValidation


@dataclass(frozen=True, slots=True)
class ExtractionValidation:
    """Validation results: independent count pass vs parsed counts."""

    xml_context_count: int
    xml_unit_count: int
    xml_fact_count: int
    mismatches: Tuple[str, ...]      # non-empty => XBRLStructureError raised


def _sha256_hex(data: str) -> str:
    return hashlib.sha256(data.encode("utf-8")).hexdigest()


def make_context_fingerprint(context: Context) -> Tuple[str, Tuple]:
    """Return (sha256_hex, canonical_tuple) for a context."""
    key = (
        context.entity_scheme or "",
        context.entity_identifier or "",
        context.period_type,
        context.start_date.isoformat() if context.start_date else "",
        context.end_date.isoformat() if context.end_date else "",
        context.instant.isoformat() if context.instant else "",
        tuple(
            (d.dimension_qname, d.member_qname or "", d.typed_value or "")
            for d in context.dimensions
        ),
    )
    return _sha256_hex(str(key)), key


def make_unit_fingerprint(unit: Unit) -> Tuple[str, Tuple]:
    """Return (sha256_hex, canonical_tuple) for a unit."""
    if unit.is_divide:
        key = (
            "divide",
            tuple(unit.numerator),
            tuple(unit.denominator),
        )
    else:
        key = ("simple", tuple(unit.measures))
    return _sha256_hex(str(key)), key


def make_fact_id(
    filing_id: str,
    concept_qname: str,
    context_ref: str | None,
    unit_ref: str | None,
    decimals: str | None,
    scale: str | None,
    sign: str | None,
    raw_value: str,
    source_ordinal: int,
) -> str:
    """Deterministic per-element fact_id (sha256 truncated to 16 hex)."""
    parts = [
        filing_id,
        concept_qname,
        context_ref or "",
        unit_ref or "",
        decimals or "",
        scale or "",
        sign or "",
        raw_value,
        str(source_ordinal),
    ]
    return _sha256_hex("|".join(parts))[:16]
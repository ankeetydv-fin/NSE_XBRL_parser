"""Phase 2D: Context Resolution Layer.

Resolves structural semantics of XBRL contexts:
- period classification (fy_end_instant, interim_instant, etc.)
- entity resolution
- dimension preservation with segment/scenario container
- basis propagation (caller-supplied only)
- deterministic fingerprints
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
from typing import Optional

from .contexts import parse_contexts
from .errors import XBRLParseError, XBRLStructureError
from .fact_engine import extract_document
from .models import (
    Context,
    DimensionMember,
    FactExtractionResult,
    ExtractionValidation,
    RawFact,
    Unit,
    make_context_fingerprint,
    make_unit_fingerprint,
    PeriodClass,
    DimensionMemberKind,
    DimensionContainer,
)

XBRLI_NS = "http://www.xbrl.org/2003/instance"


@dataclass(frozen=True, slots=True)
class ResolvedContext:
    """Phase 2D resolved context with full semantic classification."""

    context_id: str
    entity_scheme: str | None
    entity_identifier: str | None
    period_type: str
    period_class: PeriodClass
    start_date: date | None
    end_date: date | None
    instant_date: date | None
    dimensions: tuple[DimensionMember, ...]
    fingerprint: str
    fingerprint_key: tuple
    raw_xml_snippet: str | None
    source_ordinal: int
    basis: str | None
    ambiguity_note: str | None


@dataclass(frozen=True, slots=True)
class ResolvedFact:
    """Phase 2D resolved fact with context reference."""

    fact: RawFact
    resolved_context: ResolvedContext | None
    resolved_unit: Unit | None


@dataclass(frozen=True, slots=True)
class ResolvedExtraction:
    """Complete Phase 2D resolved extraction result."""

    filing_id: str
    path: Path
    document_sha256: str
    contexts: tuple[ResolvedContext, ...]
    units: tuple[Unit, ...]
    facts: tuple[ResolvedFact, ...]
    validation: ExtractionValidation


def _ctx_to_resolved(ctx: Context) -> ResolvedContext:
    """Convert Phase 2C Context to Phase 2D ResolvedContext."""
    return ResolvedContext(
        context_id=ctx.context_id,
        entity_scheme=ctx.entity_scheme,
        entity_identifier=ctx.entity_identifier,
        period_type=ctx.period_type,
        period_class=ctx.period_class,
        start_date=ctx.start_date,
        end_date=ctx.end_date,
        instant_date=ctx.instant,
        dimensions=ctx.dimensions,
        fingerprint=ctx.fingerprint,
        fingerprint_key=ctx.fingerprint_key,
        raw_xml_snippet=ctx.raw_xml_snippet,
        source_ordinal=ctx.source_ordinal,
        basis=ctx.basis,
        ambiguity_note=ctx.ambiguity_note,
    )


def resolve_extraction(
    result: FactExtractionResult,
) -> ResolvedExtraction:
    """Apply Phase 2D resolution to a FactExtractionResult.

    Creates ResolvedContext objects from Phase 2C contexts,
    preserving all structural information and adding semantic classification.
    Does NOT mutate any RawFact fields.
    """
    resolved_contexts = tuple(_ctx_to_resolved(ctx) for ctx in result.contexts)

    # Build lookup for resolved contexts
    resolved_ctx_map = {rc.context_id: rc for rc in resolved_contexts}

    resolved_facts = []
    for fact in result.facts:
        ctx_ref = fact.context_ref
        resolved_ctx = resolved_ctx_map.get(ctx_ref) if ctx_ref else None
        resolved_unit = None
        if fact.unit_ref:
            resolved_unit = next((u for u in result.units if u.unit_id == fact.unit_ref), None)

        resolved_facts.append(
            ResolvedFact(
                fact=fact,
                resolved_context=resolved_ctx,
                resolved_unit=resolved_unit,
            )
        )

    return ResolvedExtraction(
        filing_id=result.filing_id,
        path=result.path,
        document_sha256=result.document_sha256,
        contexts=resolved_contexts,
        units=result.units,
        facts=tuple(resolved_facts),
        validation=result.validation,
    )


def extract_and_resolve(
    path: str | Path,
    filing_id: Optional[str] = None,
    reporting_period_end: Optional[date] = None,
    basis: Optional[str] = None,
) -> ResolvedExtraction:
    """Extract and resolve in one call.

    Convenience function that runs Phase 2C extraction followed by Phase 2D resolution.
    """
    result = extract_document(path, filing_id, reporting_period_end, basis)
    return resolve_extraction(result)
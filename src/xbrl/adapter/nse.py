"""NSE Ind AS adapter layer.

Captures NSE-observed quirks without semantic resolution:
- Domain-axis line items (typedMember with per-line domain values)
- Related-party template repetition (same concept repeated per line item)
- DescriptionOf{Concept} pairing with {Concept} via shared context
- Context-ID family conventions (recorded, not parsed)
- Axis sets (recorded per filing)
"""

from __future__ import annotations

from collections import Counter, defaultdict
from dataclasses import dataclass, field
from typing import Optional

from ..models import RawFact, FactExtractionResult


@dataclass(frozen=True, slots=True)
class NSEFactView:
    """Adapter output per fact with NSE-specific metadata."""

    fact: RawFact
    line_item_group_key: Optional[str]        # (concept, domain axis) for typed-member line items
    line_item_index: Optional[int]            # 0-based within group, document order
    description_fact_ordinal: Optional[int]   # ordinal of paired {Concept} numeric fact


@dataclass(frozen=True, slots=True)
class NSEExtraction:
    """Full NSE-adapted extraction result."""

    result: "FactExtractionResult"
    views: tuple[NSEFactView, ...]
    conventions: dict[str, object] = field(default_factory=dict)


def _is_domain_axis_fact(fact: RawFact) -> bool:
    """Check if fact sits under a typed-member domain axis (line item)."""
    return any(d.member_kind == "typed" and d.member_value for d in fact.dimensions)


def _domain_axis_of(fact: RawFact) -> Optional[str]:
    """Return the domain axis qname if the fact has a typed-member dimension."""
    for d in fact.dimensions:
        if d.member_kind == "typed" and d.member_value:
            return d.dimension_qname
    return None


def _get_description_fact_ordinal(
    fact: RawFact, all_facts: list, context_fp: str
) -> Optional[int]:
    """Find the ordinal of the paired {Concept} fact (same context)."""
    local = fact.local_name
    if not local.startswith("DescriptionOf"):
        return None
    concept_name = local[len("DescriptionOf"):]
    for other in all_facts:
        if other.local_name.startswith("DescriptionOf"):
            continue
        if other.local_name == concept_name and other.context_fingerprint == context_fp:
            return other.source_ordinal
    return None


def adapt_nse(result: "FactExtractionResult") -> NSEExtraction:
    """Apply NSE-specific adapter to a FactExtractionResult.

    Adds:
    - line_item_group_key + line_item_index (domain-axis line items)
    - description_fact_ordinal (paired DescriptionOf{Concept})
    """
    facts = list(result.facts)

    # 1. Line-item groups (typed-member domain axes)
    # Group by (concept, domain axis); index by document order
    line_item_groups: dict[tuple, list[RawFact]] = defaultdict(list)
    for f in facts:
        axis = _domain_axis_of(f)
        if axis is not None:
            key = (f.concept_qname, axis)
            line_item_groups[key].append(f)

    for group in line_item_groups.values():
        group.sort(key=lambda f: f.source_ordinal)

    fact_line_item_key = {}
    fact_line_item_index = {}
    for key, group in line_item_groups.items():
        for idx, f in enumerate(group):
            fact_line_item_key[f.fact_id] = f"{key[0]}|{key[1]}"
            fact_line_item_index[f.fact_id] = idx

    # 2. DescriptionOf pairing
    fact_desc_ordinal = {}
    for f in facts:
        if f.local_name.startswith("DescriptionOf"):
            ordinal = _get_description_fact_ordinal(f, facts, f.context_fingerprint or "")
            if ordinal is not None:
                fact_desc_ordinal[f.fact_id] = ordinal

    # Build views
    views = []
    for f in facts:
        views.append(
            NSEFactView(
                fact=f,
                line_item_group_key=fact_line_item_key.get(f.fact_id),
                line_item_index=fact_line_item_index.get(f.fact_id),
                description_fact_ordinal=fact_desc_ordinal.get(f.fact_id),
            )
        )

    # Conventions: record NSE observations
    conventions = {
        "domain_axes": _collect_domain_axes(result),
        "rpt_template_repetition": _collect_rpt_template_repetition(result),
        "context_id_families": _collect_context_families(result),
        "axis_sets": _collect_axis_sets(result),
    }

    return NSEExtraction(
        result=result,
        views=tuple(views),
        conventions=conventions,
    )


def _collect_domain_axes(result: "FactExtractionResult") -> list[str]:
    """Axes that carry typed-member domain values (line-item tables)."""
    axes = set()
    for f in result.facts:
        axis = _domain_axis_of(f)
        if axis is not None:
            axes.add(axis)
    return sorted(axes)


def _collect_rpt_template_repetition(result: "FactExtractionResult") -> dict[str, int]:
    """Largest line-item groups per (concept, domain axis).

    The RPT template repeats the same concept once per line item; the group
    size is the template's line count.
    """
    counts: dict[str, int] = defaultdict(int)
    for f in result.facts:
        axis = _domain_axis_of(f)
        if axis is not None:
            key = f"{f.local_name}|{axis.split('}')[-1]}"
            counts[key] += 1
    return dict(sorted(counts.items(), key=lambda kv: kv[1], reverse=True))


def _collect_context_families(result: "FactExtractionResult") -> dict[str, int]:
    """Context-ID family conventions (One/Four/I/D prefixes), recorded only."""
    families = Counter()
    for ctx in result.contexts:
        cid = ctx.context_id
        if "_" in cid:
            prefix = cid.split("_")[0]
        elif cid.endswith("D") or cid.endswith("I"):
            prefix = cid[:-1]
        else:
            prefix = cid
        families[prefix] += 1
    return dict(families)


def _collect_axis_sets(result: "FactExtractionResult") -> list[str]:
    axes = set()
    for ctx in result.contexts:
        for d in ctx.dimensions:
            axes.add(d.dimension_qname)
    return sorted(axes)
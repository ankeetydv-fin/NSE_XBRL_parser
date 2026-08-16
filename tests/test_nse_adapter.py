"""Adapter tests for the NSE-specific layer (Phase 2C).

Verifies NSE-observed quirks are captured without semantic resolution:
- Domain-axis line items (typedMember with per-line domain values)
- Related-party template repetition (same concept repeated per line item)
- DescriptionOf{Concept} pairing with {Concept} via shared context
- Context-ID family conventions
- Axis sets
"""

from __future__ import annotations

from pathlib import Path

from src.xbrl.adapter.nse import (
    NSEFactView,
    adapt_nse,
    _collect_axis_sets,
    _collect_context_families,
    _collect_domain_axes,
    _collect_rpt_template_repetition,
    _is_domain_axis_fact,
)
from src.xbrl.fact_engine import extract_document

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "xbrl"
SYNTHETIC_DIR = FIXTURE_DIR / "synthetic"

REAL_SPECS = {
    "tcs_consolidated": FIXTURE_DIR / "tcs_consolidated.xml",
    "tcs_standalone": FIXTURE_DIR / "tcs_standalone.xml",
    "lt_consolidated": FIXTURE_DIR / "lt_consolidated.xml",
    "lt_standalone": FIXTURE_DIR / "lt_standalone_revision.xml",
    "itc_consolidated": FIXTURE_DIR / "itc_consolidated.xml",
}

_RESULT_CACHE: dict[Path, object] = {}


def _extract(path: Path):
    if path not in _RESULT_CACHE:
        _RESULT_CACHE[path] = extract_document(path)
    return _RESULT_CACHE[path]


# ============================================================================
# Domain-axis line items
# ============================================================================

def test_domain_axis_detection():
    """Facts under typed-member domain axes are line items."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    domain_facts = [f for f in result.facts if _is_domain_axis_fact(f)]
    assert len(domain_facts) >= 50
    # OtherCurrentLiabilities line items carry distinct domain values
    ocl = [
        f for f in result.facts
        if f.local_name == "OtherCurrentLiabilities" and f.context_ref.startswith("I_OtherCurrentLiabilities")
    ]
    assert len(ocl) == 3
    vals = {next(d.member_value for d in f.dimensions if d.member_kind == "typed" and d.member_value) for f in ocl}
    assert len(vals) == 3


def test_line_item_groups_exist():
    """Line-item groups keyed by (concept, domain axis) with sequential indices."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    adapted = adapt_nse(result)
    line_items = [v for v in adapted.views if v.line_item_index is not None]
    assert len(line_items) >= 50
    keys = {v.line_item_group_key for v in line_items}
    for key in keys:
        group = sorted(
            (v for v in line_items if v.line_item_group_key == key),
            key=lambda v: v.fact.source_ordinal,
        )
        assert [v.line_item_index for v in group] == list(range(len(group)))


def test_domain_axes_collected():
    """Domain axes are recorded."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    axes = _collect_domain_axes(result)
    assert len(axes) >= 5


# ============================================================================
# Related-party template repetition
# ============================================================================

def test_rpt_template_repetition_recorded():
    """TCS standalone RPT template: same concept repeated per line item."""
    result = _extract(REAL_SPECS["tcs_standalone"])
    repetition = _collect_rpt_template_repetition(result)
    # Largest (concept, axis) group is the RPT counterparty name, >= 500 lines
    assert max(repetition.values()) >= 500
    # The template is recorded in conventions
    adapted = adapt_nse(result)
    assert adapted.conventions["rpt_template_repetition"] == repetition


# ============================================================================
# DescriptionOf pairing
# ============================================================================

def test_description_of_pairing():
    """DescriptionOf{Concept} pairs with {Concept} via shared context."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    adapted = adapt_nse(result)
    desc_views = [
        v for v in adapted.views
        if v.fact.local_name.startswith("DescriptionOf") and v.description_fact_ordinal is not None
    ]
    assert len(desc_views) >= 3
    # Paired ordinal points at the numeric concept in the same context
    for v in desc_views:
        paired = next(
            f for f in result.facts if f.source_ordinal == v.description_fact_ordinal
        )
        concept_name = v.fact.local_name[len("DescriptionOf"):]
        assert paired.local_name == concept_name
        assert paired.context_fingerprint == v.fact.context_fingerprint


def test_description_of_pairing_positional():
    """DescriptionOf immediately precedes its numeric fact in document order."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    adapted = adapt_nse(result)
    desc_views = [
        v for v in adapted.views
        if v.fact.local_name.startswith("DescriptionOf") and v.description_fact_ordinal is not None
    ]
    for v in desc_views:
        assert v.description_fact_ordinal > v.fact.source_ordinal
    # The most common pattern: numeric fact directly follows the description
    adjacent = sum(
        1 for v in desc_views if v.description_fact_ordinal == v.fact.source_ordinal + 1
    )
    assert adjacent >= len(desc_views) // 2


# ============================================================================
# Context-ID families and axis sets
# ============================================================================

def test_context_families_recorded():
    """Context-ID families (One/Four/I/D prefix conventions) are recorded, not parsed."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    families = _collect_context_families(result)
    assert families.get("One", 0) > 0
    assert families.get("I", 0) > 0
    assert families.get("Four", 0) > 0


def test_axis_sets_identical_across_filings():
    """All filings in the same taxonomy share the same axis set."""
    results = {
        "TCS": _extract(REAL_SPECS["tcs_consolidated"]),
        "LT": _extract(REAL_SPECS["lt_consolidated"]),
        "ITC": _extract(REAL_SPECS["itc_consolidated"]),
    }
    axis_sets = {name: _collect_axis_sets(r) for name, r in results.items()}
    assert len(set(len(a) for a in axis_sets.values())) == 1
    assert axis_sets["TCS"] == axis_sets["LT"] == axis_sets["ITC"]


def test_axis_count_known():
    """Axis set size matches the Phase 2B grounded finding (16 axes)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    axes = _collect_axis_sets(result)
    assert len(axes) == 16


# ============================================================================
# Conventions dict and view invariants
# ============================================================================

def test_adapt_nse_conventions_keys():
    """Conventions dict carries the four NSE observations."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    adapted = adapt_nse(result)
    assert set(adapted.conventions) == {
        "domain_axes",
        "rpt_template_repetition",
        "context_id_families",
        "axis_sets",
    }


def test_adapt_nse_view_count_matches_facts():
    """One view per fact, in document order."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    adapted = adapt_nse(result)
    assert len(adapted.views) == len(result.facts)
    ordinals = [v.fact.source_ordinal for v in adapted.views]
    assert ordinals == sorted(ordinals)


def test_adapt_nse_synthetic_smoke():
    """Adapter runs on synthetic fixtures without raising."""
    for name in ("nil_fact", "forever_context", "typed_member", "prefix_aliasing", "same_concept_diff_unit"):
        result = _extract(SYNTHETIC_DIR / f"{name}.xml")
        adapted = adapt_nse(result)
        assert len(adapted.views) == len(result.facts)
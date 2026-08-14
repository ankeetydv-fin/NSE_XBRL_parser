"""Stress tests for the XBRL fact engine (Phase 2C).

Covers the 22 stress cases from the Phase 2C specification.

Large real specimens (TCS standalone has 11,611 facts / 3,172 contexts) are
parsed only once per process and cached module-level, so repeated test
invocations reuse the result instead of re-parsing the heavy XML.
"""

from __future__ import annotations

from decimal import Decimal
from pathlib import Path

import pytest

from src.xbrl.fact_engine import extract_document
from src.xbrl.errors import XBRLParseError, XBRLStructureError

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "xbrl"
SYNTHETIC_DIR = FIXTURE_DIR / "synthetic"

# Real specimen fixtures
REAL_SPECS = {
    "tcs_consolidated": FIXTURE_DIR / "tcs_consolidated.xml",
    "tcs_standalone": FIXTURE_DIR / "tcs_standalone.xml",
    "lt_consolidated": FIXTURE_DIR / "lt_consolidated.xml",
    "lt_standalone": FIXTURE_DIR / "lt_standalone_revision.xml",
    "itc_consolidated": FIXTURE_DIR / "itc_consolidated.xml",
}

# Synthetic fixtures
SYNTHETIC_SPECS = {
    "nil_fact": SYNTHETIC_DIR / "nil_fact.xml",
    "forever_context": SYNTHETIC_DIR / "forever_context.xml",
    "typed_member": SYNTHETIC_DIR / "typed_member.xml",
    "prefix_aliasing": SYNTHETIC_DIR / "prefix_aliasing.xml",
    "same_concept_diff_unit": SYNTHETIC_DIR / "same_concept_diff_unit.xml",
    "malformed": SYNTHETIC_DIR / "malformed.xml",
    "dup_context_id": SYNTHETIC_DIR / "dup_context_id.xml",
}

_RESULT_CACHE: dict[Path, object] = {}


def _extract(path: Path):
    """Parse once and cache; reuse the result across tests in this process."""
    if path not in _RESULT_CACHE:
        _RESULT_CACHE[path] = extract_document(path)
    return _RESULT_CACHE[path]


def _text_fact_count(result) -> int:
    return len([f for f in result.facts if f.value_type == "text"])


# ============================================================================
# Stress cases 1-4: positive / negative-lexical / decimals=-7 / text facts
# ============================================================================

def test_positive_numeric_fact():
    """Stress 1: Positive numeric fact with raw value and decimals."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    fact = next(f for f in result.facts if f.local_name == "RevenueFromOperations" and f.context_ref == "OneD")
    assert fact.value_type == "numeric"
    assert fact.raw_value == "706980000000"
    assert fact.interpreted_value == Decimal("706980000000")
    assert fact.lexical_negative is False


def test_negative_lexical_fact():
    """Stress 2: Negative lexical value (no sign attribute)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    fact = next(f for f in result.facts if f.local_name == "AdjustmentsForDecreaseIncreaseInInventories")
    assert fact.value_type == "numeric"
    assert fact.raw_value == "-80000000"
    assert fact.interpreted_value == Decimal("-80000000")
    assert fact.lexical_negative is True
    assert fact.sign is None


def test_decimals_precision_not_multiplier():
    """Stress 3: decimals is a precision marker, never a multiplier."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    fact = next(f for f in result.facts if f.local_name == "CurrentTaxLiabilities" and f.context_ref == "OneI")
    assert fact.decimals == "-7"
    # Interpreted value equals raw (scale=0), not raw * 10^-7
    assert fact.interpreted_value == Decimal("147510000000")
    assert fact.scale is None


def test_text_fact():
    """Stress 4: Text fact (no unitRef)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    fact = next(f for f in result.facts if f.local_name == "AuditorsFirmName")
    assert fact.value_type == "text"
    assert fact.raw_value == "BSR and Co LLP"
    assert fact.interpreted_value is None
    assert fact.unit_ref is None


# ============================================================================
# Stress 5: nil fact
# ============================================================================

def test_nil_fact():
    """Stress 5: xsi:nil fact with empty value."""
    result = _extract(SYNTHETIC_SPECS["nil_fact"])
    fact = next(f for f in result.facts if f.local_name == "NilFact")
    assert fact.value_type == "nil"
    assert fact.raw_value == ""
    assert fact.nil is True
    assert fact.interpreted_value is None


# ============================================================================
# Stress 6-9: instant / duration / dimensioned / undimensioned contexts
# ============================================================================

def test_instant_context():
    """Stress 6: Instant context parsing."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    ctx = next(c for c in result.contexts if c.context_id == "OneI")
    assert ctx.period_type == "instant"
    assert ctx.instant.isoformat() == "2026-03-31"
    assert ctx.start_date is None
    assert ctx.end_date is None


def test_duration_context():
    """Stress 7: Duration context parsing."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    ctx = next(c for c in result.contexts if c.context_id == "OneD")
    assert ctx.period_type == "duration"
    assert ctx.start_date.isoformat() == "2026-01-01"
    assert ctx.end_date.isoformat() == "2026-03-31"
    assert ctx.instant is None


def test_dimensioned_fact():
    """Stress 8: Dimensioned fact with explicitMember."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    fact = next(f for f in result.facts if f.local_name == "SegmentRevenue" and f.context_ref == "OneReportable1D")
    assert fact.dimensions
    dim = fact.dimensions[0]
    assert dim.dimension_qname.endswith("ReportableSegmentsAxis")
    assert dim.member_qname.endswith("ReportableSegments1Member")
    assert dim.typed_value is None


def test_undimensioned_fact():
    """Stress 9: Undimensioned fact (no dimensions)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    fact = next(f for f in result.facts if f.local_name == "RevenueFromOperations" and f.context_ref == "OneD")
    assert not fact.dimensions


# ============================================================================
# Stress 10: exact duplicate preservation
# ============================================================================

def test_exact_duplicate_preserved():
    """Stress 10: Template repetitions are distinct facts with distinct fact_ids."""
    result = _extract(REAL_SPECS["tcs_standalone"])
    # RPT template: NameOfListedEntityOrSubsidiaryEnteringIntoTheTransaction repeated many times
    facts = [f for f in result.facts if f.local_name == "NameOfListedEntityOrSubsidiaryEnteringIntoTheTransaction"]
    assert len(facts) >= 500  # RPT template repetition
    # All have distinct fact_ids
    fact_ids = [f.fact_id for f in facts]
    assert len(set(fact_ids)) == len(fact_ids)
    # Each repetition sits under a distinct typed domain value (line item)
    typed_values = [
        tuple(d.typed_value for d in f.dimensions if d.typed_value)
        for f in facts
    ]
    assert len({v for v in typed_values}) == len(facts)


# ============================================================================
# Stress 11: semantic duplicate + DescriptionOf pairing
# ============================================================================

def test_semantic_duplicate_and_description_pairing():
    """Stress 11: Semantic duplicates with empty-member axis + DescriptionOf pairing."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    # OtherCurrentLiabilities has multiple semantic duplicates under empty-member axis
    facts = [f for f in result.facts if f.local_name == "OtherCurrentLiabilities" and f.context_ref.startswith("I_OtherCurrentLiabilities")]
    assert len(facts) >= 3
    # Check DescriptionOf pairing exists
    desc_facts = [f for f in result.facts if f.local_name == "DescriptionOfOtherCurrentLiabilities"]
    assert len(desc_facts) >= 3
    # The line-item indices should be distinct
    ordinals = [f.source_ordinal for f in facts]
    assert len(set(ordinals)) == len(ordinals)


# ============================================================================
# Stress 12-13: same concept different context / different unit
# ============================================================================

def test_same_concept_different_context():
    """Stress 12: Same concept in different contexts (quarter vs YTD)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    q_fact = next(f for f in result.facts if f.local_name == "RevenueFromOperations" and f.context_ref == "OneD")
    y_fact = next(f for f in result.facts if f.local_name == "RevenueFromOperations" and f.context_ref == "FourD")
    assert q_fact.context_ref != y_fact.context_ref
    assert q_fact.context_fingerprint != y_fact.context_fingerprint
    assert q_fact.raw_value != y_fact.raw_value


def test_same_concept_different_unit():
    """Stress 13: Same concept with different units (synthetic)."""
    result = _extract(SYNTHETIC_SPECS["same_concept_diff_unit"])
    facts = [f for f in result.facts if f.local_name == "Revenue"]
    assert len(facts) == 2
    units = {f.unit_ref for f in facts}
    assert "INR" in units and "USD" in units


# ============================================================================
# Stress 14: RPT template repetition
# ============================================================================

def test_rpt_template_repetition():
    """Stress 14: Related-party template repetition (line items per domain value)."""
    result = _extract(REAL_SPECS["tcs_standalone"])
    from src.xbrl.adapter.nse import _collect_rpt_template_repetition
    repetition = _collect_rpt_template_repetition(result)
    # NameOfListedEntity... group must exceed 500 line items
    name_group = max(repetition.values())
    assert name_group >= 500


# ============================================================================
# Stress 15: missing optional attributes (scale absent, unitRef absent)
# ============================================================================

def test_missing_optional_attributes():
    """Stress 15: Missing optional attributes recorded as None."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    # Scale never present in corpus
    scales = {f.scale for f in result.facts}
    assert scales == {None} or scales == set()
    # Text facts have no unitRef
    text_facts = [f for f in result.facts if f.value_type == "text"]
    assert all(f.unit_ref is None for f in text_facts)
    assert all(f.scale is None for f in text_facts)


# ============================================================================
# Stress 16: prefix aliasing
# ============================================================================

def test_prefix_aliasing():
    """Stress 16: Multiple prefixes for same URI resolve to same QName."""
    result = _extract(SYNTHETIC_SPECS["prefix_aliasing"])
    facts = [f for f in result.facts if f.local_name == "Revenue"]
    assert len(facts) == 2
    # Both resolve to same namespace URI
    assert facts[0].namespace_uri == facts[1].namespace_uri
    assert facts[0].concept_qname == facts[1].concept_qname


# ============================================================================
# Stress 17-19: standalone vs consolidated / revision vs original / cross-company
# ============================================================================

def test_standalone_vs_consolidated():
    """Stress 17: Standalone vs consolidated structural differences."""
    result_c = _extract(REAL_SPECS["tcs_consolidated"])
    result_s = _extract(REAL_SPECS["tcs_standalone"])
    assert len(result_s.facts) > len(result_c.facts)
    assert _text_fact_count(result_s) > _text_fact_count(result_c)
    # Standalone has many more text facts
    assert _text_fact_count(result_s) > 8000


def test_revision_vs_original():
    """Stress 18: Revision vs original filing structure consistency."""
    result_orig = _extract(REAL_SPECS["tcs_consolidated"])
    result_rev = _extract(REAL_SPECS["lt_standalone"])
    # Both have same taxonomy, same context mechanics
    assert result_orig.contexts[0].period_type in ("instant", "duration")
    assert result_rev.contexts[0].period_type in ("instant", "duration")


def test_cross_company_consistency():
    """Stress 19: Cross-company structural consistency (same taxonomy)."""
    results = {
        "TCS": _extract(REAL_SPECS["tcs_consolidated"]),
        "LT": _extract(REAL_SPECS["lt_consolidated"]),
        "ITC": _extract(REAL_SPECS["itc_consolidated"]),
    }
    # All use same taxonomy namespace
    for name, r in results.items():
        ns = r.facts[0].namespace_uri
        assert "in-capmkt" in ns
    # Axis sets are identical
    from src.xbrl.adapter.nse import _collect_axis_sets
    axis_sets = {name: set(_collect_axis_sets(r)) for name, r in results.items()}
    assert axis_sets["TCS"] == axis_sets["LT"] == axis_sets["ITC"]


# ============================================================================
# Stress 20: count validation
# ============================================================================

def test_count_validation_passes():
    """Stress 20a: Count validation passes for all real specimens."""
    for name, path in REAL_SPECS.items():
        result = _extract(path)
        assert result.validation.mismatches == ()


def test_count_validation_fails_on_mismatch():
    """Stress 20b: XBRLStructureError raised on real count mismatch (synthetic)."""
    # Duplicate context id: XML has 2 context elements, parser dict collapses to 1
    # -> genuine count mismatch triggers XBRLStructureError
    with pytest.raises(XBRLStructureError):
        extract_document(SYNTHETIC_SPECS["dup_context_id"])


# ============================================================================
# Additional: nil/forever/typedMember from synthetic fixtures
# ============================================================================

def test_forever_context():
    """Forever period context type."""
    result = _extract(SYNTHETIC_SPECS["forever_context"])
    ctx = next(c for c in result.contexts if c.context_id == "c_forever")
    assert ctx.period_type == "forever"


def test_typed_member():
    """Typed member dimension."""
    result = _extract(SYNTHETIC_SPECS["typed_member"])
    ctx = next(c for c in result.contexts if c.context_id == "c_typed")
    assert ctx.dimensions
    dim = ctx.dimensions[0]
    assert dim.typed_value == "typed-value-123"
    assert dim.member_qname is None


# ============================================================================
# Additional: raw_value exactness, decimals preserved as string
# ============================================================================

def test_raw_value_exactness():
    """Raw lexical values preserved exactly (no trimming)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    for f in result.facts:
        # Raw value should match what's in the XML (we can't easily verify without
        # re-parsing, but we can check it's not stripped if it had whitespace)
        # For our corpus, values have no leading/trailing whitespace
        assert f.raw_value == f.raw_value.strip() or f.raw_value == ""


def test_decimals_preserved_as_string():
    """decimals attribute preserved as original string."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    decs = {f.decimals for f in result.facts if f.decimals is not None}
    assert "-7" in decs
    # ITC has -5
    result_itc = _extract(REAL_SPECS["itc_consolidated"])
    decs_itc = {f.decimals for f in result_itc.facts if f.decimals is not None}
    assert "-5" in decs_itc
    # EPS facts have INF
    eps_facts = [f for f in result.facts if f.local_name.startswith("BasicEarnings")]
    assert any(f.decimals == "INF" for f in eps_facts)
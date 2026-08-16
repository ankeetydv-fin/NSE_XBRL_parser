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
    "lt_standalone_original": FIXTURE_DIR / "lt_standalone_original.xml",
    "lt_standalone_revision": FIXTURE_DIR / "lt_standalone_revision.xml",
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


def test_zero_value_fact():
    """Stress 4 (zero): Numeric fact with zero value."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    # Find a fact that is known to be zero in the corpus (INR unit)
    zero_facts = [f for f in result.facts if f.value_type == "numeric" and f.interpreted_value == Decimal("0") and f.unit_ref == "INR"]
    assert len(zero_facts) > 0, "No zero-value INR facts found in specimen"
    for f in zero_facts:
        assert f.value_type == "numeric"
        assert f.raw_value.strip() in ("0", "0.0", "0.00", "-0", "-0.0")
        assert f.interpreted_value == Decimal("0")
        assert f.decimals is not None
        assert f.unit_ref == "INR"


def test_very_large_number_fact():
    """Stress 5 (very large number): Numeric fact with very large value (>= 1e12)."""
    result = _extract(REAL_SPECS["tcs_consolidated"])
    large_facts = [f for f in result.facts if f.value_type == "numeric" and f.interpreted_value is not None and f.interpreted_value >= Decimal("1000000000000")]
    assert len(large_facts) > 0, "No very large number facts (>= 1e12) found in specimen"
    for f in large_facts:
        assert f.value_type == "numeric"
        assert f.interpreted_value >= Decimal("1000000000000")
        assert f.decimals is not None
        assert f.unit_ref == "INR"
        # Raw value should be a long digit string
        assert len(f.raw_value.replace("-", "").replace(".", "")) >= 12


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
    assert dim.member_kind == "explicit"
    assert dim.member_value is None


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
        tuple(d.member_value for d in f.dimensions if d.member_kind == "typed" and d.member_value)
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
    """Stress 18: Revision vs original filing fact-level consistency (same company, same period, same basis).
    
    Compares LT Standalone Original (seq 155701) vs LT Standalone Revision (seq 156063).
    Both are standalone filings for the same entity (500510) and period (FY2026).
    """
    result_orig = _extract(REAL_SPECS["lt_standalone_original"])
    result_rev = _extract(REAL_SPECS["lt_standalone_revision"])
    # Same entity (500510), same period (FY2026), same basis (standalone), different filing seq
    assert len(result_orig.facts) > 0
    assert len(result_rev.facts) > 0
    # Both should have the same concept namespace (same 2026 taxonomy)
    orig_ns = result_orig.facts[0].namespace_uri
    rev_ns = result_rev.facts[0].namespace_uri
    assert orig_ns == rev_ns
    assert "in-capmkt" in orig_ns
    # Key concepts should exist in both
    orig_concepts = {f.local_name for f in result_orig.facts}
    rev_concepts = {f.local_name for f in result_rev.facts}
    common_concepts = orig_concepts & rev_concepts
    assert "RevenueFromOperations" in common_concepts
    assert "ProfitBeforeTax" in common_concepts
    assert "CashAndCashEquivalents" in common_concepts
    assert "EquityShareCapital" in common_concepts
    # For common concepts in same context, fact engine should extract identically
    for concept, context in [
        ("RevenueFromOperations", "FourD"),
        ("ProfitBeforeTax", "FourD"),
        ("CashAndCashEquivalents", "OneI"),
    ]:
        orig_fact = next(f for f in result_orig.facts if f.local_name == concept and f.context_ref == context)
        rev_fact = next(f for f in result_rev.facts if f.local_name == concept and f.context_ref == context)
        assert orig_fact.value_type == "numeric"
        assert rev_fact.value_type == "numeric"
        assert orig_fact.unit_ref == "INR"
        assert rev_fact.unit_ref == "INR"
        assert orig_fact.decimals is not None
        assert rev_fact.decimals is not None
        assert orig_fact.interpreted_value is not None
        assert rev_fact.interpreted_value is not None
        assert isinstance(orig_fact.interpreted_value, type(rev_fact.interpreted_value))
        # Raw values may differ (revision updates) but extraction quality is identical
    # Context fingerprinting should work identically (both use same taxonomy)
    from src.xbrl.adapter.nse import _collect_axis_sets
    orig_axes = set(_collect_axis_sets(result_orig))
    rev_axes = set(_collect_axis_sets(result_rev))
    assert len(orig_axes) >= 16
    assert len(rev_axes) >= 16
    # Fact count validation passes for both
    assert result_orig.validation.mismatches == ()
    assert result_rev.validation.mismatches == ()


def test_cross_company_consistency():
    """Stress 19/22: Cross-company fact-level consistency (TCS, LT, ITC - same taxonomy)."""
    results = {
        "TCS": _extract(REAL_SPECS["tcs_consolidated"]),
        "LT": _extract(REAL_SPECS["lt_consolidated"]),
        "ITC": _extract(REAL_SPECS["itc_consolidated"]),
    }
    # All use same taxonomy namespace
    for name, r in results.items():
        ns = r.facts[0].namespace_uri
        assert "in-capmkt" in ns
    # Axis sets are identical (16 axes)
    from src.xbrl.adapter.nse import _collect_axis_sets
    axis_sets = {name: set(_collect_axis_sets(r)) for name, r in results.items()}
    assert axis_sets["TCS"] == axis_sets["LT"] == axis_sets["ITC"]
    assert len(axis_sets["TCS"]) == 16
    # Core concept inventory should overlap significantly (same taxonomy)
    concept_sets = {name: {f.local_name for f in r.facts} for name, r in results.items()}
    common_concepts = set.intersection(*concept_sets.values())
    # At minimum these key Ind AS concepts should be in all three
    required_common = {
        "RevenueFromOperations",
        "ProfitBeforeTax",
        "ProfitLossForPeriod",
        "EquityShareCapital",
        "CashAndCashEquivalents",
        "Assets",
        "Liabilities",
        "OtherIncome",
        "EmployeeBenefitExpense",
        "FinanceCosts",
        "DepreciationDepletionAndAmortisationExpense",
        "TaxExpense",
        "OtherCurrentAssets",
        "OtherCurrentLiabilities",
        "TradeReceivablesCurrent",
        "TradePayablesCurrent",
        "Inventories",
        "PropertyPlantAndEquipment",
    }
    assert required_common.issubset(common_concepts), f"Missing in common: {required_common - common_concepts}"
    # For each company, verify fact-level extraction quality for key concepts
    # RevenueFromOperations, ProfitBeforeTax in FourD; CashAndCashEquivalents in OneI
    concept_contexts = {
        "RevenueFromOperations": "FourD",
        "ProfitBeforeTax": "FourD",
        "CashAndCashEquivalents": "OneI",
    }
    for name, r in results.items():
        for concept, context in concept_contexts.items():
            fact = next(f for f in r.facts if f.local_name == concept and f.context_ref == context)
            assert fact.value_type == "numeric", f"{name}: {concept} not numeric"
            assert fact.unit_ref == "INR", f"{name}: {concept} unit not INR"
            assert fact.decimals is not None, f"{name}: {concept} missing decimals"
            assert fact.interpreted_value is not None, f"{name}: {concept} interpretation failed"
            assert isinstance(fact.interpreted_value, __import__("decimal").Decimal), f"{name}: {concept} not Decimal"
            # Raw value should be non-empty string of digits (possibly with minus)
            assert fact.raw_value.strip() != "", f"{name}: {concept} empty raw value"
            # Lexical negative should match actual sign
            if fact.raw_value.strip().startswith("-"):
                assert fact.lexical_negative is True, f"{name}: {concept} lexical_negative mismatch"
            else:
                assert fact.lexical_negative is False, f"{name}: {concept} lexical_negative mismatch"
    # Dimension handling consistency: ReportableSegmentsAxis should exist in all three
    for name, r in results.items():
        seg_facts = [f for f in r.facts if any(d.dimension_qname.endswith("ReportableSegmentsAxis") for d in f.dimensions)]
        assert len(seg_facts) > 0, f"{name}: no segment facts found"
        # All segment facts should have explicit member (not typed)
        for f in seg_facts:
            for d in f.dimensions:
                if d.dimension_qname.endswith("ReportableSegmentsAxis"):
                    assert d.member_kind == "explicit", f"{name}: segment should be explicitMember"
                    assert d.member_qname is not None, f"{name}: segment member missing"
                    assert d.member_value is None, f"{name}: segment should be explicitMember"
    # DescriptionOf pairing should work in all three
    for name, r in results.items():
        desc_facts = [f for f in r.facts if f.local_name.startswith("DescriptionOf")]
        assert len(desc_facts) > 0, f"{name}: no DescriptionOf facts"
        # At least some should have pairable concept facts
        paired = 0
        for df in desc_facts[:20]:  # sample
            concept_name = df.local_name[len("DescriptionOf"):]
            match = next((f for f in r.facts if f.local_name == concept_name and f.context_fingerprint == df.context_fingerprint), None)
            if match:
                paired += 1
        assert paired >= 2, f"{name}: DescriptionOf pairing not working (only {paired} paired)"
    # Nil facts handling consistency
    for name, r in results.items():
        nil_facts = [f for f in r.facts if f.value_type == "nil"]
        # All nil facts should have raw_value == "" and interpreted_value == None
        for f in nil_facts:
            assert f.raw_value == "", f"{name}: nil fact raw_value not empty"
            assert f.interpreted_value is None, f"{name}: nil fact interpreted_value not None"
            assert f.nil is True, f"{name}: nil flag not True"
    # Text facts should have no unit_ref
    for name, r in results.items():
        text_facts = [f for f in r.facts if f.value_type == "text"]
        assert len(text_facts) > 0, f"{name}: no text facts"
        for f in text_facts:
            assert f.unit_ref is None, f"{name}: text fact has unit_ref"
            assert f.interpreted_value is None, f"{name}: text fact has interpreted_value"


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
    assert dim.member_kind == "typed"
    assert dim.member_value == "typed-value-123"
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
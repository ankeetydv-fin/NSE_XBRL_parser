"""Offline fixture-based tests for the XBRL reconnaissance package (Phase 2B).

Covers well-formedness, namespace/context/unit/fact extraction, raw lexical
preservation, Decimal interpretation (Test C), context fingerprints
(Test D), sign handling (Test E), duplicate classification (Test F) and
fixture provenance hashes against data/raw/nse/xbrl metadata.
"""

from __future__ import annotations

import hashlib
import json
from decimal import Decimal
from pathlib import Path

import pytest

from src.xbrl.errors import XBRLParseError
from src.xbrl.fingerprint import context_fingerprint, unit_fingerprint
from src.xbrl.recon import recon_document

PROJECT_ROOT = Path(__file__).resolve().parents[1]
FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "xbrl"
DATA_XBRL_DIR = PROJECT_ROOT / "data" / "raw" / "nse" / "xbrl"

FIXTURES = [
    "tcs_consolidated.xml",
    "tcs_standalone.xml",
    "lt_standalone_revision.xml",
    "lt_consolidated.xml",
    "itc_consolidated.xml",
]

FIXTURE_IDENTITY = {
    "tcs_consolidated.xml": ("TCS", "consolidated"),
    "tcs_standalone.xml": ("TCS", "standalone"),
    "lt_standalone_revision.xml": ("LT", "standalone"),
    "lt_consolidated.xml": ("LT", "consolidated"),
    "itc_consolidated.xml": ("ITC", "consolidated"),
}

TAXONOMY_NS = "http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt"
XBRLI_NS = "http://www.xbrl.org/2003/instance"


@pytest.fixture(params=FIXTURES)
def fixture_name(request) -> str:
    return request.param


@pytest.fixture()
def report(fixture_name: str):
    return recon_document(FIXTURE_DIR / fixture_name)


@pytest.fixture()
def tcs_report():
    return recon_document(FIXTURE_DIR / "tcs_consolidated.xml")


ENTITY_IDENTIFIERS = {
    "tcs_consolidated.xml": "532540",
    "tcs_standalone.xml": "532540",
    "lt_standalone_revision.xml": "500510",
    "lt_consolidated.xml": "500510",
    "itc_consolidated.xml": "500875",
}

EXPECTED_UNITS = {
    "tcs_consolidated.xml": {"INR", "pure", "INRPerShare"},
    "tcs_standalone.xml": {"INR", "pure", "INRPerShare"},
    "lt_standalone_revision.xml": {"INR", "pure", "INRPerShare"},
    "lt_consolidated.xml": {"INR", "pure", "INRPerShare"},
    "itc_consolidated.xml": {"INR", "INRPerShare"},
}


def local(qn: str | None) -> str:
    if qn and qn.startswith("{") and "}" in qn:
        return qn[qn.index("}") + 1 :]
    return qn or ""


# ---------------------------------------------------------------------------
# Well-formedness and structure
# ---------------------------------------------------------------------------

def test_well_formed_and_root_is_xbrl(report):
    assert report.root_tag == f"{{{XBRLI_NS}}}xbrl"


def test_malformed_xml_raises(tmp_path):
    bad = tmp_path / "bad.xml"
    bad.write_text("<xbrli:xbrl><unclosed></xbrli:xbrl>", encoding="utf-8")
    with pytest.raises(XBRLParseError):
        recon_document(bad)


def test_namespace_map_includes_taxonomy(report):
    ns = report.namespace_map
    assert "in-capmkt" in ns
    assert ns["in-capmkt"] == TAXONOMY_NS
    assert ns["xbrli"] == XBRLI_NS


def test_schema_ref_points_to_icai_entry_schema(report):
    assert report.schema_ref_href == "in-capmkt-ent-2026-01-31.xsd"


def test_all_specimens_produce_facts(report):
    assert len(report.facts) > 0


# ---------------------------------------------------------------------------
# No scale / no sign attributes across the whole corpus
# ---------------------------------------------------------------------------

def test_no_scale_or_sign_attributes_anywhere(fixture_name):
    r = recon_document(FIXTURE_DIR / fixture_name)
    for fact in r.facts:
        assert fact.scale == 0, f"unexpected scale attr on {fact.concept}"
        assert fact.sign_attribute is None, f"unexpected sign attr on {fact.concept}"


# ---------------------------------------------------------------------------
# Contexts and fingerprints
# ---------------------------------------------------------------------------

def test_tcs_consolidated_context_counts():
    r = recon_document(FIXTURE_DIR / "tcs_consolidated.xml")
    assert len(r.contexts) == 84
    assert sum(1 for c in r.contexts if c.period_type == "instant") == 29
    assert sum(1 for c in r.contexts if c.period_type == "duration") == 55


def test_entity_scheme_and_identifier(report, fixture_name):
    one_i = next(c for c in report.contexts if c.id == "OneI")
    assert one_i.entity_scheme == "http://www.sebi.gov.in/in-capmkt/ScripCode"
    assert one_i.entity_identifier == ENTITY_IDENTIFIERS[fixture_name]


def test_dimension_member_uses_member_qname_not_tag():
    r = recon_document(FIXTURE_DIR / "tcs_consolidated.xml")
    ctx = next(c for c in r.contexts if c.id == "OneReportable1D")
    assert any(
        local(dim) == "ReportableSegmentsAxis" and local(member) == "ReportableSegments1Member"
        for dim, member in ctx.dimensions
    )
    assert all(local(member) != "explicitMember" for _, member in ctx.dimensions)


def test_context_fingerprint_dimension_order_invariance():
    dims_a = [("A", "x"), ("B", "y")]
    dims_b = [("B", "y"), ("A", "x")]
    fp_a = context_fingerprint("s", "id", "duration", "2026-01-01", "2026-03-31", None, dims_a)
    fp_b = context_fingerprint("s", "id", "duration", "2026-01-01", "2026-03-31", None, dims_b)
    assert fp_a == fp_b


def test_context_fingerprint_entity_is_distinguishing():
    fp_a = context_fingerprint("s", "532540", "instant", None, None, "2026-03-31", [])
    fp_b = context_fingerprint("s", "999999", "instant", None, None, "2026-03-31", [])
    assert fp_a != fp_b


def test_context_fingerprint_period_is_distinguishing():
    fp_q = context_fingerprint("s", "id", "duration", "2026-01-01", "2026-03-31", None, [])
    fp_y = context_fingerprint("s", "id", "duration", "2025-04-01", "2026-03-31", None, [])
    assert fp_q != fp_y


def test_context_fingerprint_member_is_distinguishing():
    seg1 = context_fingerprint("s", "id", "duration", "2026-01-01", "2026-03-31", None,
                               [("ReportableSegmentsAxis", "ReportableSegments1Member")])
    seg2 = context_fingerprint("s", "id", "duration", "2026-01-01", "2026-03-31", None,
                               [("ReportableSegmentsAxis", "ReportableSegments2Member")])
    assert seg1 != seg2


# ---------------------------------------------------------------------------
# Units
# ---------------------------------------------------------------------------

def test_units_per_specimen(report, fixture_name):
    ids = {u.id for u in report.units}
    assert EXPECTED_UNITS[fixture_name] <= ids


def test_divide_unit_fingerprint_keeps_numerator_denominator_separate():
    per_share = unit_fingerprint([], True, numerator=["iso4217:INR"], denominator=["xbrli:shares"])
    shares = unit_fingerprint([], True, numerator=["xbrli:shares"], denominator=["iso4217:INR"])
    assert per_share != shares


# ---------------------------------------------------------------------------
# Facts: raw lexical preservation
# ---------------------------------------------------------------------------

def test_raw_lexical_values_preserved_exactly(tcs_report):
    values = {
        f.context_ref: f.raw_value
        for f in tcs_report.facts
        if local(f.concept) == "ProvisionsCurrent"
    }
    assert values.get("OneI") == "13780000000"


def test_tcs_fact_counts(tcs_report):
    assert len(tcs_report.facts) == 432
    assert len(tcs_report.numeric_facts) == 329
    assert len(tcs_report.nonnumeric_facts) == 103
    assert tcs_report.interpretation_failures == 0


# ---------------------------------------------------------------------------
# Test C: Decimal interpretation (never float)
# ---------------------------------------------------------------------------

def test_interpreter_scale_rule():
    fact = _make_fact(raw="8991333", scale=5)
    assert fact.interpreted_value == Decimal("899133300000")


def test_interpreter_no_scale_means_identity():
    fact = _make_fact(raw="147510000000", scale=0)
    assert fact.interpreted_value == Decimal("147510000000")


def test_interpreter_negative_scale():
    fact = _make_fact(raw="1234", scale=-3)
    assert fact.interpreted_value == Decimal("1.234")


def test_interpreter_is_exact_decimal_not_float(tcs_report):
    fact = next(
        f
        for f in tcs_report.facts
        if local(f.concept) == "CurrentTaxLiabilities" and f.context_ref == "OneI"
    )
    assert fact.interpreted_value == Decimal("147510000000")
    assert isinstance(fact.interpreted_value, Decimal)
    assert fact.scale == 0


# ---------------------------------------------------------------------------
# Test E: sign handling is lexical, no sign attribute
# ---------------------------------------------------------------------------

def test_negative_values_are_lexical(tcs_report):
    fact = next(
        f
        for f in tcs_report.facts
        if local(f.concept) == "AdjustmentsForDecreaseIncreaseInInventories"
    )
    assert fact.raw_value == "-80000000"
    assert fact.lexical_negative is True
    assert fact.interpreted_value == Decimal("-80000000")


def test_positive_values_are_not_marked_negative(report):
    fact = next(f for f in report.facts if local(f.concept) == "RevenueFromOperations" and f.context_ref == "OneD")
    assert fact.lexical_negative is False
    assert fact.sign_attribute is None


def test_itc_has_lexical_negative():
    r = recon_document(FIXTURE_DIR / "itc_consolidated.xml")
    fact = next(f for f in r.facts if local(f.concept) == "ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade")
    assert fact.raw_value == "-27204200000"
    assert fact.lexical_negative is True


# ---------------------------------------------------------------------------
# Test F: duplicate classification
# ---------------------------------------------------------------------------

def test_duplicate_classification_exact_vs_semantic(tmp_path):
    xbrl = """
    <xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance"
        xmlns:iso4217="http://www.xbrl.org/2003/iso4217"
        xmlns:in-capmkt="http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt">
      <xbrli:context id="c1"><xbrli:entity>
        <xbrli:identifier scheme="s">123</xbrli:identifier>
      </xbrli:entity><xbrli:period><xbrli:instant>2026-03-31</xbrli:instant></xbrli:period></xbrli:context>
      <xbrli:unit id="INR"><xbrli:measure>iso4217:INR</xbrli:measure></xbrli:unit>
      <in-capmkt:A contextRef="c1" unitRef="INR" decimals="-7">100</in-capmkt:A>
      <in-capmkt:A contextRef="c1" unitRef="INR" decimals="-7">100</in-capmkt:A>
      <in-capmkt:A contextRef="c1" unitRef="INR" decimals="-7">200</in-capmkt:A>
      <in-capmkt:B contextRef="c1" unitRef="INR" decimals="-6">100</in-capmkt:B>
      <in-capmkt:B contextRef="c1" unitRef="INR" decimals="-6">100</in-capmkt:B>
      <in-capmkt:C contextRef="c1" unitRef="INR" decimals="-7">5</in-capmkt:C>
    </xbrli:xbrl>
    """
    p = tmp_path / "dups.xml"
    p.write_text(xbrl, encoding="utf-8")
    r = recon_document(p)

    assert len(r.exact_duplicates) == 2  # A (2 copies) and B (2 copies)
    a_dup = next(d for d in r.exact_duplicates if local(d["concept"]) == "A")
    assert a_dup["count"] == 2
    assert a_dup["signature"][1] == "100"

    assert len(r.semantic_duplicates) == 1  # A has distinct representations 100 vs 200
    a_sem = r.semantic_duplicates[0]
    assert local(a_sem["concept"]) == "A"
    assert a_sem["distinct_representations"] == 2


def test_duplicate_classification_on_real_tcs():
    r = recon_document(FIXTURE_DIR / "tcs_consolidated.xml")
    assert r.exact_duplicates == []
    assert len(r.semantic_duplicates) >= 1


# ---------------------------------------------------------------------------
# Concept / dimension inventories
# ---------------------------------------------------------------------------

def test_concept_inventory_sorted_and_taxonomy(report):
    assert report.concept_inventory == sorted(report.concept_inventory)
    assert any(local(c) == "RevenueFromOperations" for c in report.concept_inventory)


def test_dimension_inventory_tcs():
    r = recon_document(FIXTURE_DIR / "tcs_consolidated.xml")
    assert (
        f"{{{TAXONOMY_NS}}}ReportableSegmentsAxis",
        f"{{{TAXONOMY_NS}}}ReportableSegments1Member",
    ) in r.dimension_inventory


# ---------------------------------------------------------------------------
# Refinement 2.1: fixture provenance hash matches metadata.json
# ---------------------------------------------------------------------------

# Expected period_end for each fixture
FIXTURE_PERIOD_END = {
    "tcs_consolidated.xml": "2026-03-31",
    "tcs_standalone.xml": "2026-03-31",
    "lt_consolidated.xml": "2026-03-31",
    "lt_standalone_revision.xml": "2026-03-31",
    "itc_consolidated.xml": "2026-03-31",
}


def test_fixture_provenance_hash_matches_metadata(fixture_name):
    symbol, basis = FIXTURE_IDENTITY[fixture_name]
    expected_period_end = FIXTURE_PERIOD_END.get(fixture_name)
    meta = _find_metadata(symbol, basis, expected_period_end)
    assert meta is not None, (
        f"metadata.json not found for {symbol}/{basis} (period_end={expected_period_end}) under {DATA_XBRL_DIR}; "
        "cannot verify provenance"
    )
    fixture_sha = hashlib.sha256((FIXTURE_DIR / fixture_name).read_bytes()).hexdigest()
    assert fixture_sha == meta["sha256"], (
        f"fixture {fixture_name} is not byte-for-byte identical to the downloaded "
        f"{symbol}/{basis} filing (metadata sha256={meta['sha256']}, fixture={fixture_sha})"
    )


def _find_metadata(symbol: str, basis: str, expected_period_end: str | None = None) -> dict | None:
    if not DATA_XBRL_DIR.exists():
        return None
    for meta_path in DATA_XBRL_DIR.rglob("metadata.json"):
        with open(meta_path, encoding="utf-8") as f:
            data = json.load(f)
        if data.get("symbol") == symbol and data.get("basis") == basis:
            if expected_period_end is None or data.get("period_end") == expected_period_end:
                return data
    return None


def _make_fact(raw: str, scale: int):
    from src.xbrl.recon import FactInfo

    fact = FactInfo(
        concept="{urn}x",
        context_ref="c",
        context_fingerprint=None,
        unit_ref="INR",
        unit_fingerprint=None,
        decimals=None,
        scale=scale,
        raw_value=raw,
        is_numeric=True,
        lexical_negative=raw.strip().startswith("-"),
        sign_attribute=None,
    )
    return fact
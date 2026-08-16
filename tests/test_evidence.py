"""Phase 3A Financial Fact Evidence Layer tests.

Implements the approved test suite from docs/phase3a_design.md section 13
(T01-T30) plus failure-policy checks (T31-T35).
"""

from __future__ import annotations

import ast
import hashlib
import json
import time
from datetime import date
from decimal import Decimal
from pathlib import Path

import pytest

from src.xbrl.evidence import (
    EvidenceGenerationError,
    FilingMetadata,
    FinancialFactEvidence,
    build_evidence,
    evidence_to_csv,
    evidence_to_dict,
    evidence_to_json,
    write_evidence_report,
)
from src.xbrl.fact_engine import extract_document
from src.xbrl.models import (
    DimensionMember,
    ExtractionValidation,
    RawFact,
    Unit,
)
from src.xbrl.resolver import (
    ResolvedContext,
    ResolvedExtraction,
    ResolvedFact,
    extract_and_resolve,
)

FIXTURE_DIR = Path(__file__).resolve().parents[1] / "tests" / "fixtures" / "xbrl"
SYNTHETIC_DIR = FIXTURE_DIR / "synthetic"
PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATA_XBRL_DIR = PROJECT_ROOT / "data" / "raw" / "nse" / "xbrl"

REAL_SPECS = {
    "tcs_consolidated": FIXTURE_DIR / "tcs_consolidated.xml",
    "tcs_standalone": FIXTURE_DIR / "tcs_standalone.xml",
    "lt_consolidated": FIXTURE_DIR / "lt_consolidated.xml",
    "lt_standalone_revision": FIXTURE_DIR / "lt_standalone_revision.xml",
    "itc_consolidated": FIXTURE_DIR / "itc_consolidated.xml",
}

SYNTHETIC_SPECS = {
    "nil_fact": SYNTHETIC_DIR / "nil_fact.xml",
    "typed_member": SYNTHETIC_DIR / "typed_member.xml",
    "typed_nested": SYNTHETIC_DIR / "typed_nested.xml",
    "empty_member": SYNTHETIC_DIR / "empty_member.xml",
    "segment_vs_scenario": SYNTHETIC_DIR / "segment_vs_scenario.xml",
}

FIXTURE_IDENTITY = {
    "tcs_consolidated": ("TCS", "consolidated"),
    "tcs_standalone": ("TCS", "standalone"),
    "lt_consolidated": ("LT", "consolidated"),
    "lt_standalone_revision": ("LT", "standalone"),
    "itc_consolidated": ("ITC", "consolidated"),
}

COMPANY_NAMES = {
    "TCS": "Tata Consultancy Services",
    "LT": "Larsen & Toubro",
    "ITC": "ITC Limited",
}

EXPECTED_FACT_COUNTS = {
    "tcs_consolidated": 432,
    "tcs_standalone": 11611,
    "lt_consolidated": 501,
    "lt_standalone_revision": 9737,
    "itc_consolidated": 398,
}

_RESULT_CACHE: dict[str, ResolvedExtraction] = {}


def _resolved(name: str) -> ResolvedExtraction:
    if name not in _RESULT_CACHE:
        path = REAL_SPECS[name]
        symbol, basis = FIXTURE_IDENTITY[name]
        _RESULT_CACHE[name] = extract_and_resolve(
            path,
            filing_id=name,
            reporting_period_end=date(2026, 3, 31),
            basis=basis,
        )
    return _RESULT_CACHE[name]


def _file_sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _metadata(name: str, path: Path) -> FilingMetadata:
    symbol, basis = FIXTURE_IDENTITY[name]
    return FilingMetadata(
        filing_id=name,
        symbol=symbol,
        company_name=COMPANY_NAMES[symbol],
        period_end=date(2026, 3, 31),
        basis=basis,
        audit_status="audited",
        xbrl_url="https://nsearchives.nseindia.com/corporate/xbrl/" + path.name,
        source_xml_sha256=_file_sha256(path),
        source_xml_path=str(path),
    )


def _synth_metadata(name: str, path: Path) -> FilingMetadata:
    return FilingMetadata(
        filing_id=name,
        symbol="SYN",
        company_name="Synthetic Company",
        period_end=date(2026, 3, 31),
        basis="standalone",
        audit_status="audited",
        xbrl_url="https://example.com/synthetic/" + path.name,
        source_xml_sha256=_file_sha256(path),
        source_xml_path=str(path),
    )


def _synth_resolved(name: str, path: Path) -> ResolvedExtraction:
    return extract_and_resolve(
        path, filing_id=name, reporting_period_end=date(2026, 3, 31), basis="standalone"
    )


def _evidence(name: str) -> tuple[FinancialFactEvidence, ...]:
    return build_evidence(_resolved(name), _metadata(name, REAL_SPECS[name]))


def _handmade_fact(**overrides) -> RawFact:
    from typing import Any, cast

    base: dict[str, object] = dict(
        fact_id="f1",
        filing_id="handmade",
        concept_qname="{urn:test}C1",
        namespace_uri="urn:test",
        local_name="C1",
        raw_value="100",
        value_type="text",
        context_ref=None,
        context_fingerprint=None,
        unit_ref=None,
        unit_fingerprint=None,
        decimals=None,
        scale=None,
        sign=None,
        nil=False,
        dimensions=(),
        interpreted_value=None,
        lexical_negative=False,
        source_element="C1",
        source_line=None,
        source_ordinal=0,
        raw_xml_snippet=None,
    )
    base.update(overrides)
    return RawFact(**cast(dict[str, Any], base))


def _handmade_resolved(
    facts: tuple[RawFact, ...],
    contexts: tuple[ResolvedContext, ...] = (),
    units: tuple[Unit, ...] = (),
    document_sha256: str = "ab" * 32,
) -> ResolvedExtraction:
    return ResolvedExtraction(
        filing_id="handmade",
        path=Path("handmade.xml"),
        document_sha256=document_sha256,
        contexts=contexts,
        units=units,
        facts=tuple(ResolvedFact(fact=f, resolved_context=None, resolved_unit=None) for f in facts),
        validation=ExtractionValidation(
            xml_context_count=len(contexts),
            xml_unit_count=len(units),
            xml_fact_count=len(facts),
            mismatches=(),
        ),
    )


def _handmade_metadata(**overrides) -> FilingMetadata:
    from typing import Any, cast

    base: dict[str, object] = dict(
        filing_id="handmade",
        symbol="SYN",
        company_name="Synthetic Company",
        period_end=date(2026, 3, 31),
        basis="standalone",
        audit_status="audited",
        xbrl_url="https://example.com/synthetic/handmade.xml",
        source_xml_sha256="ab" * 32,
        source_xml_path="handmade.xml",
    )
    base.update(overrides)
    return FilingMetadata(**cast(dict[str, Any], base))


# T01: all facts preserved
def test_T01_all_facts_preserved():
    """T01: one evidence row per resolved fact for all real specimens."""
    for name in REAL_SPECS:
        evidence = _evidence(name)
        assert len(evidence) == len(_resolved(name).facts)


# T02: fact count equals Phase 2D
def test_T02_evidence_count_equals_phase2d():
    """T02: evidence count matches Phase 2D resolved fact count and validation."""
    for name in REAL_SPECS:
        resolved = _resolved(name)
        evidence = _evidence(name)
        assert len(evidence) == len(resolved.facts)
        assert len(evidence) == resolved.validation.xml_fact_count


# T03: exact duplicates remain distinct
def test_T03_exact_duplicates_remain_distinct():
    """T03: identical facts (same concept/context/value) stay separate rows."""
    f0 = _handmade_fact(
        fact_id="dup-0",
        source_ordinal=0,
        raw_value="100",
        value_type="numeric",
        interpreted_value=Decimal("100"),
    )
    f1 = _handmade_fact(
        fact_id="dup-1",
        source_ordinal=1,
        raw_value="100",
        value_type="numeric",
        interpreted_value=Decimal("100"),
    )
    resolved = _handmade_resolved((f0, f1))
    evidence = build_evidence(resolved, _handmade_metadata())
    assert len(evidence) == 2
    ids = [e.evidence_id for e in evidence]
    ordinals = [e.source_ordinal for e in evidence]
    assert len(set(ids)) == 2
    assert len(set(ordinals)) == 2


# T04: RPT repetitions remain distinct
def test_T04_rpt_repetitions_remain_distinct():
    """T04: repeated RPT template facts are not collapsed."""
    name = "tcs_standalone"
    resolved = _resolved(name)
    evidence = _evidence(name)
    from collections import Counter

    fact_counts = Counter(f.fact.local_name for f in resolved.facts)
    evidence_counts = Counter(e.local_name for e in evidence)
    for local, count in fact_counts.items():
        assert evidence_counts[local] == count
    assert evidence_counts["AmountOfRelatedPartyTransaction"] == 2094


# T05: source ordinal uniqueness
def test_T05_source_ordinal_uniqueness():
    """T05: source_ordinal unique within each filing."""
    for name in REAL_SPECS:
        evidence = _evidence(name)
        ordinals = [e.source_ordinal for e in evidence]
        assert len(set(ordinals)) == len(ordinals)


# T06: nil facts preserved
def test_T06_nil_facts_preserved():
    """T06: nil fact kept with nil=True, raw_value None, interpreted None."""
    path = SYNTHETIC_SPECS["nil_fact"]
    resolved = _synth_resolved("nil_fact", path)
    evidence = build_evidence(resolved, _synth_metadata("nil_fact", path))
    assert len(evidence) == 1
    row = evidence[0]
    assert row.nil is True
    assert row.raw_value is None
    assert row.interpreted_value is None
    assert row.value_type == "nil"


# T07: Decimal-only values
def test_T07_decimal_only_values():
    """T07: every interpreted_value is Decimal or None."""
    for name in REAL_SPECS:
        for row in _evidence(name):
            assert row.interpreted_value is None or isinstance(
                row.interpreted_value, Decimal
            )


# T08: no float in source
def test_T08_no_float_in_source():
    """T08: no float() calls or float literals in src/xbrl/."""
    issues = []
    for py_file in (PROJECT_ROOT / "src" / "xbrl").rglob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "float":
                    issues.append(f"{py_file}:{node.lineno}: float() call")
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                if node.value not in (0.0, 1.0, -1.0):
                    issues.append(f"{py_file}:{node.lineno}: float literal")
    assert issues == []


# T09: explicit dimensions preserved
def test_T09_explicit_dimensions_preserved():
    """T09: SegmentRevenue explicit dimension survives evidence generation."""
    evidence = _evidence("tcs_consolidated")
    segment = next(e for e in evidence if e.local_name == "SegmentRevenue")
    assert len(segment.dimensions) == 1
    dim = segment.dimensions[0]
    assert dim.member_kind == "explicit"
    assert dim.dimension_qname.endswith("ReportableSegmentsAxis")
    assert dim.member_qname is not None
    assert dim.member_qname.endswith("ReportableSegments1Member")
    assert dim.container == "scenario"


# T10: typed dimensions preserved
def test_T10_typed_dimensions_preserved():
    """T10: typed member inner XML recovered for synthetic typed member."""
    path = SYNTHETIC_SPECS["typed_member"]
    resolved = _synth_resolved("typed_member", path)
    evidence = build_evidence(resolved, _synth_metadata("typed_member", path))
    row = evidence[0]
    assert len(row.dimensions) == 1
    dim = row.dimensions[0]
    assert dim.member_kind == "typed"
    assert dim.member_value == "typed-value-123"
    assert dim.raw_typed_value == "typed-value-123"


# T11: nested typed XML preserved
def test_T11_nested_typed_xml_preserved():
    """T11: nested typed XML preserved verbatim as inner XML."""
    path = SYNTHETIC_SPECS["typed_nested"]
    resolved = _synth_resolved("typed_nested", path)
    evidence = build_evidence(resolved, _synth_metadata("typed_nested", path))
    row = evidence[0]
    assert len(row.dimensions) == 1
    dim = row.dimensions[0]
    assert dim.member_kind == "typed"
    assert dim.raw_typed_value is not None
    assert dim.raw_typed_value.strip() == "<test:InnerElement>inner-value</test:InnerElement>"


# T12: segment/scenario preserved
def test_T12_segment_scenario_preserved():
    """T12: per-dimension container matches the original segment/scenario."""
    path = SYNTHETIC_SPECS["segment_vs_scenario"]
    resolved = _synth_resolved("segment_vs_scenario", path)
    evidence = build_evidence(resolved, _synth_metadata("segment_vs_scenario", path))
    containers = sorted(e.dimensions[0].container for e in evidence)
    assert containers == ["scenario", "segment"]
    assert containers[0] != containers[1]


# T13: empty dimension member preserved
def test_T13_empty_dimension_member_preserved():
    """T13: empty explicit member preserved (member_qname == "" as Phase 2D)."""
    path = SYNTHETIC_SPECS["empty_member"]
    resolved = _synth_resolved("empty_member", path)
    evidence = build_evidence(resolved, _synth_metadata("empty_member", path))
    row = evidence[0]
    assert len(row.dimensions) == 1
    dim = row.dimensions[0]
    assert dim.member_kind == "explicit"
    assert dim.member_qname == ""
    assert dim.container == "segment"


# T14: provenance SHA-256 preserved
def test_T14_provenance_sha256_preserved():
    """T14: source_xml_sha256 matches document hash for all real specimens."""
    for name, path in REAL_SPECS.items():
        resolved = _resolved(name)
        evidence = _evidence(name)
        assert resolved.document_sha256 == _file_sha256(path)
        for row in evidence:
            assert row.source_xml_sha256 == resolved.document_sha256


# T15: evidence -> RawFact lineage
def test_T15_evidence_rawfact_lineage():
    """T15: every evidence row maps back to its RawFact via fact_id."""
    name = "tcs_consolidated"
    resolved = _resolved(name)
    evidence = _evidence(name)
    fact_map = {f.fact.fact_id: f.fact for f in resolved.facts}
    assert len(evidence) == len(fact_map)
    for row in evidence:
        fact = fact_map[row.fact_id]
        assert row.evidence_id == fact.fact_id
        assert row.qname == fact.concept_qname
        assert row.namespace_uri == fact.namespace_uri
        assert row.local_name == fact.local_name
        assert row.raw_value == (None if fact.nil else fact.raw_value)
        assert row.interpreted_value == fact.interpreted_value
        assert row.context_ref == fact.context_ref
        assert row.unit_ref == fact.unit_ref
        assert row.decimals == fact.decimals
        assert row.scale == fact.scale
        assert row.source_ordinal == fact.source_ordinal
        assert row.raw_fact_xml == fact.raw_xml_snippet


# T16: evidence -> ResolvedContext lineage
def test_T16_evidence_resolvedcontext_lineage():
    """T16: context fields map back to the resolved context."""
    name = "tcs_consolidated"
    resolved = _resolved(name)
    evidence = _evidence(name)
    ctx_map = {c.context_id: c for c in resolved.contexts}
    for row in evidence:
        if row.context_ref is None:
            continue
        ctx = ctx_map[row.context_ref]
        assert row.context_fingerprint == ctx.fingerprint
        assert row.period_type == ctx.period_type
        assert row.period_class == ctx.period_class
        assert row.instant == ctx.instant_date
        assert row.start_date == ctx.start_date
        assert row.end_date == ctx.end_date
        assert row.entity_scheme == ctx.entity_scheme
        assert row.entity_identifier == ctx.entity_identifier


# T17: deterministic JSON
def test_T17_deterministic_json():
    """T17: identical JSON output across runs."""
    evidence = _evidence("tcs_consolidated")
    first = evidence_to_json(evidence)
    second = evidence_to_json(evidence)
    assert first == second
    parsed = json.loads(first)
    assert isinstance(parsed, list)
    assert len(parsed) == len(evidence)


# T18: deterministic CSV
def test_T18_deterministic_csv():
    """T18: identical CSV output across runs."""
    evidence = _evidence("tcs_consolidated")
    first = evidence_to_csv(evidence)
    second = evidence_to_csv(evidence)
    assert first == second
    import csv as csv_module
    import io as io_module

    rows = list(csv_module.reader(io_module.StringIO(first)))
    assert len(rows) == len(evidence) + 1
    assert rows[0][0] == "evidence_id"


# T19: deterministic ordering
def test_T19_deterministic_ordering():
    """T19: evidence rows ordered by ascending source_ordinal."""
    for name in REAL_SPECS:
        evidence = _evidence(name)
        ordinals = [e.source_ordinal for e in evidence]
        assert ordinals == sorted(ordinals)
        assert len(set(ordinals)) == len(ordinals)


# T20: deterministic evidence IDs
def test_T20_deterministic_evidence_ids():
    """T20: identical evidence_id sets across runs."""
    first = _evidence("tcs_consolidated")
    second = _evidence("tcs_consolidated")
    assert [e.evidence_id for e in first] == [e.evidence_id for e in second]


# T21: DescriptionOf facts remain raw
def test_T21_descriptionof_facts_remain_raw():
    """T21: DescriptionOf facts carry no financial annotation."""
    evidence = _evidence("tcs_consolidated")
    desc = [e for e in evidence if e.local_name.startswith("DescriptionOf")]
    assert desc
    for row in desc:
        assert row.local_name.startswith("DescriptionOf")
        assert row.qname.endswith("}" + row.local_name)
    field_names = {f.name for f in FinancialFactEvidence.__dataclass_fields__.values()}
    for forbidden in ("financial_label", "canonical_name", "statement_type"):
        assert forbidden not in field_names


# T22: no canonical mapping
def test_T22_no_canonical_mapping():
    """T22: no canonical financial names used as mapping keys or values."""
    canonical_labels = {
        "pat",
        "profit after tax",
        "profit_after_tax",
        "ebitda",
        "net profit",
        "net_profit",
        "gross profit",
        "gross_profit",
        "total income",
        "total_income",
        "operating income",
        "operating_income",
    }
    issues = []
    for py_file in (PROJECT_ROOT / "src" / "xbrl").rglob("*.py"):
        source = py_file.read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Dict):
                for key in node.keys:
                    if isinstance(key, ast.Constant) and isinstance(key.value, str):
                        if key.value.strip().lower() in canonical_labels:
                            issues.append(f"{py_file}:{node.lineno}: {key.value!r}")
    assert issues == []


# T23: no statement classification
def test_T23_no_statement_classification():
    """T23: no statement/grouping fields or logic in evidence layer."""
    source = (PROJECT_ROOT / "src" / "xbrl" / "evidence.py").read_text(encoding="utf-8")
    forbidden = {"statement_type", "statement_category", "statement_section", "section"}
    field_names = {f.name for f in FinancialFactEvidence.__dataclass_fields__.values()}
    assert not (field_names & forbidden)
    assert "statement_type" not in source
    assert "P&L" not in source
    assert "balance_sheet" not in source


# T24: no aggregation
def test_T24_no_aggregation():
    """T24: no sum/aggregate calls in the evidence layer."""
    source = (PROJECT_ROOT / "src" / "xbrl" / "evidence.py").read_text(encoding="utf-8")
    tree = ast.parse(source)
    issues = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            func = node.func
            if isinstance(func, ast.Name) and func.id in ("sum", "reduce"):
                issues.append(f"evidence.py:{node.lineno}: {func.id}()")
    assert issues == []


# T25: performance remains linear
def test_T25_performance_linear():
    """T25: evidence generation for TCS standalone completes quickly."""
    name = "tcs_standalone"
    resolved = _resolved(name)
    metadata = _metadata(name, REAL_SPECS[name])
    start = time.monotonic()
    evidence = build_evidence(resolved, metadata)
    elapsed = time.monotonic() - start
    assert len(evidence) == 11611
    assert elapsed < 5.0, f"Evidence generation took {elapsed:.1f}s > 5s"


# T26: real specimen baseline counts
def test_T26_real_specimen_baseline_counts():
    """T26: evidence counts match the Phase 2D baselines."""
    for name, expected in EXPECTED_FACT_COUNTS.items():
        assert len(_evidence(name)) == expected


# T27: TCS standalone volume
def test_T27_tcs_standalone_volume():
    """T27: no data loss for the largest specimen."""
    evidence = _evidence("tcs_standalone")
    assert len(evidence) > 11000
    assert len(evidence) == 11611


# T28: performance regression
def test_T28_performance_regression():
    """T28: repeated evidence generation stays under the regression bound."""
    name = "tcs_standalone"
    resolved = _resolved(name)
    metadata = _metadata(name, REAL_SPECS[name])
    build_evidence(resolved, metadata)
    start = time.monotonic()
    evidence = build_evidence(resolved, metadata)
    elapsed = time.monotonic() - start
    assert len(evidence) == 11611
    assert elapsed < 5.0, f"Evidence generation took {elapsed:.1f}s > 5s"


# T29: JSON Decimal serialization
def test_T29_json_decimal_serialization():
    """T29: interpreted_value serializes as a string, not a JSON number."""
    evidence = _evidence("tcs_consolidated")
    parsed = json.loads(evidence_to_json(evidence))
    row = next(r for r in parsed if r["local_name"] == "ProfitLossForPeriod")
    assert row["interpreted_value"] == "137840000000"
    assert isinstance(row["interpreted_value"], str)
    assert row["raw_value"] == "137840000000"


# T30: FilingMetadata propagation
def test_T30_filing_metadata_propagation():
    """T30: provenance fields propagate from Phase 2A metadata.json."""
    meta_path = (
        DATA_XBRL_DIR
        / "TCS"
        / "2026-03-31"
        / "consolidated"
        / "audited"
        / "Original"
        / "metadata.json"
    )
    meta = json.loads(meta_path.read_text(encoding="utf-8"))
    name = "tcs_consolidated"
    metadata = FilingMetadata(
        filing_id=name,
        symbol=meta["symbol"],
        company_name=COMPANY_NAMES[meta["symbol"]],
        period_end=date.fromisoformat(meta["period_end"]),
        basis=meta["basis"],
        audit_status=meta["audit_status"],
        xbrl_url=meta["source_url"],
        source_xml_sha256=meta["sha256"],
        source_xml_path=str(REAL_SPECS[name]),
    )
    evidence = build_evidence(_resolved(name), metadata)
    row = evidence[0]
    assert row.symbol == "TCS"
    assert row.company_name == "Tata Consultancy Services"
    assert row.period_end == date(2026, 3, 31)
    assert row.basis == "consolidated"
    assert row.audit_status == "audited"
    assert row.xbrl_url.startswith("https://nsearchives.nseindia.com/corporate/xbrl/")
    assert row.source_xml_sha256 == meta["sha256"]
    assert row.source_xml_sha256 == _resolved(name).document_sha256


# T31: unresolved context fails loudly
def test_T31_unresolved_context_fails_loudly():
    """T31: fact referencing a missing context raises EvidenceGenerationError."""
    fact = _handmade_fact(context_ref="missing-ctx", value_type="text")
    resolved = _handmade_resolved((fact,))
    with pytest.raises(EvidenceGenerationError, match="unresolved context"):
        build_evidence(resolved, _handmade_metadata())


# T32: missing provenance fails loudly
def test_T32_missing_provenance_fails_loudly():
    """T32: empty required metadata field raises EvidenceGenerationError."""
    fact = _handmade_fact()
    resolved = _handmade_resolved((fact,))
    with pytest.raises(EvidenceGenerationError, match="provenance metadata"):
        build_evidence(resolved, _handmade_metadata(symbol=""))


# T33: sha256 mismatch fails loudly
def test_T33_sha256_mismatch_fails_loudly():
    """T33: provenance SHA-256 mismatch raises EvidenceGenerationError."""
    fact = _handmade_fact()
    resolved = _handmade_resolved((fact,))
    with pytest.raises(EvidenceGenerationError, match="SHA-256 mismatch"):
        build_evidence(resolved, _handmade_metadata(source_xml_sha256="ff" * 32))


# T34: invalid Decimal fails loudly
def test_T34_invalid_decimal_fails_loudly():
    """T34: numeric fact without an interpreted Decimal raises."""
    fact = _handmade_fact(
        value_type="numeric",
        raw_value="abc",
        interpreted_value=None,
    )
    resolved = _handmade_resolved((fact,))
    with pytest.raises(EvidenceGenerationError, match="interpreted Decimal"):
        build_evidence(resolved, _handmade_metadata())


# T35: unsupported value type fails loudly
def test_T35_unsupported_value_type_fails_loudly():
    """T35: unknown value type raises EvidenceGenerationError."""
    fact = _handmade_fact(value_type="bogus")
    resolved = _handmade_resolved((fact,))
    with pytest.raises(EvidenceGenerationError, match="unsupported value type"):
        build_evidence(resolved, _handmade_metadata())


# Human-readable report: representative facts with XBRL attribution
def test_report_shows_xbrl_concepts_not_canonical_labels():
    """Report displays qnames and the disclaimer, never canonical labels."""
    evidence = _evidence("tcs_consolidated")
    report = write_evidence_report(evidence, limit=10)
    assert "XBRL concept: " in report
    report = write_evidence_report(evidence, limit=200)
    assert "ProfitLossForPeriod" in report
    assert "ProfitLossForPeriod" in report
    assert "PAT" not in report
    assert "DISCLAIMER" in report
    assert "NOT canonical" in report
    assert f"Total evidence rows: {len(evidence)}" in report


# CSV is a lossless projection for the representative corpus
def test_csv_dimension_cell_is_json():
    """CSV encodes nested dimensions as deterministic JSON strings."""
    evidence = _evidence("tcs_consolidated")
    csv_text = evidence_to_csv(evidence)
    import csv as csv_module
    import io as io_module

    rows = list(csv_module.reader(io_module.StringIO(csv_text)))
    header = rows[0]
    assert "dimensions" in header
    segment_row = next(row for row in rows[1:] if row[header.index("qname")].endswith("SegmentRevenue"))
    dims = json.loads(segment_row[header.index("dimensions")])
    assert dims[0]["dimension_qname"].endswith("ReportableSegmentsAxis")

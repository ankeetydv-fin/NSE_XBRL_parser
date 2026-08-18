"""Tests for Local Storage (Part B)."""

import os
from decimal import Decimal
from pathlib import Path

import pytest

from src.xbrl.local_store import LocalStore, StoredObservation
from src.xbrl.package_panels import _build_tcs_panels
from src.xbrl.display_format import add_display_columns


# Fixture: store with TCS data
@pytest.fixture(scope="module")
def tcs_store(tcs_build_cache, tmp_path_factory):
    """Create a LocalStore with TCS panels loaded."""
    db_path = tmp_path_factory.mktemp("store") / "tcs_test.db"
    store = LocalStore(db_path)

    # Build and store panels (this will also store facts/filings)
    # We catch network errors and skip if data unavailable
    try:
        store.store_all_tcs_panels()
    except Exception as e:
        if "403" in str(e) or "Forbidden" in str(e) or "network" in str(e).lower():
            pytest.skip(f"Network unavailable for building panels: {e}")
        raise

    yield store

    # Cleanup
    if db_path.exists():
        db_path.unlink()


# =============================================================================
# STORE-01: storing and querying returns correct Decimal value
# =============================================================================

def test_store01_query_returns_decimal(tcs_store):
    """STORE-01: Querying returns correct Decimal value (not float)."""
    obs = tcs_store.query_panel("TCS", 2026, "RevenueFromOperations")
    assert obs is not None, "RevenueFromOperations not found for FY2026"
    assert obs.value is not None
    assert isinstance(obs.value, Decimal), f"Value is {type(obs.value)}, not Decimal"
    assert obs.value == Decimal("2670210000000"), f"Wrong value: {obs.value}"

    obs = tcs_store.query_panel("TCS", 2025, "RevenueFromOperations")
    assert obs is not None
    assert isinstance(obs.value, Decimal)
    assert obs.value == Decimal("2553240000000")

    # Test Balance Sheet item
    obs = tcs_store.query_panel("TCS", 2026, "Assets")
    assert obs is not None
    assert isinstance(obs.value, Decimal)


def test_store01_query_all_returns_decimals(tcs_store):
    """STORE-01: query_panel_all returns observations with Decimal values."""
    obs_list = tcs_store.query_panel_all("TCS", 2026)
    assert len(obs_list) > 0

    for obs in obs_list:
        if obs.value is not None:
            assert isinstance(obs.value, Decimal), \
                f"Non-Decimal value for {obs.line_item_key}: {type(obs.value)}"
            assert not isinstance(obs.value, float)


# =============================================================================
# STORE-02: provenance fields recoverable
# =============================================================================

def test_store02_provenance_recoverable(tcs_store):
    """STORE-02: All provenance fields are recoverable from storage."""
    obs = tcs_store.query_panel("TCS", 2026, "RevenueFromOperations")
    assert obs is not None

    # Required provenance fields
    assert obs.evidence_id, "evidence_id missing"
    assert obs.xbrl_sha256, "xbrl_sha256 missing"
    assert obs.filing_id, "filing_id missing"
    assert obs.source_concept_qname, "source_concept_qname missing"
    assert obs.raw_value is not None, "raw_value missing"
    assert obs.unit is not None, "unit missing"
    assert obs.period_class is not None, "period_class missing"
    assert obs.source_ordinal is not None, "source_ordinal missing"
    assert obs.dimensions is not None, "dimensions missing"

    # Verify types
    assert isinstance(obs.evidence_id, str)
    assert isinstance(obs.xbrl_sha256, str)
    assert isinstance(obs.filing_id, str)
    assert isinstance(obs.raw_value, str)
    assert isinstance(obs.unit, str)
    assert isinstance(obs.period_class, str)
    assert isinstance(obs.source_ordinal, int)


def test_store02_raw_facts_provenance(tcs_store):
    """STORE-02: Raw facts table also has full provenance."""
    facts = tcs_store.query_facts_by_qname(
        "TCS",
        "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}RevenueFromOperations",
        2026
    )
    assert len(facts) > 0, "No facts found for RevenueFromOperations 2026"

    fact = facts[0]
    assert fact["fact_id"]
    assert fact["evidence_id"]
    assert fact["source_ordinal"] is not None
    assert fact["qname"]
    assert fact["interpreted_value"] is not None
    # interpreted_value should be string-encoded Decimal
    Decimal(fact["interpreted_value"])  # Should not raise
    assert fact["context_fingerprint"]
    assert fact["unit_fingerprint"]
    assert fact["source_xml_sha256"]
    assert fact["filing_id"]


# =============================================================================
# STORE-03: no float in stored values
# =============================================================================

def test_store03_no_float_in_observations(tcs_store):
    """STORE-03: No float values in observations table."""
    obs_list = tcs_store.query_panel_all("TCS", 2026)
    for obs in obs_list:
        if obs.value is not None:
            assert isinstance(obs.value, Decimal)
            assert not isinstance(obs.value, float)
        # raw_value should be string
        if obs.raw_value is not None:
            assert isinstance(obs.raw_value, str)
            # Should be parseable as Decimal
            Decimal(obs.raw_value)


def test_store03_no_float_in_facts(tcs_store):
    """STORE-03: No float values in facts table."""
    facts = tcs_store.query_facts_by_qname(
        "TCS",
        "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}RevenueFromOperations"
    )
    for fact in facts:
        interp_val = fact["interpreted_value"]
        if interp_val:
            # Should be string-encoded Decimal
            Decimal(interp_val)
            assert "e" not in interp_val.lower(), f"Float notation in interpreted_value: {interp_val}"

        raw_val = fact["raw_value"]
        if raw_val:
            Decimal(raw_val)
            assert "e" not in raw_val.lower(), f"Float notation in raw_value: {raw_val}"


def test_store03_no_float_in_source_code():
    """STORE-03: Verify no float() calls in local_store.py source."""
    source_path = Path("src/xbrl/local_store.py")
    source = source_path.read_text(encoding="utf-8")

    lines = source.split("\n")
    for i, line in enumerate(lines, 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        if "float(" in line:
            if "#" in line:
                code_part = line.split("#")[0]
                if "float(" in code_part:
                    pytest.fail(f"float() call found in local_store.py line {i}: {line.strip()}")
            else:
                pytest.fail(f"float() call found in local_store.py line {i}: {line.strip()}")


# =============================================================================
# Additional: verify schema and multi-company support
# =============================================================================

def test_store_schema_exists(tcs_store):
    """Verify all required tables exist."""
    with tcs_store._conn() as conn:
        tables = conn.execute("""
            SELECT name FROM sqlite_master WHERE type='table'
        """).fetchall()
        table_names = {t[0] for t in tables}
        assert "filings" in table_names
        assert "facts" in table_names
        assert "observations" in table_names
        assert "panels" in table_names


def test_store_indexes_exist(tcs_store):
    """Verify indexes exist for query performance."""
    with tcs_store._conn() as conn:
        indexes = conn.execute("""
            SELECT name FROM sqlite_master WHERE type='index'
        """).fetchall()
        index_names = {i[0] for i in indexes}
        assert "idx_facts_filing" in index_names
        assert "idx_facts_qname" in index_names
        assert "idx_obs_symbol_year" in index_names
        assert "idx_obs_line_item" in index_names
        assert "idx_panels_symbol" in index_names


def test_store_filing_metadata(tcs_store):
    """Verify filing metadata is stored."""
    filings = tcs_store.query_filing("TCS/2026-03-31/consolidated/audited/Original")
    assert filings is not None
    assert filings["symbol"] == "TCS"
    assert filings["basis"] == "consolidated"
    assert filings["audit_status"] == "audited"
    assert filings["financial_year"] == 2026
    assert filings["xbrl_sha256"]


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
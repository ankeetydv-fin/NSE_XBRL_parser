"""Row-level regression tests for the TCS Consolidated Cash Flow profile.

Locks the cash flow profile (docs/tcs_consolidated_cf_profile.json) to the
values verified against the raw FY2026 / FY2025 consolidated audited XBRL
filings (data/raw/nse/xbrl/TCS/<year>-03-31/consolidated/audited/Original/filing.xml)
and against the reported iXBRL cash flow tables.

Covered mappings (all cross-checked against the reported iXBRL rows):
- "Profit for the year"  -> ProfitLossForPeriod
- "Net increase/decrease in cash and cash equivalents" ->
    IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges
- Interest received / dividends received (investing), interest paid /
  dividends paid (financing), purchase of intangible assets, purchase of
  PPE, purchase/proceeds of investments.
"""

from decimal import Decimal
from pathlib import Path

from src.xbrl.historical import build_year_snapshot
from src.xbrl.presentation_profile import load_profile
from src.xbrl.statement_assembly import assemble_statement_panel

ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "docs" / "tcs_consolidated_cf_profile.json"

_DATA_DIR = str(ROOT / "data")


def _get_snapshots():
    snapshots = []
    for fy in [2025, 2026]:
        snapshot, _ = build_year_snapshot(
            "TCS", "consolidated", "audited", fy,
            data_dir=_DATA_DIR, verify_urls=False,
        )
        assert snapshot is not None, f"FY{fy} TCS snapshot not found"
        snapshots.append(snapshot)
    return snapshots


def _cf_panel():
    snapshots = _get_snapshots()
    return assemble_statement_panel(
        snapshots,
        profile=load_profile(str(PROFILE_PATH)),
        period_class_filter=None,
    )


def _obs(panel, line_item_key: str, fy: int):
    for li in panel.line_items:
        if li.source_concept_qname == line_item_key:
            return li.observations[fy]
    return None


def _assert_observed(panel, line_item_key: str, fy: int, expected: int):
    obs = _obs(panel, line_item_key, fy)
    assert obs is not None, f"{line_item_key} FY{fy}: row missing from CF panel"
    assert obs.status == "OBSERVED", (
        f"{line_item_key} FY{fy}: status {obs.status}, expected OBSERVED"
    )
    assert obs.value == Decimal(expected), (
        f"{line_item_key} FY{fy}: value {obs.value}, expected {expected}"
    )
    return obs


# =============================================================================
# CF-01: Profit for the year (row 2) -> ProfitLossForPeriod
# =============================================================================

def test_cf01_profit_for_year_fy2026():
    """TCS FY2026 CF 'Profit for the year' == 494540000000 (ProfitLossForPeriod)."""
    panel = _cf_panel()
    obs = _assert_observed(panel, "ProfitLossForPeriod", 2026, 494540000000)
    assert obs.raw_value == "494540000000"


def test_cf01_profit_for_year_fy2025():
    """TCS FY2025 CF 'Profit for the year' == 487970000000 (ProfitLossForPeriod)."""
    panel = _cf_panel()
    obs = _assert_observed(panel, "ProfitLossForPeriod", 2025, 487970000000)
    assert obs.raw_value == "487970000000"


# =============================================================================
# CF-02: Net change in cash (row 36) -> before effect of exchange rate changes
# =============================================================================

def test_cf02_net_change_in_cash_fy2026():
    """TCS FY2026 net change in cash == -28840000000 (before FX effect)."""
    panel = _cf_panel()
    obs = _assert_observed(
        panel,
        "IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges",
        2026,
        -28840000000,
    )
    assert obs.raw_value == "-28840000000"


def test_cf02_net_change_in_cash_fy2025():
    """TCS FY2025 net change in cash == -8480000000 (before FX effect)."""
    panel = _cf_panel()
    obs = _assert_observed(
        panel,
        "IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges",
        2025,
        -8480000000,
    )
    assert obs.raw_value == "-8480000000"


# =============================================================================
# CF-03: Profile metadata / labels locked
# =============================================================================

def test_cf03_profile_row2_is_profit_for_year():
    """Profile row 2 label is 'Profit for the year' mapped to ProfitLossForPeriod."""
    profile = load_profile(str(PROFILE_PATH))
    row = next(r for r in profile.rows if r.order == 2)
    assert row.label == "Profit for the year"
    assert row.line_item_key == "ProfitLossForPeriod"
    assert row.qname_map == {
        "2026-01-31": "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}ProfitLossForPeriod",
        "2025-01-31": "{http://www.sebi.gov.in/xbrl/2025-01-31/in-capmkt}ProfitLossForPeriod",
    }


def test_cf03_profile_row36_uses_before_fx_concept():
    """Profile row 36 maps to IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges."""
    profile = load_profile(str(PROFILE_PATH))
    row = next(r for r in profile.rows if r.order == 36)
    assert row.line_item_key == (
        "IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges"
    )
    assert row.qname_map == {
        "2026-01-31": "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}"
        "IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges",
        "2025-01-31": "{http://www.sebi.gov.in/xbrl/2025-01-31/in-capmkt}"
        "IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges",
    }


# =============================================================================
# CF-04: Interest / dividend rows (confirmed against iXBRL reported tables)
# =============================================================================

def test_cf04_interest_received_matches_reported():
    """Interest received (investing): FY2026=840000000, FY2025=30560000000."""
    panel = _cf_panel()
    _assert_observed(panel, "InterestReceivedClassifiedAsInvestingActivities", 2026, 840000000)
    _assert_observed(panel, "InterestReceivedClassifiedAsInvestingActivities", 2025, 30560000000)


def test_cf04_dividends_received_matches_reported():
    """Dividends received (investing): FY2026=30080000000, FY2025=400000000."""
    panel = _cf_panel()
    _assert_observed(panel, "DividendsReceivedClassifiedAsInvestingActivities", 2026, 30080000000)
    _assert_observed(panel, "DividendsReceivedClassifiedAsInvestingActivities", 2025, 400000000)


def test_cf04_interest_paid_matches_reported():
    """Interest paid (financing): FY2026=9010000000, FY2025=8400000000."""
    panel = _cf_panel()
    _assert_observed(panel, "InterestPaidClassifiedAsFinancingActivities", 2026, 9010000000)
    _assert_observed(panel, "InterestPaidClassifiedAsFinancingActivities", 2025, 8400000000)


def test_cf04_dividends_paid_matches_reported():
    """Dividends paid (financing): FY2026=395710000000, FY2025=449620000000."""
    panel = _cf_panel()
    _assert_observed(panel, "DividendsPaidClassifiedAsFinancingActivities", 2026, 395710000000)
    _assert_observed(panel, "DividendsPaidClassifiedAsFinancingActivities", 2025, 449620000000)


# =============================================================================
# CF-05: Purchase / proceeds rows (reported signs preserved; no negation)
# =============================================================================

def test_cf05_purchase_intangible_assets():
    """Purchase of intangible assets: FY2026=4080000000, FY2025=10200000000 (reported positive)."""
    panel = _cf_panel()
    _assert_observed(panel, "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities", 2026, 4080000000)
    _assert_observed(panel, "PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities", 2025, 10200000000)


def test_cf05_purchase_ppe():
    """Purchase of PPE: FY2026=36700000000, FY2025=29170000000 (reported positive)."""
    panel = _cf_panel()
    _assert_observed(panel, "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", 2026, 36700000000)
    _assert_observed(panel, "PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", 2025, 29170000000)


def test_cf05_purchase_and_proceeds_of_investments_are_zero():
    """Purchase/Proceeds of investments rows are 0 in both years (as reported)."""
    panel = _cf_panel()
    _assert_observed(
        panel,
        "OtherCashPaymentsToAcquireEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities",
        2026, 0,
    )
    _assert_observed(
        panel,
        "OtherCashPaymentsToAcquireEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities",
        2025, 0,
    )
    _assert_observed(
        panel,
        "OtherCashReceiptsFromSalesOfEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities",
        2026, 0,
    )
    _assert_observed(
        panel,
        "OtherCashReceiptsFromSalesOfEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities",
        2025, 0,
    )


def test_cf05_reported_signs_preserved_no_negation():
    """Investing outflows keep the reported (positive) sign; raw values untouched."""
    panel = _cf_panel()
    for key, fy, expected in [
        ("PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities", 2026, 4080000000),
        ("PurchaseOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities", 2026, 36700000000),
        ("InterestPaidClassifiedAsFinancingActivities", 2026, 9010000000),
        ("DividendsPaidClassifiedAsFinancingActivities", 2026, 395710000000),
    ]:
        obs = _obs(panel, key, fy)
        assert obs is not None and obs.status == "OBSERVED"
        value = obs.value
        assert value is not None
        assert value > 0, f"{key} FY{fy} must stay positive as reported (got {value})"
        assert value == Decimal(expected)
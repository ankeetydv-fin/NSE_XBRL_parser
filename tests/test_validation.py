"""Financial statement validation layer tests (V01–V07).

- V01–V03 use real TCS consolidated XBRL data (network/data dependent;
  marked ``integration`` and skipped in CI via ``-m "not integration"``).
- V04–V07 are pure unit tests on synthetic in-memory panels.
"""

import ast
import json
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.xbrl.validation import (
    FACT_MISSING,
    ValidationResult,
    validate_balance_sheet,
    validate_cash_flow,
    validate_profit_consistency,
    validate_statements,
)

ROOT = Path(__file__).resolve().parent.parent
VALIDATION_SOURCE = Path(ROOT / "src" / "xbrl" / "validation.py")


# =============================================================================
# Synthetic panel builders (Decimal-only, OBSERVED/ABSENT statuses)
# =============================================================================


def _obs(
    value: str,
    qname: str,
    raw_value: str | None = None,
    display_value: str | None = None,
):
    return SimpleNamespace(
        status="OBSERVED",
        value=Decimal(value),
        raw_value=raw_value if raw_value is not None else value,
        display_value=display_value,
        source_concept_qname=qname,
    )


def _li(key: str, label: str, observations: dict[int, object]):
    return SimpleNamespace(
        source_concept_qname=key,
        label=label,
        observations=observations,
    )


def _panel(years, line_items):
    return SimpleNamespace(
        symbol="TCS",
        basis="consolidated",
        audit_status="audited",
        years=tuple(years),
        line_items=list(line_items),
    )


def _balanced_bs_panel():
    assets = _li("Assets", "TOTAL ASSETS", {2026: _obs("706980000000", "{...}Assets")})
    el = _li(
        "EquityAndLiabilities",
        "TOTAL EQUITY AND LIABILITIES",
        {2026: _obs("706980000000", "{...}EquityAndLiabilities")},
    )
    return _panel([2026], [assets, el])


def _balanced_cf_panel():
    items = {
        "CashAndCashEquivalentsBeginningOfPeriod": ("1000000000", "Cash and cash equivalents at beginning of period"),
        "CashFlowsFromUsedInOperatingActivities": ("123450000000", "Net cash generated from operating activities"),
        "CashFlowsFromUsedInInvestingActivities": ("-2000000000", "Net cash used in investing activities"),
        "CashFlowsFromUsedInFinancingActivities": ("-10000000000", "Net cash used in financing activities"),
        "EffectOfExchangeRateChangesOnCashAndCashEquivalents": ("50000000", "Effect of exchange rate changes"),
        "CashAndCashEquivalentsEndOfPeriod": ("112500000000", "Cash and cash equivalents at end of period"),
    }
    line_items = [
        _li(key, label, {2026: _obs(value, "{...}" + key)})
        for key, (value, label) in items.items()
    ]
    return _panel([2026], line_items)


def _pl_panel(profit: str):
    return _panel(
        [2026],
        [_li("ProfitLossForPeriod", "Total profit (loss) for period", {2026: _obs(profit, "{...}ProfitLossForPeriod")})],
    )


# =============================================================================
# Real TCS data tests (V01–V03)
# =============================================================================

def _real_tcs_panels():
    """Build TCS PL/BS/CF panels from local data (requires network + data dir)."""
    from src.xbrl.display_format import add_display_columns
    from src.xbrl.historical import build_year_snapshot
    from src.xbrl.presentation_profile import load_profile
    from src.xbrl.statement_assembly import assemble_statement_panel

    snapshots = []
    for fy in (2025, 2026):
        snapshot, _warnings = build_year_snapshot(
            "TCS", "consolidated", "audited", fy, data_dir="data", verify_urls=False
        )
        if snapshot is not None:
            snapshots.append(snapshot)
    if len(snapshots) < 2:
        pytest.skip("TCS snapshots unavailable (network/data required)")

    pl_panel = assemble_statement_panel(
        snapshots,
        profile=load_profile(ROOT / "docs" / "tcs_consolidated_pl_profile.json"),
        period_class_filter="full_financial_year",
    )
    bs_panel = assemble_statement_panel(
        snapshots,
        profile=load_profile(ROOT / "docs" / "tcs_consolidated_bs_profile.json"),
        period_class_filter="fy_end_instant",
    )
    cf_panel = assemble_statement_panel(
        snapshots,
        profile=load_profile(ROOT / "docs" / "tcs_consolidated_cf_profile.json"),
        period_class_filter=None,
    )
    return add_display_columns(pl_panel), add_display_columns(bs_panel), add_display_columns(cf_panel)


@pytest.mark.integration
def test_v01_tcs_balance_sheet_balances():
    """V01: TCS Balance Sheet total assets == total equity and liabilities."""
    _pl, bs_panel, _cf = _real_tcs_panels()
    result = validate_balance_sheet(bs_panel)
    assert result.passed is True, f"TCS balance sheet failed: {result.message}"
    assert result.difference == Decimal(0)
    assert result.message == "BALANCE_SHEET_BALANCED"
    assert result.left_side["qname"] is not None
    assert result.right_side["qname"] is not None


@pytest.mark.integration
def test_v02_tcs_cash_flow_reconciles():
    """V02: TCS cash flow reconciles begin + operating + investing + financing + fx = end."""
    _pl, _bs, cf_panel = _real_tcs_panels()
    result = validate_cash_flow(cf_panel)
    assert result.passed is True, f"TCS cash flow failed: {result.message}"
    assert result.difference == Decimal(0)
    assert result.message == "CASH_FLOW_RECONCILED"


@pytest.mark.integration
def test_v03_tcs_profit_consistent():
    """V03: TCS P&L ProfitLossForPeriod == Cash Flow ProfitLossForPeriod.

    The reported cash flow statement begins with "Profit for the year"
    (ProfitLossForPeriod), not ProfitBeforeTax. Regression values:
    FY2026 = 494540000000 and FY2025 = 487970000000 on both sides.
    """
    pl_panel, _bs, cf_panel = _real_tcs_panels()
    result = validate_profit_consistency(pl_panel, cf_panel)
    assert result.passed is True, f"TCS profit mismatch: {result.message}"
    assert result.difference == Decimal(0)
    assert result.message == "PROFIT_CONSISTENT"

    def _profit_obs(panel):
        for li in panel.line_items:
            if li.source_concept_qname == "ProfitLossForPeriod":
                return li.observations
        return None

    pl_obs = _profit_obs(pl_panel)
    cf_obs = _profit_obs(cf_panel)
    assert pl_obs is not None and cf_obs is not None
    for fy, expected in [(2026, 494540000000), (2025, 487970000000)]:
        assert pl_obs[fy].status == "OBSERVED"
        assert cf_obs[fy].status == "OBSERVED"
        assert pl_obs[fy].value == Decimal(expected)
        assert cf_obs[fy].value == Decimal(expected)


# =============================================================================
# Unit tests (V04–V07)
# =============================================================================

def test_v04_missing_fact_returns_fact_missing():
    """V04: missing fact -> passed=False with message FACT_MISSING."""
    bs_panel = _panel([2026], [_li("Assets", "TOTAL ASSETS", {2026: _obs("100", "{...}Assets")})])
    result = validate_balance_sheet(bs_panel)
    assert result.passed is False
    assert result.message == FACT_MISSING
    assert result.difference is None
    assert result.right_side["qname"] is None

    cf_result = validate_cash_flow(_panel([2026], []))
    assert cf_result.passed is False
    assert cf_result.message == FACT_MISSING

    profit_result = validate_profit_consistency(_pl_panel("100"), _pl_panel("100"))
    assert profit_result.passed is True
    empty_pl = _panel([2026], [])
    profit_result = validate_profit_consistency(empty_pl, empty_pl)
    assert profit_result.passed is False
    assert profit_result.message == FACT_MISSING


def test_v05_mismatch_returns_failed_with_difference():
    """V05: mismatch -> passed=False and non-zero difference."""
    bs_panel = _panel(
        [2026],
        [
            _li("Assets", "TOTAL ASSETS", {2026: _obs("1000", "{...}Assets")}),
            _li(
                "EquityAndLiabilities",
                "TOTAL EQUITY AND LIABILITIES",
                {2026: _obs("990", "{...}EquityAndLiabilities")},
            ),
        ],
    )
    result = validate_balance_sheet(bs_panel)
    assert result.passed is False
    assert result.difference == Decimal("10")
    assert result.difference != 0
    assert result.message.startswith("MISMATCH")

    bad_cf = _balanced_cf_panel()
    bad_cf.line_items[5] = _li(
        "CashAndCashEquivalentsEndOfPeriod",
        "Cash and cash equivalents at end of period",
        {2026: _obs("112400000000", "{...}CashAndCashEquivalentsEndOfPeriod")},
    )
    cf_result = validate_cash_flow(bad_cf)
    assert cf_result.passed is False
    assert cf_result.difference != 0

    profit_result = validate_profit_consistency(_pl_panel("100"), _pl_panel("101"))
    assert profit_result.passed is False
    assert profit_result.difference == Decimal("-1")


def test_v06_no_float_in_validation_source():
    """V06: validation.py contains no float() calls and no float literals."""
    source = VALIDATION_SOURCE.read_text(encoding="utf-8")
    assert "float(" not in source
    tree = ast.parse(source)
    for node in ast.walk(tree):
        assert not (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Name)
            and node.func.id == "float"
        ), f"float() call at line {getattr(node, 'lineno', '?')}"
        assert not (
            isinstance(node, ast.Constant) and isinstance(node.value, float)
        ), f"float literal {node.value} at line {getattr(node, 'lineno', '?')}"


def test_v07_deterministic_output():
    """V07: same panel -> identical results across runs and as JSON."""
    pl_panel = _pl_panel("494540000000")
    bs_panel = _balanced_bs_panel()
    cf_panel = _balanced_cf_panel()

    first = validate_statements(pl_panel, bs_panel, cf_panel)
    second = validate_statements(pl_panel, bs_panel, cf_panel)
    assert first == second

    def _dump(results):
        return json.dumps(
            [
                {
                    "check_name": r.check_name,
                    "passed": r.passed,
                    "left_side": r.left_side,
                    "right_side": r.right_side,
                    "difference": str(r.difference),
                    "message": r.message,
                }
                for r in results
            ],
            sort_keys=True,
        )

    assert _dump(first) == _dump(second)
    payload = json.loads(_dump(first))
    assert [r["check_name"] for r in payload] == [
        "balance_sheet",
        "cash_flow",
        "profit_consistency",
    ]


def test_v01_synthetic_balance_sheet_balances():
    """Synthetic BS (matching V01 semantics): balanced panel passes."""
    result = validate_balance_sheet(_balanced_bs_panel())
    assert result.passed is True
    assert result.difference == Decimal(0)


def test_v02_synthetic_cash_flow_reconciles():
    """Synthetic CF (matching V02 semantics): reconciled panel passes."""
    result = validate_cash_flow(_balanced_cf_panel())
    assert result.passed is True
    assert result.difference == Decimal(0)


def test_v03_synthetic_profit_consistent():
    """Synthetic profit (matching V03 semantics): equal profit passes."""
    result = validate_profit_consistency(_pl_panel("494540000000"), _pl_panel("494540000000"))
    assert result.passed is True
    assert result.message == "PROFIT_CONSISTENT"


def test_validation_result_fields():
    """ValidationResult carries the required fields."""
    result = validate_balance_sheet(_balanced_bs_panel())
    assert isinstance(result, ValidationResult)
    assert set(result.left_side) == {"qname", "label", "raw_value", "display_value"}
    assert set(result.right_side) == {"qname", "label", "raw_value", "display_value"}
    assert isinstance(result.difference, Decimal)
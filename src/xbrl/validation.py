"""Financial statement validation layer.

Cross-checks reported statement totals using only raw Decimal values from
OBSERVED observations. No float, no aggregation, no sign or label derivation.
Concept alignment uses the configured line_item_key mapping below
(no runtime label matching).

Each check returns a :class:`ValidationResult`:

- ``left_side`` / ``right_side`` describe the two reported facts compared.
- ``difference`` is the exact Decimal difference (``left - right`` for
  balance-sheet and profit checks; the cash-flow reconciliation residual for
  the cash-flow check).
- Missing facts yield ``passed=False`` with ``message == "FACT_MISSING"``.
"""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal
from typing import Any, Optional

VALIDATION_PROFILE: dict[str, dict[str, str]] = {
    "balance_sheet": {
        "total_assets": "Assets",
        "total_equity_and_liabilities": "EquityAndLiabilities",
    },
    "cash_flow": {
        "cash_begin": "CashAndCashEquivalentsBeginningOfPeriod",
        "operating": "CashFlowsFromUsedInOperatingActivities",
        "investing": "CashFlowsFromUsedInInvestingActivities",
        "financing": "CashFlowsFromUsedInFinancingActivities",
        "fx_effect": "EffectOfExchangeRateChangesOnCashAndCashEquivalents",
        "cash_end": "CashAndCashEquivalentsEndOfPeriod",
    },
    "profit": {
        "profit_for_year": "ProfitLossForPeriod",
    },
}

FACT_MISSING = "FACT_MISSING"


@dataclass(frozen=True, slots=True)
class ValidationResult:
    check_name: str
    passed: bool
    left_side: dict[str, Any]
    right_side: dict[str, Any]
    difference: Optional[Decimal]
    message: str


def _side_dict(line_item: Any, observation: Any) -> dict[str, Any]:
    """Deterministic fact descriptor: qname, label, raw_value, display_value."""
    return {
        "qname": observation.source_concept_qname or line_item.source_concept_qname,
        "label": line_item.label or "",
        "raw_value": observation.raw_value,
        "display_value": observation.display_value,
    }


def _missing_side() -> dict[str, Any]:
    return {"qname": None, "label": None, "raw_value": None, "display_value": None}


def _find_observation(panel: Any, line_item_key: str, year: int) -> tuple[Any, Any]:
    """Return ``(line_item, observation)`` for one concept key and year.

    Only OBSERVED observations with a non-None Decimal ``value`` qualify.
    """
    for li in panel.line_items:
        if li.source_concept_qname != line_item_key:
            continue
        obs = li.observations.get(year)
        if obs is not None and obs.status == "OBSERVED" and obs.value is not None:
            return li, obs
    return None, None


def _target_year(panel: Any, keys: tuple[str, ...]) -> Optional[int]:
    """Most recent panel year where every required key is OBSERVED."""
    for year in sorted(panel.years, reverse=True):
        if all(_find_observation(panel, key, year)[1] is not None for key in keys):
            return year
    return None


def _fact_missing(
    check_name: str,
    panel: Any,
    keys: tuple[str, ...],
    sides: tuple[dict[str, Any], dict[str, Any]],
) -> ValidationResult:
    return ValidationResult(
        check_name=check_name,
        passed=False,
        left_side=sides[0],
        right_side=sides[1],
        difference=None,
        message=FACT_MISSING,
    )


def validate_balance_sheet(panel: Any) -> ValidationResult:
    """Check reported Total Assets equals Total Equity + Liabilities.

    Uses raw Decimal values from OBSERVED observations of the latest year
    where both facts are present. Missing facts are never calculated:
    ``passed=False`` with ``message == "FACT_MISSING"``.
    """
    profile = VALIDATION_PROFILE["balance_sheet"]
    keys = (profile["total_assets"], profile["total_equity_and_liabilities"])
    year = _target_year(panel, keys)

    if year is None:
        return _fact_missing("balance_sheet", panel, keys, (_missing_side(), _missing_side()))

    assets_li, assets_obs = _find_observation(panel, keys[0], year)
    el_li, el_obs = _find_observation(panel, keys[1], year)

    assets = assets_obs.value
    equity_liabilities = el_obs.value
    difference = assets - equity_liabilities
    passed = difference == 0
    message = (
        "BALANCE_SHEET_BALANCED"
        if passed
        else f"MISMATCH: total assets != total equity and liabilities (difference {difference})"
    )
    return ValidationResult(
        check_name="balance_sheet",
        passed=passed,
        left_side=_side_dict(assets_li, assets_obs),
        right_side=_side_dict(el_li, el_obs),
        difference=Decimal(0) if passed else difference,
        message=message,
    )


def validate_cash_flow(panel: Any) -> ValidationResult:
    """Reconcile CashBegin + Operating + Investing + Financing + FX = CashEnd.

    Uses only raw Decimal values from OBSERVED observations. Signs are taken
    exactly as reported; no sign derivation. If any of the six facts is
    missing, ``passed=False`` with ``message == "FACT_MISSING"``.
    """
    profile = VALIDATION_PROFILE["cash_flow"]
    keys = (
        profile["cash_begin"],
        profile["operating"],
        profile["investing"],
        profile["financing"],
        profile["fx_effect"],
        profile["cash_end"],
    )
    year = _target_year(panel, keys)

    if year is None:
        return _fact_missing("cash_flow", panel, keys, (_missing_side(), _missing_side()))

    begin_li, begin_obs = _find_observation(panel, keys[0], year)
    operating_li, operating_obs = _find_observation(panel, keys[1], year)
    investing_li, investing_obs = _find_observation(panel, keys[2], year)
    financing_li, financing_obs = _find_observation(panel, keys[3], year)
    fx_li, fx_obs = _find_observation(panel, keys[4], year)
    end_li, end_obs = _find_observation(panel, keys[5], year)

    reconciled = (
        begin_obs.value
        + operating_obs.value
        + investing_obs.value
        + financing_obs.value
        + fx_obs.value
    )
    cash_end = end_obs.value
    difference = reconciled - cash_end
    passed = difference == 0
    message = (
        "CASH_FLOW_RECONCILED"
        if passed
        else (
            "MISMATCH: cash_begin + operating + investing + financing + fx_effect "
            f"!= cash_end (difference {difference})"
        )
    )
    return ValidationResult(
        check_name="cash_flow",
        passed=passed,
        left_side=_side_dict(end_li, end_obs),
        right_side=_side_dict(begin_li, begin_obs),
        difference=Decimal(0) if passed else difference,
        message=message,
    )


def validate_profit_consistency(pl_panel: Any, cf_panel: Any) -> ValidationResult:
    """Compare P&L ProfitLossForPeriod with Cash Flow ProfitLossForPeriod.

    QNames may differ between panels; alignment uses the configured
    ``VALIDATION_PROFILE`` line_item_key (no label derivation). If either
    fact is missing, ``passed=False`` with ``message == "FACT_MISSING"``.
    """
    profile = VALIDATION_PROFILE["profit"]
    key = profile["profit_for_year"]
    years = sorted(set(pl_panel.years) & set(cf_panel.years), reverse=True)

    pl_li = pl_obs = None
    cf_li = cf_obs = None
    year = None
    for candidate in years:
        pl_li, pl_obs = _find_observation(pl_panel, key, candidate)
        cf_li, cf_obs = _find_observation(cf_panel, key, candidate)
        if pl_obs is not None and cf_obs is not None:
            year = candidate
            break

    if year is None or pl_obs is None or cf_obs is None:
        return ValidationResult(
            check_name="profit_consistency",
            passed=False,
            left_side=_side_dict(pl_li, pl_obs) if pl_obs is not None else _missing_side(),
            right_side=_side_dict(cf_li, cf_obs) if cf_obs is not None else _missing_side(),
            difference=None,
            message=FACT_MISSING,
        )

    pl_profit = pl_obs.value
    cf_profit = cf_obs.value
    difference = pl_profit - cf_profit
    passed = difference == 0
    message = (
        "PROFIT_CONSISTENT"
        if passed
        else f"MISMATCH: P&L profit for the year != cash flow profit for the year (difference {difference})"
    )
    return ValidationResult(
        check_name="profit_consistency",
        passed=passed,
        left_side=_side_dict(pl_li, pl_obs),
        right_side=_side_dict(cf_li, cf_obs),
        difference=Decimal(0) if passed else difference,
        message=message,
    )


def validate_statements(pl_panel: Any, bs_panel: Any, cf_panel: Any) -> tuple[ValidationResult, ...]:
    """Run all three validation checks and return deterministic results.

    Results are ordered: balance_sheet, cash_flow, profit_consistency.
    """
    return (
        validate_balance_sheet(bs_panel),
        validate_cash_flow(cf_panel),
        validate_profit_consistency(pl_panel, cf_panel),
    )

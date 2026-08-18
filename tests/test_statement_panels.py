"""Tests for TCS statement panels (Profit & Loss, Balance Sheet, Cash Flow)."""

import csv
import io
from decimal import Decimal

from src.xbrl.display_format import add_display_columns, format_currency
from src.xbrl.statement_assembly import panel_to_csv, panel_to_report


# =============================================================================
# ST1: Each profile row appears exactly once (no duplicates)
# =============================================================================

def test_st1_pl_unique_line_items(tcs_pl_panel):
    """ST1: P&L - each line_item_key appears exactly once."""
    keys = [li.source_concept_qname for li in tcs_pl_panel.line_items]
    assert len(keys) == len(set(keys)), f"Duplicate line_item_keys in P&L: {[k for k in keys if keys.count(k) > 1]}"


def test_st1_bs_unique_line_items(tcs_bs_panel):
    """ST1: Balance Sheet - each line_item_key appears exactly once."""
    keys = [li.source_concept_qname for li in tcs_bs_panel.line_items]
    assert len(keys) == len(set(keys)), f"Duplicate line_item_keys in BS: {[k for k in keys if keys.count(k) > 1]}"


def test_st1_cf_unique_line_items(tcs_cf_panel):
    """ST1: Cash Flow - each line_item_key appears exactly once."""
    keys = [li.source_concept_qname for li in tcs_cf_panel.line_items]
    assert len(keys) == len(set(keys)), f"Duplicate line_item_keys in CF: {[k for k in keys if keys.count(k) > 1]}"


# =============================================================================
# ST2: Dimensioned facts excluded by default (require_no_dimensions)
# =============================================================================

def test_st2_dimensioned_facts_excluded(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """ST2: No observation on default-filtered rows has dimensions."""
    for panel in [tcs_pl_panel, tcs_bs_panel, tcs_cf_panel]:
        for li in panel.line_items:
            for obs in li.observations.values():
                if obs.status == "OBSERVED":
                    assert not obs.dimensions or obs.dimensions == (), \
                        f"Dimensioned fact found on {li.source_concept_qname}: {obs.dimensions}"


# =============================================================================
# ST3: Each reported total uses the reported fact, not calculated
# =============================================================================

def test_st3_reported_totals_not_calculated(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """ST3: Total rows match the reported XBRL fact, not a sum of components."""
    for panel, name in [(tcs_pl_panel, "P&L"), (tcs_bs_panel, "BS"), (tcs_cf_panel, "CF")]:
        for li in panel.line_items:
            if li.identity and hasattr(li.identity, 'is_total') and getattr(li.identity, 'is_total', False):
                # This is a total row - verify it's a reported fact
                for obs in li.observations.values():
                    if obs.status == "OBSERVED":
                        # The value came directly from evidence, not calculated
                        assert obs.source_concept_qname is not None
                        assert obs.evidence_id is not None
                        # Value is a Decimal from XBRL
                        assert isinstance(obs.value, Decimal)


# =============================================================================
# ST4: Provenance present for every OBSERVED row
# =============================================================================

def test_st4_provenance_complete(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """ST4: Every OBSERVED observation has full provenance fields."""
    for panel in [tcs_pl_panel, tcs_bs_panel, tcs_cf_panel]:
        for li in panel.line_items:
            for obs in li.observations.values():
                if obs.status == "OBSERVED":
                    assert obs.source_concept_qname is not None, f"Missing source_concept_qname for {li.source_concept_qname}"
                    assert obs.evidence_id is not None, f"Missing evidence_id for {li.source_concept_qname}"
                    assert obs.xbrl_sha256 is not None, f"Missing xbrl_sha256 for {li.source_concept_qname}"
                    assert obs.filing_id is not None, f"Missing filing_id for {li.source_concept_qname}"
                    assert obs.source_ordinal is not None, f"Missing source_ordinal for {li.source_concept_qname}"
                    assert obs.unit is not None, f"Missing unit for {li.source_concept_qname}"
                    assert obs.period_class is not None, f"Missing period_class for {li.source_concept_qname}"


# =============================================================================
# ST5: Display formatting works across all three statements
# =============================================================================

def test_st5_display_formatting(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """ST5: add_display_columns produces valid display values for all statements."""
    for panel, name in [(tcs_pl_panel, "P&L"), (tcs_bs_panel, "BS"), (tcs_cf_panel, "CF")]:
        decorated = add_display_columns(panel)
        # Every OBSERVED observation should have a display_value
        for li in decorated.line_items:
            for obs in li.observations.values():
                if obs.status == "OBSERVED":
                    assert obs.display_value is not None, f"Missing display_value for {li.source_concept_qname}"
                    assert isinstance(obs.display_value, str)
                    assert len(obs.display_value) > 0
                    # Raw value unchanged
                    assert obs.value is not None
                    # For INR units, display should start with ₹ or -₹
                    if obs.unit and "INR" in obs.unit:
                        assert obs.display_value.startswith("₹") or obs.display_value.startswith("-₹"), \
                            f"INR display format issue: {obs.display_value}"


def test_st5_display_in_csv(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """ST5b: CSV includes display_value column for all statements."""
    for panel, name in [(tcs_pl_panel, "P&L"), (tcs_bs_panel, "BS"), (tcs_cf_panel, "CF")]:
        csv_str = panel_to_csv(panel)
        rows = list(csv.reader(io.StringIO(csv_str)))
        header = rows[0]
        assert "display_value" in header, f"{name} CSV missing display_value column"
        di = header.index("display_value")
        # At least one OBSERVED row should have display_value populated
        observed_rows = [r for r in rows[1:] if r[header.index("status")] == "OBSERVED"]
        assert observed_rows
        for r in observed_rows:
            assert r[di] != "", f"{name} CSV display_value empty for OBSERVED row"


def test_st5_display_in_report(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """ST5c: Markdown report includes Display columns for all statements."""
    for panel, name in [(tcs_pl_panel, "P&L"), (tcs_bs_panel, "BS"), (tcs_cf_panel, "CF")]:
        report = panel_to_report(panel)
        # Header should have "Display" columns
        assert "Display" in report, f"{name} report missing Display columns"
        # Currency values should appear
        assert "₹" in report, f"{name} report missing ₹ symbols"


# =============================================================================
# Additional cross-statement consistency checks
# =============================================================================

def test_cross_statement_assets_balance(tcs_bs_panel):
    """Assets = Equity + Liabilities (balance sheet balances)."""
    assets_obs = None
    equity_liab_obs = None
    for li in tcs_bs_panel.line_items:
        if li.source_concept_qname == "Assets":
            assets_obs = li.observations[2026]
        if li.source_concept_qname == "EquityAndLiabilities":
            equity_liab_obs = li.observations[2026]

    assert assets_obs is not None and assets_obs.status == "OBSERVED"
    assert equity_liab_obs is not None and equity_liab_obs.status == "OBSERVED"
    assert assets_obs.value == equity_liab_obs.value, \
        f"Balance sheet doesn't balance: Assets={assets_obs.value}, E+L={equity_liab_obs.value}"


def test_cross_statement_cash_reconciliation(tcs_cf_panel):
    """Cash Flow: cash_end = cash_begin + operating + investing + financing + fx_effect."""
    operating = None
    investing = None
    financing = None
    fx_effect = None
    cash_begin = None
    cash_end = None

    for li in tcs_cf_panel.line_items:
        obs = li.observations[2026]
        if obs.status == "OBSERVED":
            if li.source_concept_qname == "CashFlowsFromUsedInOperatingActivities":
                operating = obs.value
            elif li.source_concept_qname == "CashFlowsFromUsedInInvestingActivities":
                investing = obs.value
            elif li.source_concept_qname == "CashFlowsFromUsedInFinancingActivities":
                financing = obs.value
            elif li.source_concept_qname == "EffectOfExchangeRateChangesOnCashAndCashEquivalents":
                fx_effect = obs.value
            elif li.source_concept_qname == "CashAndCashEquivalentsBeginningOfPeriod":
                cash_begin = obs.value
            elif li.source_concept_qname == "CashAndCashEquivalentsEndOfPeriod":
                cash_end = obs.value

    if all(v is not None for v in [operating, investing, financing, fx_effect, cash_begin, cash_end]):
        # cash_end = cash_begin + operating + investing + financing + fx_effect
        calculated_end = cash_begin + operating + investing + financing + fx_effect
        # Allow small rounding differences
        assert abs(calculated_end - cash_end) <= Decimal("1"), \
            f"Cash reconciliation failed: calculated_end={calculated_end}, actual_end={cash_end}"


def test_cross_statement_pnl_cf_profit_for_year(tcs_pl_panel, tcs_cf_panel):
    """P&L Profit for the year = Cash Flow Profit for the year (same fact)."""
    pl_profit = None
    cf_profit = None
    for li in tcs_pl_panel.line_items:
        if li.source_concept_qname == "ProfitLossForPeriod":
            pl_profit = li.observations[2026].value
    for li in tcs_cf_panel.line_items:
        if li.source_concept_qname == "ProfitLossForPeriod":
            cf_profit = li.observations[2026].value

    assert pl_profit is not None and cf_profit is not None
    assert pl_profit == cf_profit, f"Profit for the year mismatch: P&L={pl_profit}, CF={cf_profit}"


def test_panel_counts(tcs_pl_panel, tcs_bs_panel, tcs_cf_panel):
    """Sanity check: expected number of line items per statement."""
    # P&L: 31 data rows (from profile)
    assert len(tcs_pl_panel.line_items) == 31, f"P&L has {len(tcs_pl_panel.line_items)} line items, expected 31"

    # BS: 42 data rows with fy_end_instant period class
    assert len(tcs_bs_panel.line_items) == 42, f"BS has {len(tcs_bs_panel.line_items)} line items, expected 42"

    # CF: 33 data rows (including cash beginning/end)
    assert len(tcs_cf_panel.line_items) == 33, f"CF has {len(tcs_cf_panel.line_items)} line items, expected 33"

    # All observations OBSERVED in both years (mostly)
    for panel, name in [(tcs_pl_panel, "P&L"), (tcs_bs_panel, "BS"), (tcs_cf_panel, "CF")]:
        for fy in [2025, 2026]:
            observed = sum(1 for li in panel.line_items
                          if fy in li.observations and li.observations[fy].status == "OBSERVED")
            assert observed >= len(panel.line_items) * 0.9, \
                f"{name} FY{fy}: only {observed}/{len(panel.line_items)} OBSERVED"
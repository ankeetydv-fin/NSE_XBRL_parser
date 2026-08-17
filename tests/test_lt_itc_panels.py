"""Automated tests for LT and ITC statement panels (DEBT-001).

Covers:
- LT-01: LT panel files exist for P&L / Balance Sheet / Cash Flow with >0 line items
- LT-02: LT FY2025 rows are present as ABSENT/UNAVAILABLE, never omitted
- LT-03: LT cross-statement reconciliation verified programmatically
- ITC-01: ITC panels have both FY2025 and FY2026 OBSERVED where available
- ITC-02: ITC reconciliation verified
- P-01: deterministic output across runs

Also verifies that every generated LT/ITC output carries the PROVISIONAL
marker and that TCS outputs are not marked.
"""

import csv
import json
from decimal import Decimal
from pathlib import Path
from typing import TYPE_CHECKING

from src.xbrl.historical import (
    HistoricalFilingSnapshot,
    build_year_snapshot,
    fy_period_end,
)
from src.xbrl.presentation_profile import load_profile
from src.xbrl.statement_assembly import (
    assemble_statement_panel,
    panel_to_csv,
    panel_to_json,
)

if TYPE_CHECKING:
    from src.xbrl.statement_assembly import StatementPanel

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
DATA_DIR = ROOT / "data"
FINANCIAL_YEARS = (2025, 2026)

STATEMENTS = ("Profit_and_Loss", "Balance_Sheet", "Cash_Flow_Statement")

_PERIOD_FILTERS = {
    "Profit_and_Loss": "full_financial_year",
    "Balance_Sheet": "fy_end_instant",
    "Cash_Flow_Statement": None,
}

_STATEMENT_SHORT = {
    "Profit_and_Loss": "pl",
    "Balance_Sheet": "bs",
    "Cash_Flow_Statement": "cf",
}

_RECON_KEYS = {
    "CashFlowsFromUsedInOperatingActivities",
    "CashFlowsFromUsedInInvestingActivities",
    "CashFlowsFromUsedInFinancingActivities",
    "EffectOfExchangeRateChangesOnCashAndCashEquivalents",
    "CashAndCashEquivalentsBeginningOfPeriod",
    "CashAndCashEquivalentsEndOfPeriod",
}


def _panel_file(symbol: str, statement: str, ext: str) -> Path:
    return EXAMPLES / f"{symbol}_FY2025_FY2026_{statement}_Panel.{ext}"


def _profile_path(symbol: str, statement: str) -> Path:
    return ROOT / "docs" / f"{symbol.lower()}_consolidated_{_STATEMENT_SHORT[statement]}_profile.json"


def _load_json(symbol: str, statement: str) -> dict:
    return json.loads(_panel_file(symbol, statement, "json").read_text(encoding="utf-8"))


def _read_csv(symbol: str, statement: str) -> list[dict]:
    """Read a generated CSV, skipping the leading '# PROVISIONAL' comment row if present."""
    lines = _panel_file(symbol, statement, "csv").read_text(encoding="utf-8").splitlines()
    if lines and lines[0].startswith("#"):
        lines = lines[1:]
    return list(csv.DictReader(lines))


# =============================================================================
# Snapshot / panel construction (cached; shared across tests)
# =============================================================================

_SNAPSHOT_CACHE: dict[str, tuple[HistoricalFilingSnapshot, ...]] = {}
_PANEL_CACHE: dict[tuple[str, str], "StatementPanel"] = {}


def _get_snapshots(symbol: str) -> tuple[HistoricalFilingSnapshot, ...]:
    """Build FY2025 + FY2026 snapshots once per symbol.

    A year with no discoverable filing yields a synthetic UNAVAILABLE
    snapshot, mirroring examples/generate_all_panels.py.
    """
    if symbol not in _SNAPSHOT_CACHE:
        snapshots = []
        for fy in FINANCIAL_YEARS:
            snapshot, warnings = build_year_snapshot(
                symbol, "consolidated", "audited", fy,
                data_dir=str(DATA_DIR), verify_urls=False,
            )
            if snapshot is None:
                snapshot = HistoricalFilingSnapshot(
                    financial_year=fy,
                    period_end=fy_period_end(fy),
                    filing_id=None,
                    symbol=symbol,
                    company_name=symbol,
                    basis="consolidated",
                    audit_status="audited",
                    submission_type=None,
                    xbrl_url=None,
                    xbrl_sha256=None,
                    evidence=(),
                    presentation=None,
                    presentation_links=(),
                    status="UNAVAILABLE",
                    warnings=tuple(warnings) or (f"FY{fy}: No filing located",),
                )
            snapshots.append(snapshot)
        _SNAPSHOT_CACHE[symbol] = tuple(snapshots)
    return _SNAPSHOT_CACHE[symbol]


def _get_panel(symbol: str, statement: str) -> "StatementPanel":
    """Assemble (and cache) one statement panel for a symbol."""
    key = (symbol, statement)
    if key not in _PANEL_CACHE:
        panel = assemble_statement_panel(
            list(_get_snapshots(symbol)),
            profile=load_profile(_profile_path(symbol, statement)),
            period_class_filter=_PERIOD_FILTERS[statement],
        )
        _PANEL_CACHE[key] = panel
    return _PANEL_CACHE[key]


def _obs(panel: "StatementPanel", concept: str, fy: int):
    """Return the observation for a concept, or None."""
    for li in panel.line_items:
        if li.source_concept_qname == concept:
            return li.observations.get(fy)
    return None


def _assert_cash_reconciliation(panel: "StatementPanel", fy: int) -> None:
    """cash_end = cash_begin + operating + investing + financing + fx_effect."""
    values = {}
    for key in _RECON_KEYS:
        obs = _obs(panel, key, fy)
        assert obs is not None, f"Missing {key} in Cash Flow panel"
        assert obs.status == "OBSERVED", f"{key} FY{fy} is {obs.status}, expected OBSERVED"
        values[key] = obs.value
    computed = (
        values["CashAndCashEquivalentsBeginningOfPeriod"]
        + values["CashFlowsFromUsedInOperatingActivities"]
        + values["CashFlowsFromUsedInInvestingActivities"]
        + values["CashFlowsFromUsedInFinancingActivities"]
        + values["EffectOfExchangeRateChangesOnCashAndCashEquivalents"]
    )
    assert abs(computed - values["CashAndCashEquivalentsEndOfPeriod"]) <= Decimal("1"), (
        f"Cash reconciliation failed FY{fy}: computed_end={computed}, "
        f"actual_end={values['CashAndCashEquivalentsEndOfPeriod']}"
    )


# =============================================================================
# LT-01: panel files exist and have >0 line items
# =============================================================================

def test_lt01_panel_files_exist_with_line_items():
    """LT-01: LT P&L/BS/CF panel files exist (JSON, CSV, Markdown) with >0 line items."""
    for statement in STATEMENTS:
        for ext in ("json", "csv", "md"):
            assert _panel_file("LT", statement, ext).exists(), \
                f"Missing generated file: {_panel_file('LT', statement, ext)}"
        data = _load_json("LT", statement)
        assert len(data["line_items"]) > 0, f"LT {statement} JSON has no line items"


# =============================================================================
# LT-02: LT FY2025 rows are present as ABSENT/UNAVAILABLE, not omitted
# =============================================================================

def test_lt02_fy2025_present_not_omitted():
    """LT-02: Every LT line item carries a FY2025 observation marked ABSENT/UNAVAILABLE."""
    for statement in STATEMENTS:
        data = _load_json("LT", statement)
        assert data["years"] == [2025, 2026], \
            f"LT {statement} must expose both years, got {data['years']}"
        for li in data["line_items"]:
            assert "2025" in li["observations"], \
                f"LT {statement}: FY2025 omitted for {li['source_concept_qname']}"
            obs = li["observations"]["2025"]
            status = obs["status"]
            assert status in ("ABSENT", "UNAVAILABLE"), \
                f"LT {statement}: FY2025 status {status}, expected ABSENT/UNAVAILABLE"
            _assert_no_fabricated_provenance(obs, f"LT {statement} {li['source_concept_qname']} FY2025")
        observed = sum(
            1 for li in data["line_items"]
            if li["observations"]["2026"]["status"] == "OBSERVED"
        )
        assert observed > 0, f"LT {statement}: FY2026 has no OBSERVED rows"


_PROVENANCE_FIELDS = (
    "filing_id",
    "xbrl_sha256",
    "source_concept_qname",
    "evidence_id",
    "raw_value",
    "display_value",
    "value",
    "unit",
    "source_ordinal",
    "period_class",
)


def _assert_no_fabricated_provenance(obs: dict, where: str) -> None:
    """A non-OBSERVED observation must carry no fabricated filing metadata.

    The synthetic UNAVAILABLE snapshot has no filing behind it: every
    provenance / value field must be None (JSON serialization) so no fake
    metadata leaks into generated outputs.
    """
    for field in _PROVENANCE_FIELDS:
        assert obs.get(field) is None, \
            f"{where}: fabricated provenance field {field!r}={obs.get(field)!r}, expected None"


def test_lt02_fy2025_present_in_csv_and_markdown():
    """LT-02b: FY2025 is present (UNAVAILABLE/ABSENT) in the CSV and Markdown too."""
    for statement in STATEMENTS:
        rows = _read_csv("LT", statement)
        fy2025_rows = [r for r in rows if r["financial_year"] == "2025"]
        assert len(fy2025_rows) > 0, f"LT {statement} CSV omits FY2025 rows"
        assert all(r["status"] in ("ABSENT", "UNAVAILABLE") for r in fy2025_rows), \
            f"LT {statement} CSV has FY2025 rows that are not ABSENT/UNAVAILABLE"
        md = _panel_file("LT", statement, "md").read_text(encoding="utf-8")
        assert "FY2025" in md, f"LT {statement} Markdown omits the FY2025 column"


def test_lt02_fy2025_unavailable_on_rebuilt_panels():
    """LT-02c: Rebuilt LT panels (not just files) mark FY2025 UNAVAILABLE.

    The synthetic UNAVAILABLE observation must carry no fabricated
    provenance (filing_id, xbrl_sha256, evidence_id, source_concept_qname,
    raw_value, display_value, value, unit, source_ordinal, period_class all
    None) — the assembly layer must never invent filing metadata.
    """
    for statement in STATEMENTS:
        panel = _get_panel("LT", statement)
        assert panel.years == (2025, 2026)
        for li in panel.line_items:
            obs = li.observations[2025]
            assert obs.status == "UNAVAILABLE", \
                f"LT {statement}: FY2025 {li.source_concept_qname} is {obs.status}"
            assert obs.filing_id is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: filing_id={obs.filing_id!r}"
            assert obs.xbrl_sha256 is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: xbrl_sha256={obs.xbrl_sha256!r}"
            assert obs.source_concept_qname is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: source_concept_qname={obs.source_concept_qname!r}"
            assert obs.evidence_id is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: evidence_id={obs.evidence_id!r}"
            assert obs.raw_value is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: raw_value={obs.raw_value!r}"
            assert obs.display_value is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: display_value={obs.display_value!r}"
            assert obs.value is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: value={obs.value!r}"
            assert obs.unit is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: unit={obs.unit!r}"
            assert obs.source_ordinal is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: source_ordinal={obs.source_ordinal!r}"
            assert obs.period_class is None, \
                f"LT {statement} FY2025 {li.source_concept_qname}: period_class={obs.period_class!r}"


# =============================================================================
# LT-03: LT cross-statement reconciliation verified programmatically
# =============================================================================

def test_lt03_cross_statement_reconciliation():
    """LT-03: BS balances, P&L/CF PBT agree, and the cash identity holds (FY2026)."""
    bs = _get_panel("LT", "Balance_Sheet")
    pl = _get_panel("LT", "Profit_and_Loss")
    cf = _get_panel("LT", "Cash_Flow_Statement")

    fy = 2026
    assets = _obs(bs, "Assets", fy)
    equity_liab = _obs(bs, "EquityAndLiabilities", fy)
    assert assets is not None and assets.status == "OBSERVED"
    assert equity_liab is not None and equity_liab.status == "OBSERVED"
    assert assets.value == equity_liab.value, \
        f"LT Balance Sheet does not balance: Assets={assets.value}, E+L={equity_liab.value}"

    pl_pbt = _obs(pl, "ProfitBeforeTax", fy)
    cf_pbt = _obs(cf, "ProfitBeforeTax", fy)
    assert pl_pbt is not None and pl_pbt.status == "OBSERVED"
    assert cf_pbt is not None and cf_pbt.status == "OBSERVED"
    assert pl_pbt.value == cf_pbt.value, \
        f"LT PBT mismatch: P&L={pl_pbt.value}, CF={cf_pbt.value}"

    _assert_cash_reconciliation(cf, fy)


# =============================================================================
# ITC-01: ITC has both FY2025 and FY2026 OBSERVED where available
# =============================================================================

def test_itc01_both_years_observed():
    """ITC-01: Every ITC line item has FY2025 and FY2026 observations; both years mostly OBSERVED."""
    for statement in STATEMENTS:
        data = _load_json("ITC", statement)
        assert data["years"] == [2025, 2026]
        items = data["line_items"]
        assert len(items) > 0, f"ITC {statement} JSON has no line items"
        for li in items:
            for fy in ("2025", "2026"):
                assert fy in li["observations"], \
                    f"ITC {statement}: {li['source_concept_qname']} omits FY{fy}"
        for fy in ("2025", "2026"):
            observed = sum(1 for li in items if li["observations"][fy]["status"] == "OBSERVED")
            assert observed >= len(items) * 0.9, \
                f"ITC {statement} FY{fy}: only {observed}/{len(items)} OBSERVED"


# =============================================================================
# ITC-02: ITC reconciliation verified
# =============================================================================

def test_itc02_cross_statement_reconciliation():
    """ITC-02: BS balances, P&L/CF PBT agree, cash identity holds for FY2025 and FY2026."""
    bs = _get_panel("ITC", "Balance_Sheet")
    pl = _get_panel("ITC", "Profit_and_Loss")
    cf = _get_panel("ITC", "Cash_Flow_Statement")

    for fy in FINANCIAL_YEARS:
        assets = _obs(bs, "Assets", fy)
        equity_liab = _obs(bs, "EquityAndLiabilities", fy)
        assert assets is not None and assets.status == "OBSERVED"
        assert equity_liab is not None and equity_liab.status == "OBSERVED"
        assert assets.value == equity_liab.value, \
            f"ITC FY{fy} Balance Sheet does not balance: Assets={assets.value}, E+L={equity_liab.value}"

        pl_pbt = _obs(pl, "ProfitBeforeTax", fy)
        cf_pbt = _obs(cf, "ProfitBeforeTax", fy)
        assert pl_pbt is not None and pl_pbt.status == "OBSERVED"
        assert cf_pbt is not None and cf_pbt.status == "OBSERVED"
        assert pl_pbt.value == cf_pbt.value, \
            f"ITC FY{fy} PBT mismatch: P&L={pl_pbt.value}, CF={cf_pbt.value}"

        _assert_cash_reconciliation(cf, fy)


# =============================================================================
# Provisional marking in all generated outputs
# =============================================================================

def test_provisional_marking_lt_itc_outputs():
    """LT and ITC JSON/CSV/Markdown outputs are marked PROVISIONAL; TCS is not."""
    for symbol in ("LT", "ITC"):
        for statement in STATEMENTS:
            data = _load_json(symbol, statement)
            assert data.get("panel_status") == "PROVISIONAL", \
                f"{symbol} {statement} JSON missing panel_status=PROVISIONAL"
            assert "DEBT-001" in data.get("panel_status_reason", ""), \
                f"{symbol} {statement} JSON panel_status_reason must reference DEBT-001"
            md = _panel_file(symbol, statement, "md").read_text(encoding="utf-8")
            assert "PROVISIONAL" in md, f"{symbol} {statement} Markdown missing PROVISIONAL banner"
            csv_text = _panel_file(symbol, statement, "csv").read_text(encoding="utf-8")
            assert csv_text.splitlines()[0].startswith("# PROVISIONAL"), \
                f"{symbol} {statement} CSV missing PROVISIONAL comment row"

    tcs = _load_json("TCS", "Profit_and_Loss")
    assert "panel_status" not in tcs, "TCS output must not be marked PROVISIONAL"


# =============================================================================
# P-01: deterministic output across runs
# =============================================================================

def test_p01_deterministic_output_across_runs():
    """P-01: Reassembling a panel twice yields byte-identical JSON and CSV."""
    for symbol in ("LT", "ITC"):
        for statement in STATEMENTS:
            panel_a = _get_panel(symbol, statement)
            panel_b = assemble_statement_panel(
                list(_get_snapshots(symbol)),
                profile=load_profile(_profile_path(symbol, statement)),
                period_class_filter=_PERIOD_FILTERS[statement],
            )
            json_a = panel_to_json(panel_a)
            json_b = panel_to_json(panel_b)
            assert json_a == json_b, f"{symbol} {statement}: JSON output not deterministic"
            csv_a = panel_to_csv(panel_a)
            csv_b = panel_to_csv(panel_b)
            assert csv_a == csv_b, f"{symbol} {statement}: CSV output not deterministic"

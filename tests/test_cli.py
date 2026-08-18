"""CLI tests for nse-xbrl (discover, download, assemble, validate).

All tests are offline: network-bound handlers are mocked, and assemble /
validate use synthetic in-memory panels.
"""

import json
from datetime import date
from decimal import Decimal
from pathlib import Path
from types import SimpleNamespace

import pytest

from src.xbrl import cli
from src.xbrl.statement_assembly import Observation, StatementLineItem, StatementPanel
from src.xbrl.validation import ValidationResult


# =============================================================================
# Synthetic panels
# =============================================================================

def _obs(value: str, qname: str):
    return Observation(
        identity_id="iid",
        financial_year=2026,
        filing_id="filing",
        value=Decimal(value),
        raw_value=value,
        status="OBSERVED",
        unit="{http://www.xbrl.org/2003/iso4217}INR",
        source_ordinal=1,
        evidence_id="evidence",
        xbrl_sha256="sha256",
        period_class="fy_end_instant",
        dimensions=None,
        source_concept_qname=qname,
    )


def _line_item(key: str, label: str, value: str):
    return StatementLineItem(
        statement_section="Balance Sheet",
        label=label,
        source_concept_qname=key,
        identity_id="iid",
        identity=SimpleNamespace(identity_id="iid"),
        observations={2026: _obs(value, "{...}" + key)},
    )


def _panel():
    return StatementPanel(
        symbol="TCS",
        basis="consolidated",
        audit_status="audited",
        years=(2026,),
        sections=("Balance Sheet",),
        line_items=[
            _line_item("Assets", "TOTAL ASSETS", "100"),
            _line_item("EquityAndLiabilities", "TOTAL EQUITY AND LIABILITIES", "100"),
        ],
        snapshot_metadata=({"financial_year": 2026, "status": "OBSERVED"},),
    )


def _results():
    return (
        ValidationResult(
            check_name="balance_sheet",
            passed=True,
            left_side={"qname": "{...}Assets", "label": "TOTAL ASSETS", "raw_value": "100", "display_value": "100"},
            right_side={"qname": "{...}EquityAndLiabilities", "label": "TOTAL EQUITY AND LIABILITIES", "raw_value": "100", "display_value": "100"},
            difference=Decimal(0),
            message="BALANCE_SHEET_BALANCED",
        ),
        ValidationResult(
            check_name="cash_flow",
            passed=True,
            left_side={"qname": None, "label": None, "raw_value": None, "display_value": None},
            right_side={"qname": None, "label": None, "raw_value": None, "display_value": None},
            difference=None,
            message="FACT_MISSING",
        ),
        ValidationResult(
            check_name="profit_consistency",
            passed=True,
            left_side={"qname": "{...}ProfitLossForPeriod", "label": "Total profit (loss) for period", "raw_value": "100", "display_value": "100"},
            right_side={"qname": "{...}ProfitLossForPeriod", "label": "Total profit (loss) for period", "raw_value": "100", "display_value": "100"},
            difference=Decimal(0),
            message="PROFIT_CONSISTENT",
        ),
    )


# =============================================================================
# Help and parsing
# =============================================================================

@pytest.mark.parametrize("command", ["discover", "download", "assemble", "validate"])
def test_cli_help_each_command(command, capsys):
    with pytest.raises(SystemExit) as excinfo:
        cli.main([command, "--help"])
    assert excinfo.value.code == 0
    out = capsys.readouterr().out
    assert f"--symbol" in out
    assert f"--period-end" in out
    assert "--basis" in out
    assert "--audit" in out
    if command == "assemble":
        assert "--years" in out
    if command == "validate":
        assert "--years" in out


def test_cli_requires_command():
    with pytest.raises(SystemExit) as excinfo:
        cli.main([])
    assert excinfo.value.code == 2


def test_cli_invalid_basis():
    with pytest.raises(SystemExit) as excinfo:
        cli.main(["discover", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "combined", "--audit", "audited"])
    assert excinfo.value.code == 2


# =============================================================================
# discover
# =============================================================================

def test_cli_discover_ok(monkeypatch, capsys):
    def fake_find_filing(**kwargs):
        return SimpleNamespace(
            as_dict=lambda: {
                "symbol": "TCS",
                "company_name": "Tata Consultancy Services",
                "period_end": "2026-03-31",
                "basis": "consolidated",
                "audit_status": "audited",
                "submission_type": "Original",
                "seq_id": "123",
                "xbrl_url": "https://nsearchives.nseindia.com/xbrl/123.xml",
                "xbrl_reference_present": True,
                "xbrl_url_valid": True,
            }
        )

    monkeypatch.setattr("src.nse.discovery.find_filing", fake_find_filing)
    code = cli.main(["discover", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "TCS"
    assert payload["basis"] == "consolidated"


def test_cli_discover_error(monkeypatch, capsys):
    def boom(**kwargs):
        raise RuntimeError("NSE API unavailable")

    monkeypatch.setattr("src.nse.discovery.find_filing", boom)
    code = cli.main(["discover", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    assert code == 1
    err = capsys.readouterr().err
    assert "ERROR:" in err
    assert "NSE API unavailable" in err


# =============================================================================
# download
# =============================================================================

def test_cli_download_ok(monkeypatch, capsys):
    def fake_find_filing(**kwargs):
        return SimpleNamespace()

    def fake_download_xbrl(filing, data_dir, client=None):
        return SimpleNamespace(
            as_dict=lambda: {
                "symbol": "TCS",
                "period_end": "2026-03-31",
                "basis": "consolidated",
                "audit_status": "audited",
                "sha256": "abc123",
                "file_path": "data/raw/nse/xbrl/TCS/2026-03-31/consolidated/audited/Original/filing.xml",
                "http_status": 200,
            }
        )

    monkeypatch.setattr("src.nse.discovery.find_filing", fake_find_filing)
    monkeypatch.setattr("src.nse.downloader.download_xbrl", fake_download_xbrl)
    code = cli.main(["download", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["sha256"] == "abc123"
    assert payload["http_status"] == 200


# =============================================================================
# assemble
# =============================================================================

def test_cli_assemble_ok(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_build_panels", lambda *a, **k: (_panel(), _panel(), _panel()))
    code = cli.main(["assemble", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited", "--years", "2025,2026"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "TCS"
    assert payload["years"] == [2026]
    assert payload["balance_sheet"]["line_items"][0]["source_concept_qname"] == "Assets"


def test_cli_assemble_invalid_years():
    code = cli.main(["assemble", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited", "--years", "abc"])
    assert code == 1


def test_cli_assemble_no_panels(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_build_panels", lambda *a, **k: (_ for _ in ()).throw(ValueError("No usable XBRL data found")))
    code = cli.main(["assemble", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    assert code == 1
    assert "No usable XBRL data" in capsys.readouterr().err


# =============================================================================
# assemble: merged profile logic for TCS / LT / ITC
# =============================================================================

def _synthetic_snapshot(symbol: str):
    """Offline snapshot with no evidence; panels assemble with zero line items."""
    from src.xbrl.historical import HistoricalFilingSnapshot

    return HistoricalFilingSnapshot(
        financial_year=2026,
        period_end=date(2026, 3, 31),
        filing_id="filing",
        symbol=symbol,
        company_name=symbol,
        basis="consolidated",
        audit_status="audited",
        submission_type="Original",
        xbrl_url=None,
        xbrl_sha256=None,
        evidence=(),
        presentation=None,
        presentation_links=(),
        status="OBSERVED",
        warnings=(),
    )


def _patch_snapshots(monkeypatch):
    def fake_build_year_snapshot(symbol, basis, audit_status, financial_year, data_dir, verify_urls):
        return _synthetic_snapshot(symbol), []

    monkeypatch.setattr("src.xbrl.historical.build_year_snapshot", fake_build_year_snapshot)


@pytest.mark.parametrize("symbol", ["TCS", "LT", "ITC"])
def test_cli_assemble_works_for_all_companies(monkeypatch, capsys, symbol):
    """assemble resolves the merged base+override profile for each company."""
    _patch_snapshots(monkeypatch)
    code = cli.main([
        "assemble", "--symbol", symbol, "--period-end", "2026-03-31",
        "--basis", "consolidated", "--audit", "audited", "--years", "2026",
    ])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == symbol
    assert payload["years"] == [2026]
    assert {"profit_and_loss", "balance_sheet", "cash_flow"} <= set(payload)


def test_cli_assemble_unsupported_symbol(monkeypatch, capsys):
    """Unknown symbols get a clear error listing supported companies."""
    _patch_snapshots(monkeypatch)
    code = cli.main([
        "assemble", "--symbol", "XYZ", "--period-end", "2026-03-31",
        "--basis", "consolidated", "--audit", "audited", "--years", "2026",
    ])
    assert code == 1
    err = capsys.readouterr().err
    assert "No presentation profiles configured for symbol 'XYZ'" in err
    assert "available: ITC, LT, TCS" in err


def test_cli_and_assembly_no_hardcoded_company_profile_paths():
    """cli.py and statement_assembly.py must not hardcode company profile paths."""
    root = Path(__file__).parent.parent
    for rel in ("src/xbrl/cli.py", "src/xbrl/statement_assembly.py"):
        text = (root / rel).read_text(encoding="utf-8")
        for marker in ("tcs_consolidated", "lt_consolidated", "itc_consolidated", "PROFILE_FILES"):
            assert marker not in text, f"{rel} still contains {marker!r}"


# =============================================================================
# validate
# =============================================================================

def test_cli_validate_ok(monkeypatch, capsys):
    monkeypatch.setattr(cli, "_build_panels", lambda *a, **k: (_panel(), _panel(), _panel()))
    code = cli.main(["validate", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert payload["symbol"] == "TCS"
    assert [r["check_name"] for r in payload["results"]] == ["balance_sheet", "cash_flow", "profit_consistency"]
    assert payload["results"][0]["passed"] is True
    assert payload["results"][0]["message"] == "BALANCE_SHEET_BALANCED"


def test_cli_validate_deterministic_output(monkeypatch, capsys):
    import src.xbrl.validation as validation_mod

    def fake_validate(*args):
        return _results()

    monkeypatch.setattr(cli, "_build_panels", lambda *a, **k: (_panel(), _panel(), _panel()))
    monkeypatch.setattr(validation_mod, "validate_statements", fake_validate)
    cli.main(["validate", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    first = capsys.readouterr().out
    cli.main(["validate", "--symbol", "TCS", "--period-end", "2026-03-31", "--basis", "consolidated", "--audit", "audited"])
    second = capsys.readouterr().out
    assert first == second
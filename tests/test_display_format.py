import ast
import csv
import io
from decimal import Decimal
from pathlib import Path

from src.xbrl.display_format import (
    add_display_columns,
    format_currency,
    format_indian_number,
    to_crores,
    to_lakhs,
)
from src.xbrl.historical import build_year_snapshot
from src.xbrl.statement_assembly import (
    assemble_statement_panel,
    panel_to_csv,
    panel_to_report,
)

PROJECT_ROOT = Path(__file__).parent.parent
FIXTURE_DIR = Path(__file__).parent / "fixtures"

_INR_UNIT = "{http://www.xbrl.org/2003/iso4217}INR"
_PER_SHARE_UNIT = "DIVIDE:{http://www.xbrl.org/2003/iso4217}INR/{http://www.xbrl.org/2003/instance}shares"


def _snapshot_2026():
    snapshot, _ = build_year_snapshot(
        "TCS", "consolidated", "audited", 2026, data_dir=FIXTURE_DIR, verify_urls=False
    )
    assert snapshot is not None
    return snapshot


def test_F01_decimal_precision_preserved():
    """F01: Decimal precision preserved after conversion."""
    assert isinstance(to_crores(Decimal("39620000000")), Decimal)
    assert to_crores(Decimal("39620000000")) == Decimal("3962")
    assert to_lakhs(Decimal("39620000000")) == Decimal("396200")
    assert to_crores(Decimal("796000000")) == Decimal("79.6")
    assert to_crores(Decimal("1")) == Decimal("0.0000001")
    assert to_lakhs(Decimal("12345.678")) == Decimal("0.12345678")
    assert to_lakhs(Decimal("12345678901234567890")) == Decimal("123456789012345.67890")


def test_F02_no_float():
    """F02: no float() calls or float literals in display code."""
    issues = []
    for rel in ("src/xbrl/display_format.py", "src/xbrl/statement_assembly.py"):
        source = (PROJECT_ROOT / rel).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
                if node.func.id == "float":
                    issues.append(f"{rel}:{node.lineno}: float() call")
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                issues.append(f"{rel}:{node.lineno}: float literal")
    assert issues == []


def test_F03_format_indian_number():
    """F03: format_indian_number handles 0, negative, large, decimal."""
    assert format_indian_number(Decimal("0")) == "0"
    assert format_indian_number(Decimal("-0")) == "0"
    assert format_indian_number(Decimal("-45260000000")) == "-45,26,00,00,000"
    assert format_indian_number(Decimal("2670210000000")) == "26,70,21,00,00,000"
    assert format_indian_number(Decimal("3962")) == "3,962"
    assert format_indian_number(Decimal("134.19")) == "134.19"
    assert format_indian_number(Decimal("79.60")) == "79.6"
    assert format_indian_number(Decimal("79.6045")) == "79.6045"


def test_F04_raw_value_unchanged():
    """F04: raw value remains unchanged after adding display columns."""
    panel = assemble_statement_panel([_snapshot_2026()])
    before = [
        (li.source_concept_qname, li.observations[2026].raw_value, li.observations[2026].value)
        for li in panel.line_items
    ]
    assert all(li.observations[2026].display_value is None for li in panel.line_items)

    decorated = add_display_columns(panel)
    assert decorated is not panel
    for li, (key, raw, val) in zip(decorated.line_items, before):
        obs = li.observations[2026]
        assert obs.raw_value == raw, f"raw_value changed for {key}"
        assert obs.value == val, f"value changed for {key}"
        if obs.status == "OBSERVED":
            assert obs.display_value is not None
        else:
            assert obs.display_value is None


def test_F05_inr_per_share_not_converted():
    """F05: INRPerShare values are not converted to lakh/crore."""
    assert format_currency(Decimal("134.19"), _PER_SHARE_UNIT) == "\u20b9134.19"
    assert format_currency(Decimal("12.50"), _PER_SHARE_UNIT) == "\u20b912.5"
    assert format_currency(Decimal("-1.75"), _PER_SHARE_UNIT) == "-\u20b91.75"


def test_F06_csv_has_raw_and_display():
    """F06: CSV includes both raw_value and display_value columns."""
    panel = assemble_statement_panel([_snapshot_2026()])
    csv_str = panel_to_csv(panel)
    rows = list(csv.reader(io.StringIO(csv_str)))
    header = rows[0]
    assert "raw_value" in header
    assert "display_value" in header

    ri = header.index("raw_value")
    di = header.index("display_value")
    observed_rows = [r for r in rows[1:] if r[header.index("status")] == "OBSERVED"]
    assert observed_rows, "expected at least one OBSERVED row"
    for r in observed_rows:
        assert r[ri] != "", "raw_value must be populated"
        assert r[di] != "", "display_value must be populated alongside raw_value"
        assert r[di].startswith("\u20b9") or r[di].startswith("-\u20b9")


def test_F07_deterministic_output():
    """F07: deterministic output after adding display column."""
    p1 = assemble_statement_panel([_snapshot_2026()])
    p2 = assemble_statement_panel([_snapshot_2026()])

    d1 = add_display_columns(p1)
    d2 = add_display_columns(p2)
    assert panel_to_csv(d1) == panel_to_csv(d2)
    assert panel_to_report(d1) == panel_to_report(d2)

    assert panel_to_csv(add_display_columns(d1)) == panel_to_csv(d1)
    assert panel_to_report(add_display_columns(d1)) == panel_to_report(d1)
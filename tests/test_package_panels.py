"""Tests for TCS Panel Packaging — analyst-friendly workbook (PKG-05..PKG-10)."""

import csv
from decimal import Decimal
from pathlib import Path

import pytest

from src.xbrl.package_panels import generate_tcs_workbook

REQUIRED_EVIDENCE_COLUMNS = [
    "label",
    "source_concept_qname",
    "raw_value",
    "display_value",
    "unit",
    "financial_year",
    "evidence_id",
    "xbrl_sha256",
    "filing_id",
    "source_ordinal",
    "period_class",
    "dimensions",
]

FORBIDDEN_WORKBOOK_COLUMNS = {
    "raw_value",
    "source_concept_qname",
    "evidence_id",
    "xbrl_sha256",
    "filing_id",
    "source_ordinal",
    "period_class",
    "unit",
    "dimensions",
}


def _parse_grouped_decimal(text: str) -> Decimal:
    """Parse an Indian-grouped number string to Decimal (commas removed)."""
    return Decimal(text.replace(",", ""))


@pytest.fixture(scope="module")
def pkg_output(tcs_build_cache, tmp_path_factory):
    """Generate the workbook + evidence CSV once per module."""
    output_dir = tmp_path_factory.mktemp("pkg_output")
    workbook = generate_tcs_workbook(output_dir)
    evidence = output_dir / "TCS_FY2025_FY2026_Evidence.csv"
    return output_dir, workbook, evidence


def _load_sheets(workbook_path):
    """Return {sheet_name: [[cell, ...], ...]} for the workbook."""
    from openpyxl import load_workbook

    wb = load_workbook(workbook_path)
    return {
        ws.title: [
            [ws.cell(row=r, column=c).value for c in range(1, ws.max_column + 1)]
            for r in range(1, ws.max_row + 1)
        ]
        for ws in wb.worksheets
    }


# =============================================================================
# PKG-05: horizontal layout (one row per line item, years as columns)
# =============================================================================

def test_pkg05_horizontal_layout(pkg_output):
    """PKG-05: Each line item is one row; FY2025/FY2026 are columns."""
    _, workbook, _ = pkg_output
    sheets = _load_sheets(workbook)

    assert set(sheets) == {"P&L", "Balance_Sheet", "Cash_Flow"}

    for name, grid in sheets.items():
        # Column header row (row index 3): Label + per-year columns
        header_row = grid[3]
        assert header_row[:3] == ["Label", "FY2025", "FY2026"], \
            f"{name}: unexpected column header {header_row}"
        # No extra columns
        assert all(v is None for v in header_row[3:]), \
            f"{name}: unexpected extra header columns {header_row[3:]}"

        # Every data row is one line item with exactly 3 cells
        labels = []
        for row in grid[4:]:
            if row[0] is None:
                continue
            if isinstance(row[0], str) and row[0].startswith("Earnings per share"):
                # EPS section header row — note only, not a line item
                continue
            assert row[1] is not None and row[2] is not None, \
                f"{name}: row {row[0]!r} missing per-year values {row}"
            assert row[3:] == [None] * (len(row) - 3) or len(row) == 3, \
                f"{name}: row {row[0]!r} has unexpected cells {row}"
            labels.append(row[0])

        # One row per line item: no duplicates, and a healthy row count
        assert len(labels) == len(set(labels)), \
            f"{name}: duplicate line items {[l for l in labels if labels.count(l) > 1]}"
        assert len(labels) >= 10, f"{name}: too few line items ({len(labels)})"


def test_pkg05_eps_separated(pkg_output):
    """PKG-05: EPS line items are separated with a ₹ per share section note."""
    _, workbook, _ = pkg_output
    sheets = _load_sheets(workbook)
    pl = sheets["P&L"]

    eps_section_idx = None
    for i, row in enumerate(pl):
        if isinstance(row[0], str) and row[0].startswith("Earnings per share"):
            eps_section_idx = i
            break
    assert eps_section_idx is not None, "P&L sheet missing EPS section header"
    eps_header = pl[eps_section_idx][0]
    assert isinstance(eps_header, str) and "per share" in eps_header

    # EPS values have exactly 2 decimal places
    for row in pl[eps_section_idx + 1:]:
        if row[0] is None:
            continue
        if isinstance(row[0], str) and row[0].startswith("Earnings per share"):
            break
        for v in row[1:3]:
            assert isinstance(v, str), f"EPS value not a string: {v!r} for {row[0]}"
            assert v.count(".") == 1 and len(v.split(".")[1]) == 2, \
                f"EPS value not 2-decimal: {v!r} for {row[0]}"


# =============================================================================
# PKG-06: visible sheets do NOT contain raw_value or provenance columns
# =============================================================================

def test_pkg06_no_raw_or_provenance_columns(pkg_output):
    """PKG-06: Visible sheets contain only Label + FY columns."""
    _, workbook, _ = pkg_output
    sheets = _load_sheets(workbook)

    for name, grid in sheets.items():
        # Only 3 columns used anywhere in the sheet
        assert all(len([v for v in row if v is not None]) <= 3 for row in grid), \
            f"{name}: more than 3 populated cells in a row"

        # No forbidden column names / raw provenance tokens in any cell
        for r, row in enumerate(grid, start=1):
            for c, v in enumerate(row, start=1):
                if isinstance(v, str) and v in FORBIDDEN_WORKBOOK_COLUMNS:
                    pytest.fail(
                        f"{name}: provenance column header {v!r} at row {r} col {c}"
                    )

        # Header block rows carry only the title/unit lines
        assert grid[0][0] is not None and grid[1][0] is not None and grid[2][0] is not None


# =============================================================================
# PKG-07: header contains ₹ in crore
# =============================================================================

def test_pkg07_header_unit_and_scale(pkg_output):
    """PKG-07: Header block states the entity, years, and '₹ in crore'."""
    _, workbook, _ = pkg_output
    sheets = _load_sheets(workbook)

    for name, grid in sheets.items():
        title = grid[0][0]
        years_line = grid[1][0]
        unit_line = grid[2][0]

        assert isinstance(title, str) and "TCS" in title, f"{name}: title missing TCS: {title!r}"
        assert isinstance(title, str) and "Consolidated" in title, f"{name}: title missing Consolidated: {title!r}"
        assert isinstance(title, str) and "Audited" in title, f"{name}: title missing Audited: {title!r}"
        assert years_line == "FY2025-FY2026", f"{name}: unexpected years line {years_line!r}"
        assert isinstance(unit_line, str) and "in crore" in unit_line, f"{name}: unit line missing crore: {unit_line!r}"
        assert isinstance(unit_line, str) and "\u20b9" in unit_line, f"{name}: unit line missing ₹: {unit_line!r}"


def test_pkg07_no_symbol_in_value_cells(pkg_output):
    """PKG-07: ₹ appears only in the header/section-note rows, never in values."""
    _, workbook, _ = pkg_output
    sheets = _load_sheets(workbook)

    for name, grid in sheets.items():
        for r, row in enumerate(grid, start=1):
            for c, v in enumerate(row, start=1):
                if not isinstance(v, str) or "\u20b9" not in v:
                    continue
                # Allowed: header block (rows 1-3) and EPS section note
                assert r <= 3 or v.startswith("Earnings per share"), \
                    f"{name}: ₹ symbol in value cell at row {r} col {c}: {v!r}"


# =============================================================================
# PKG-08: evidence CSV contains raw_value and provenance columns
# =============================================================================

def test_pkg08_evidence_csv_columns(pkg_output):
    """PKG-08: Evidence CSV exists with the full audit-trail columns."""
    _, workbook, evidence = pkg_output
    assert evidence.exists(), f"Evidence CSV not found: {evidence}"
    assert evidence.stat().st_size > 0, "Evidence CSV is empty"

    with open(evidence, encoding="utf-8") as f:
        reader = csv.reader(f)
        header = next(reader)
        rows = list(reader)

    assert header == REQUIRED_EVIDENCE_COLUMNS, \
        f"Evidence header mismatch:\n  got:      {header}\n  expected: {REQUIRED_EVIDENCE_COLUMNS}"
    assert len(rows) >= 30, f"Evidence CSV has too few rows: {len(rows)}"


def test_pkg08_evidence_provenance_populated(pkg_output):
    """PKG-08: Every evidence row has full provenance + raw value."""
    _, workbook, evidence = pkg_output
    with open(evidence, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        rows = list(reader)

    assert rows, "Evidence CSV has no data rows"
    for row in rows:
        for col in ("evidence_id", "xbrl_sha256", "filing_id", "source_concept_qname"):
            assert row[col], f"Empty {col} in evidence row: {row}"
        assert row["raw_value"], f"Empty raw_value in evidence row: {row}"
        assert row["financial_year"] in ("2025", "2026")
        assert row["unit"], f"Empty unit in evidence row: {row}"
        assert row["display_value"], f"Empty display_value in evidence row: {row}"


# =============================================================================
# PKG-09: no float in generated workbook or CSV values
# =============================================================================

def test_pkg09_no_float_in_source():
    """PKG-09: No float() calls in package_panels.py source code."""
    source = Path("src/xbrl/package_panels.py").read_text(encoding="utf-8")
    for i, line in enumerate(source.split("\n"), 1):
        stripped = line.strip()
        if stripped.startswith("#"):
            continue
        code_part = line.split("#")[0]
        if "float(" in code_part:
            pytest.fail(f"float() call in package_panels.py line {i}: {line.strip()}")


def test_pkg09_workbook_values_decimal_strings(pkg_output):
    """PKG-09: All workbook value cells are string-encoded Decimals."""
    _, workbook, _ = pkg_output
    sheets = _load_sheets(workbook)

    for name, grid in sheets.items():
        for r, row in enumerate(grid, start=1):
            for c, v in enumerate(row, start=1):
                if not isinstance(v, str):
                    continue
                if r <= 4:  # header block + column header row
                    continue
                if v.startswith("Earnings per share"):
                    continue
                if c == 1:
                    continue  # label column
                if v == "-":
                    continue  # missing value marker
                assert isinstance(v, str), f"{name}: non-string value {v!r} at {r},{c}"
                try:
                    _parse_grouped_decimal(v)
                except Exception:
                    pytest.fail(f"{name}: not a Decimal string: {v!r} at row {r} col {c}")
                assert "e" not in v.lower(), f"{name}: float notation {v!r} at {r},{c}"


def test_pkg09_evidence_values_decimal_strings(pkg_output):
    """PKG-09: Evidence CSV raw/display values are string-encoded Decimals."""
    _, workbook, evidence = pkg_output
    with open(evidence, encoding="utf-8") as f:
        reader = csv.DictReader(f)
        for row in reader:
            raw = row["raw_value"]
            if raw:
                assert isinstance(raw, str)
                _parse_grouped_decimal(raw)  # must not raise
                assert "e" not in raw.lower(), f"float notation in raw_value: {raw}"
            if row["source_ordinal"]:
                assert row["source_ordinal"].isdigit()


# =============================================================================
# PKG-10: deterministic output (same input -> same contents)
# =============================================================================

def _evidence_bytes(evidence_path: Path) -> bytes:
    return evidence_path.read_bytes()


def test_pkg10_deterministic_workbook(tcs_build_cache, tmp_path_factory):
    """PKG-10: Two generations produce identical workbook contents + evidence bytes."""
    d1 = tmp_path_factory.mktemp("det_a")
    d2 = tmp_path_factory.mktemp("det_b")

    wb1 = generate_tcs_workbook(d1)
    wb2 = generate_tcs_workbook(d2)

    grid1 = _load_sheets(wb1)
    grid2 = _load_sheets(wb2)
    assert grid1.keys() == grid2.keys()
    for name in grid1:
        assert grid1[name] == grid2[name], f"Sheet {name} differs between runs"

    ev1 = d1 / "TCS_FY2025_FY2026_Evidence.csv"
    ev2 = d2 / "TCS_FY2025_FY2026_Evidence.csv"
    assert _evidence_bytes(ev1) == _evidence_bytes(ev2), "Evidence CSV differs between runs"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
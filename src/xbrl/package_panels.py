"""TCS Panel Packaging Module.

TCS-SPECIFIC: this module packages TCS statement panels only and is not
used for LT/ITC (LT/ITC panels are emitted by examples/generate_all_panels.py
with explicit PROVISIONAL markers). Do not extend this module to other
companies without a documented decision.

Generates an analyst-friendly workbook from the existing assembled
StatementPanel objects:

- Horizontal pivot: one line item per row, one column per financial year.
- Visible sheets contain ONLY ``Label`` + per-year values; raw values, units,
  and provenance columns are NOT shown.
- Monetary values are converted to crore with Decimal division by
  10,000,000 and Indian digit grouping (e.g. ``2,55,324``); no ``₹`` symbol
  inside cells.
- Per-share (EPS) line items are separated into their own section with a
  ``₹ per share`` note; values are numeric with 2 decimals.
- The unit/scale (``₹ in crore``) appears only in the header block.
- A separate evidence CSV preserves the full audit trail (raw values and
  provenance).

Decimal only; no float anywhere.
"""

from __future__ import annotations

import csv
import io
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path
from typing import Literal

from .display_format import (
    _group_integer_digits,
    _is_inr_per_share,
    add_display_columns,
    format_indian_number,
)
from .historical import build_year_snapshot
from .presentation_profile import load_profile
from .statement_assembly import StatementPanel, assemble_statement_panel

# Fixed timestamp so workbook metadata (docProps/core.xml) is deterministic.
_FIXED_STAMP = datetime(2026, 1, 1, tzinfo=timezone.utc)

_EPS_QUANT = Decimal("0.01")
_CRORE = Decimal("10000000")
_EM_DASH = "\u2014"
_RUPEES = "\u20b9"
_MISSING = "-"

Kind = Literal["monetary", "eps"]


@dataclass(frozen=True, slots=True)
class PivotRow:
    """One horizontally pivoted row: label + one formatted value per year."""

    label: str
    kind: Kind
    values: tuple[str, ...]


def _format_crore(value: Decimal) -> str:
    """Exact Decimal-to-crore conversion with Indian grouping; no symbol."""
    return format_indian_number(value / _CRORE)


def _format_eps(value: Decimal) -> str:
    """Per-share value as a number with exactly 2 decimals; no symbol."""
    quantized = value.quantize(_EPS_QUANT, rounding=ROUND_HALF_UP)
    sign = "-" if quantized < 0 else ""
    fixed = format(abs(quantized), "f")
    int_part, dot, frac_part = fixed.partition(".")
    if not dot:
        frac_part = "00"
    frac_part = (frac_part + "00")[:2]
    return f"{sign}{_group_integer_digits(int_part)}.{frac_part}"


def _line_item_kind(panel: StatementPanel, li) -> Kind:
    """Classify a line item as per-share (EPS) or monetary."""
    for obs in li.observations.values():
        if obs.status == "OBSERVED" and _is_inr_per_share(obs.unit or ""):
            return "eps"
    return "monetary"


def _build_pivot(panel: StatementPanel) -> list[PivotRow]:
    """Pivot a panel: one row per line item, one value per financial year."""
    rows: list[PivotRow] = []
    for li in panel.line_items:
        kind = _line_item_kind(panel, li)
        values: list[str] = []
        for fy in panel.years:
            obs = li.observations.get(fy)
            if obs is None or obs.status != "OBSERVED" or obs.value is None:
                values.append(_MISSING)
            elif kind == "eps":
                values.append(_format_eps(obs.value))
            else:
                values.append(_format_crore(obs.value))
        rows.append(PivotRow(label=li.label or li.source_concept_qname, kind=kind, values=tuple(values)))
    return rows


def _write_pivot_sheet(ws, panel: StatementPanel) -> None:
    """Write one sheet: header block + column header + pivoted data rows."""
    from openpyxl.styles import Font

    bold = Font(bold=True)
    years = panel.years
    rows = _build_pivot(panel)
    monetary_rows = [r for r in rows if r.kind == "monetary"]
    eps_rows = [r for r in rows if r.kind == "eps"]

    # Header block: the only place the unit / scale appears.
    ws.cell(row=1, column=1, value=f"{panel.symbol} {_EM_DASH} {panel.basis.capitalize()} {_EM_DASH} {panel.audit_status.capitalize()}").font = bold
    ws.cell(row=2, column=1, value="FY" + "-FY".join(str(y) for y in years))
    ws.cell(row=3, column=1, value=f"{_RUPEES} in crore")

    # Column header row.
    ws.cell(row=4, column=1, value="Label").font = bold
    for ci, fy in enumerate(years, start=2):
        ws.cell(row=4, column=ci, value=f"FY{fy}").font = bold

    row_idx = 5
    for r in monetary_rows:
        ws.cell(row=row_idx, column=1, value=r.label)
        for ci, v in enumerate(r.values, start=2):
            ws.cell(row=row_idx, column=ci, value=v)
        row_idx += 1

    if eps_rows:
        ws.cell(row=row_idx, column=1, value=f"Earnings per share ({_RUPEES} per share)").font = bold
        row_idx += 1
        for r in eps_rows:
            ws.cell(row=row_idx, column=1, value=r.label)
            for ci, v in enumerate(r.values, start=2):
                ws.cell(row=row_idx, column=ci, value=v)
            row_idx += 1

    # Column widths.
    ws.column_dimensions["A"].width = 60
    for ci in range(2, len(years) + 2):
        letter = ws.cell(row=1, column=ci).column_letter
        ws.column_dimensions[letter].width = 16


# ===========================================================================
# Evidence CSV (audit trail)
# ===========================================================================

EVIDENCE_COLUMNS = [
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


def _evidence_rows(panel: StatementPanel) -> list[list[str]]:
    """One row per OBSERVED (line item x year) with full provenance."""
    out: list[list[str]] = []
    for li in panel.line_items:
        for fy in panel.years:
            obs = li.observations.get(fy)
            if obs is None or obs.status != "OBSERVED":
                continue
            dims_json = json.dumps(
                [list(d) for d in obs.dimensions] if obs.dimensions else [],
                ensure_ascii=False,
            )
            out.append([
                li.label or "",
                obs.source_concept_qname or "",
                obs.raw_value or "",
                obs.display_value or "",
                obs.unit or "",
                str(fy),
                obs.evidence_id or "",
                obs.xbrl_sha256 or "",
                obs.filing_id or "",
                str(obs.source_ordinal) if obs.source_ordinal is not None else "",
                obs.period_class or "",
                dims_json,
            ])
    return out


def write_evidence_csv(
    output_dir: Path,
    panels: tuple[StatementPanel, ...],
    filename: str = "TCS_FY2025_FY2026_Evidence.csv",
) -> Path:
    """Write the audit-trail evidence CSV (raw values + provenance)."""
    output_path = output_dir / filename
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(EVIDENCE_COLUMNS)
    for panel in panels:
        for row in _evidence_rows(panel):
            writer.writerow(row)
    output_path.write_text(buf.getvalue(), encoding="utf-8")
    return output_path


# ===========================================================================
# Workbook / CSV output
# ===========================================================================

_SHEET_DEFS = [
    ("P&L", "pl"),
    ("Balance_Sheet", "bs"),
    ("Cash_Flow", "cf"),
]


def _write_excel_workbook(
    output_dir: Path,
    pl_panel: StatementPanel,
    bs_panel: StatementPanel,
    cf_panel: StatementPanel,
) -> Path:
    """Write three pivoted sheets into one Excel workbook."""
    from openpyxl import Workbook

    wb = Workbook()
    default_sheet = wb.active
    if default_sheet is not None:
        wb.remove(default_sheet)

    # Deterministic workbook metadata (no current-time timestamps).
    wb.properties.created = _FIXED_STAMP
    wb.properties.modified = _FIXED_STAMP

    panels = {"pl": pl_panel, "bs": bs_panel, "cf": cf_panel}
    for sheet_name, key in _SHEET_DEFS:
        ws = wb.create_sheet(title=sheet_name)
        _write_pivot_sheet(ws, panels[key])

    output_path = output_dir / "TCS_FY2025_FY2026_Panel_Workbook.xlsx"
    wb.save(output_path)
    return output_path


def _write_csv_files(
    output_dir: Path,
    pl_panel: StatementPanel,
    bs_panel: StatementPanel,
    cf_panel: StatementPanel,
) -> list[Path]:
    """CSV fallback: same pivoted layout, one file per statement."""
    output_files: list[Path] = []
    panels = {"pl": pl_panel, "bs": bs_panel, "cf": cf_panel}
    for sheet_name, key in _SHEET_DEFS:
        panel = panels[key]
        years = panel.years
        output_path = output_dir / f"TCS_FY2025_FY2026_{sheet_name}_Panel.csv"
        buf = io.StringIO()
        writer = csv.writer(buf, lineterminator="\n")
        writer.writerow([
            f"{panel.symbol} {_EM_DASH} {panel.basis.capitalize()} {_EM_DASH} {panel.audit_status.capitalize()}",
        ])
        writer.writerow(["FY" + "-FY".join(str(y) for y in years)])
        writer.writerow([f"{_RUPEES} in crore"])
        writer.writerow(["Label"] + [f"FY{fy}" for fy in years])
        for r in _build_pivot(panel):
            if r.kind == "eps":
                writer.writerow([f"Earnings per share ({_RUPEES} per share)"])
            writer.writerow([r.label] + list(r.values))
        output_path.write_text(buf.getvalue(), encoding="utf-8")
        output_files.append(output_path)
    return output_files


def _build_tcs_panels() -> tuple[StatementPanel, StatementPanel, StatementPanel]:
    """Build all three TCS statement panels for FY2025 and FY2026."""
    snapshots = []
    for fy in [2025, 2026]:
        snapshot, warnings = build_year_snapshot(
            "TCS", "consolidated", "audited", fy,
            data_dir="data", verify_urls=False
        )
        if snapshot:
            snapshots.append(snapshot)
        for w in warnings:
            print(f"  Warning FY{fy}: {w}")

    if len(snapshots) < 2:
        raise RuntimeError(f"Expected 2 snapshots, got {len(snapshots)}")

    pl_profile = load_profile("docs/tcs_consolidated_pl_profile.json")
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    cf_profile = load_profile("docs/tcs_consolidated_cf_profile.json")

    pl_panel = assemble_statement_panel(snapshots, profile=pl_profile, period_class_filter="full_financial_year")
    bs_panel = assemble_statement_panel(snapshots, profile=bs_profile, period_class_filter="fy_end_instant")
    cf_panel = assemble_statement_panel(snapshots, profile=cf_profile, period_class_filter=None)

    return pl_panel, bs_panel, cf_panel


def generate_tcs_workbook(output_dir: str | Path) -> Path | list[Path]:
    """Generate the analyst-friendly TCS workbook and evidence CSV.

    Uses openpyxl to create an Excel workbook with three sheets
    (P&L, Balance_Sheet, Cash_Flow), pivoted horizontally with per-year
    columns; falls back to CSV files if openpyxl is not available.

    A separate evidence CSV (``TCS_FY2025_FY2026_Evidence.csv``) preserves
    the full raw-value/provenance audit trail.

    Args:
        output_dir: Directory to write the workbook and evidence CSV.

    Returns:
        Path to the workbook (Excel) or list of CSV file paths.
    """
    output_path = Path(output_dir)
    output_path.mkdir(parents=True, exist_ok=True)

    print("Building TCS panels for FY2025 and FY2026...")
    pl_panel, bs_panel, cf_panel = _build_tcs_panels()

    # Display columns are needed for the evidence CSV display_value column.
    pl_panel = add_display_columns(pl_panel)
    bs_panel = add_display_columns(bs_panel)
    cf_panel = add_display_columns(cf_panel)

    evidence_path = write_evidence_csv(output_path, (pl_panel, bs_panel, cf_panel))
    print(f"Evidence CSV written to: {evidence_path}")

    try:
        workbook_path = _write_excel_workbook(output_path, pl_panel, bs_panel, cf_panel)
        print(f"Workbook written to: {workbook_path}")
        return workbook_path
    except ImportError:
        print("openpyxl not available, writing CSV files instead...")
        csv_paths = _write_csv_files(output_path, pl_panel, bs_panel, cf_panel)
        for p in csv_paths:
            print(f"CSV written to: {p}")
        return csv_paths


if __name__ == "__main__":
    generate_tcs_workbook("output")
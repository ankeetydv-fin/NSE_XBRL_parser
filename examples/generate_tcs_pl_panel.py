#!/usr/bin/env python
"""Generate TCS Consolidated Statement Panels for FY2025 and FY2026.

Uses manually curated presentation profiles to map HTML statement rows
to XBRL concepts and build Statement of Profit and Loss, Balance Sheet,
and Cash Flow Statement panels.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Add project root to path so `from src.xbrl...` imports resolve
project_root = Path(__file__).parent.parent.absolute()
sys.path.insert(0, str(project_root))

from src.xbrl.presentation_profile import load_profile
from src.xbrl.statement_assembly import (
    assemble_statement_panel,
    panel_to_json,
    panel_to_csv,
    panel_to_report,
    StatementPanel,
)
from src.xbrl.historical import HistoricalFilingSnapshot, build_year_snapshot


# Paths
PROFILE_PL = Path("docs/tcs_consolidated_pl_profile.json")
PROFILE_BS = Path("docs/tcs_consolidated_bs_profile.json")
PROFILE_CF = Path("docs/tcs_consolidated_cf_profile.json")
OUTPUT_DIR = Path("examples")

# FY2025 and FY2026 periods
FINANCIAL_YEARS = [2025, 2026]


def build_snapshots() -> list[HistoricalFilingSnapshot]:
    """Build snapshots for both years."""
    snapshots = []
    for fy in FINANCIAL_YEARS:
        snapshot, warnings = build_year_snapshot(
            "TCS", "consolidated", "audited", fy,
            data_dir="data", verify_urls=False
        )
        if snapshot:
            snapshots.append(snapshot)
        for w in warnings:
            print(f"  Warning FY{fy}: {w}")
    return snapshots


def build_panel(snapshots: list[HistoricalFilingSnapshot], profile_path: Path, statement_name: str, period_class_filter: str = "full_financial_year") -> StatementPanel:
    """Build a statement panel using the given profile."""
    profile = load_profile(profile_path)
    print(f"  {statement_name}: profile has {len(profile.rows)} rows, {len(profile.get_data_rows())} data rows")
    panel = assemble_statement_panel(snapshots, profile=profile, period_class_filter=period_class_filter)
    return panel


def write_outputs(panel: StatementPanel, statement_name: str) -> None:
    """Write JSON, CSV, and Markdown outputs for a panel."""
    OUTPUT_DIR.mkdir(exist_ok=True)

    base = f"TCS_FY2025_FY2026_{statement_name.replace(' ', '_').replace('&', '')}_Panel"

    # JSON
    json_path = OUTPUT_DIR / f"{base}.json"
    print(f"  Writing JSON to {json_path}...")
    json_path.write_text(panel_to_json(panel), encoding="utf-8")

    # CSV
    csv_path = OUTPUT_DIR / f"{base}.csv"
    print(f"  Writing CSV to {csv_path}...")
    csv_path.write_text(panel_to_csv(panel), encoding="utf-8")

    # Markdown
    md_path = OUTPUT_DIR / f"{base}.md"
    print(f"  Writing Markdown to {md_path}...")
    md_path.write_text(panel_to_report(panel), encoding="utf-8")


def print_summary(panel: StatementPanel, statement_name: str) -> None:
    """Print panel summary."""
    print(f"\n=== {statement_name} Summary ===")
    print(f"Total line items: {len(panel.line_items)}")
    print(f"Financial years: {panel.years}")

    for fy in FINANCIAL_YEARS:
        observed = sum(1 for item in panel.line_items
                       if fy in item.observations and item.observations[fy]
                       and item.observations[fy].status == "OBSERVED")
        absent = sum(1 for item in panel.line_items
                     if fy in item.observations and item.observations[fy]
                     and item.observations[fy].status == "ABSENT")
        unavailable = sum(1 for item in panel.line_items
                          if fy in item.observations
                          and item.observations[fy].status == "UNAVAILABLE")
        print(f"  FY{fy}: {observed} OBSERVED, {absent} ABSENT, {unavailable} UNAVAILABLE")


def main():
    """Main entry point."""
    print("Building TCS Consolidated Statement Panels for FY2025 and FY2026...")

    # Build snapshots once for all statements
    print("\nBuilding historical snapshots...")
    snapshots = build_snapshots()
    if not snapshots:
        print("ERROR: No snapshots built. Check data directory.")
        return

    # Build and write each statement panel
    statements = [
        (PROFILE_PL, "Profit_and_Loss", "full_financial_year"),
        (PROFILE_BS, "Balance_Sheet", "fy_end_instant"),
        (PROFILE_CF, "Cash_Flow_Statement", None),
    ]

    for profile_path, statement_name, period_filter in statements:
        print(f"\nAssembling {statement_name} panel...")
        panel = build_panel(snapshots, profile_path, statement_name, period_filter)
        write_outputs(panel, statement_name)
        print_summary(panel, statement_name)

    print("\nAll panels generated successfully!")


if __name__ == "__main__":
    main()
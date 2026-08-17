#!/usr/bin/env python
"""Generate Consolidated Statement Panels for TCS, LT, and ITC for FY2025 and FY2026.

Uses manually curated presentation profiles to map HTML statement rows
to XBRL concepts and build Statement of Profit and Loss, Balance Sheet,
and Cash Flow Statement panels.

LT and ITC panels are generated as PROVISIONAL (see docs/panel_status.md
and docs/TECHNICAL_DEBT.md, DEBT-001). Years without a discoverable filing
are emitted as UNAVAILABLE columns, never omitted.
"""

from __future__ import annotations

import json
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
from src.xbrl.historical import HistoricalFilingSnapshot, build_year_snapshot, fy_period_end


# Paths
OUTPUT_DIR = Path("examples")

# FY2025 and FY2026 periods
FINANCIAL_YEARS = [2025, 2026]


# Company configurations
COMPANIES = [
    {
        "symbol": "TCS",
        "name": "TCS",
        "profiles": {
            "Profit_and_Loss": Path("docs/tcs_consolidated_pl_profile.json"),
            "Balance_Sheet": Path("docs/tcs_consolidated_bs_profile.json"),
            "Cash_Flow_Statement": Path("docs/tcs_consolidated_cf_profile.json"),
        },
        "period_filters": {
            "Profit_and_Loss": "full_financial_year",
            "Balance_Sheet": "fy_end_instant",
            "Cash_Flow_Statement": None,
        },
    },
    {
        "symbol": "LT",
        "name": "LT",
        "provisional": True,
        "profiles": {
            "Profit_and_Loss": Path("docs/lt_consolidated_pl_profile.json"),
            "Balance_Sheet": Path("docs/lt_consolidated_bs_profile.json"),
            "Cash_Flow_Statement": Path("docs/lt_consolidated_cf_profile.json"),
        },
        "period_filters": {
            "Profit_and_Loss": "full_financial_year",
            "Balance_Sheet": "fy_end_instant",
            "Cash_Flow_Statement": None,
        },
    },
    {
        "symbol": "ITC",
        "name": "ITC",
        "provisional": True,
        "profiles": {
            "Profit_and_Loss": Path("docs/itc_consolidated_pl_profile.json"),
            "Balance_Sheet": Path("docs/itc_consolidated_bs_profile.json"),
            "Cash_Flow_Statement": Path("docs/itc_consolidated_cf_profile.json"),
        },
        "period_filters": {
            "Profit_and_Loss": "full_financial_year",
            "Balance_Sheet": "fy_end_instant",
            "Cash_Flow_Statement": None,
        },
    },
]


PROVISIONAL_REASON = (
    "Manually curated profile; pending validation. "
    "See docs/panel_status.md and docs/TECHNICAL_DEBT.md (DEBT-001)."
)

PROVISIONAL_MD_BANNER = (
    "> **STATUS: PROVISIONAL** — Generated from a manually curated profile; "
    "not yet validated to release standard. "
    "See docs/panel_status.md and docs/TECHNICAL_DEBT.md (DEBT-001)."
)


def mark_json_provisional(text: str) -> str:
    """Add ``panel_status`` / ``panel_status_reason`` to a panel JSON document."""
    data = json.loads(text)
    out = {}
    for key, value in data.items():
        out[key] = value
        if key == "audit_status":
            out["panel_status"] = "PROVISIONAL"
            out["panel_status_reason"] = PROVISIONAL_REASON
    return json.dumps(out, indent=2, ensure_ascii=False)


def mark_csv_provisional(text: str) -> str:
    """Prepend a comment row marking the CSV as provisional."""
    return "# PROVISIONAL — " + PROVISIONAL_REASON + "\n" + text


def mark_md_provisional(text: str) -> str:
    """Insert a banner after the panel title in a Markdown report."""
    lines = text.split("\n")
    if not lines:
        return text
    return "\n".join([lines[0], "", PROVISIONAL_MD_BANNER, ""] + lines[1:])


def build_snapshots(company_symbol: str) -> list[HistoricalFilingSnapshot]:
    """Build snapshots for both years for a company.

    A year with no discoverable filing is emitted as a synthetic
    UNAVAILABLE snapshot so the panel column is present (status
    UNAVAILABLE) rather than omitted.
    """
    snapshots = []
    for fy in FINANCIAL_YEARS:
        snapshot, warnings = build_year_snapshot(
            company_symbol, "consolidated", "audited", fy,
            data_dir="data", verify_urls=False
        )
        if snapshot is None:
            snapshot = HistoricalFilingSnapshot(
                financial_year=fy,
                period_end=fy_period_end(fy),
                filing_id=None,
                symbol=company_symbol,
                company_name=company_symbol,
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
            warnings.append(f"FY{fy}: No filing located; column marked UNAVAILABLE")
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


def write_outputs(panel: StatementPanel, company_name: str, statement_name: str, provisional: bool = False) -> None:
    """Write JSON, CSV, and Markdown outputs for a panel.

    When *provisional* is True, every output format carries an explicit
    PROVISIONAL marker (JSON fields, CSV comment row, Markdown banner).
    """
    OUTPUT_DIR.mkdir(exist_ok=True)

    base = f"{company_name}_FY2025_FY2026_{statement_name.replace(' ', '_').replace('&', '')}_Panel"

    # JSON
    json_path = OUTPUT_DIR / f"{base}.json"
    print(f"  Writing JSON to {json_path}...")
    json_text = panel_to_json(panel)
    if provisional:
        json_text = mark_json_provisional(json_text)
    json_path.write_text(json_text, encoding="utf-8")

    # CSV
    csv_path = OUTPUT_DIR / f"{base}.csv"
    print(f"  Writing CSV to {csv_path}...")
    csv_text = panel_to_csv(panel)
    if provisional:
        csv_text = mark_csv_provisional(csv_text)
    csv_path.write_text(csv_text, encoding="utf-8")

    # Markdown
    md_path = OUTPUT_DIR / f"{base}.md"
    print(f"  Writing Markdown to {md_path}...")
    md_text = panel_to_report(panel)
    if provisional:
        md_text = mark_md_provisional(md_text)
    md_path.write_text(md_text, encoding="utf-8")


def print_summary(panel: StatementPanel, company_name: str, statement_name: str) -> None:
    """Print panel summary."""
    print(f"\n=== {company_name} {statement_name} Summary ===")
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


def process_company(company: dict) -> None:
    """Process all statements for a company."""
    symbol = company["symbol"]
    name = company["name"]
    profiles = company["profiles"]
    period_filters = company["period_filters"]

    print(f"\n{'='*60}")
    print(f"Processing {name} ({symbol})")
    print(f"{'='*60}")

    # Build snapshots for this company
    print(f"\nBuilding historical snapshots for {name}...")
    snapshots = build_snapshots(symbol)
    if not snapshots:
        print(f"ERROR: No snapshots built for {name}. Check data directory.")
        return

    # Build and write each statement panel
    statements = [
        ("Profit_and_Loss", profiles["Profit_and_Loss"], period_filters["Profit_and_Loss"]),
        ("Balance_Sheet", profiles["Balance_Sheet"], period_filters["Balance_Sheet"]),
        ("Cash_Flow_Statement", profiles["Cash_Flow_Statement"], period_filters["Cash_Flow_Statement"]),
    ]

    for statement_name, profile_path, period_filter in statements:
        print(f"\nAssembling {statement_name} panel for {name}...")
        panel = build_panel(snapshots, profile_path, statement_name, period_filter)
        write_outputs(panel, name, statement_name, provisional=company.get("provisional", False))
        print_summary(panel, name, statement_name)

    print(f"\n{name} panels generated successfully!")


def main():
    """Main entry point."""
    print("Building Consolidated Statement Panels for FY2025 and FY2026...")
    print("Companies: TCS, LT, ITC")

    for company in COMPANIES:
        process_company(company)

    print("\n" + "="*60)
    print("All companies processed successfully!")
    print("="*60)


if __name__ == "__main__":
    main()
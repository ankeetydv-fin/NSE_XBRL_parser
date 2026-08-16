#!/usr/bin/env python
"""Generate TCS Consolidated P&L Panel for FY2025 and FY2026.

Uses the manually curated presentation profile to map HTML P&L rows
to XBRL concepts and build a Statement of Profit and Loss panel.
"""

from __future__ import annotations

import json
import csv
import io
from pathlib import Path
from decimal import Decimal

from src.xbrl.presentation_profile import load_profile, PresentationProfile
from src.xbrl.historical import (
    assemble_historical_panel,
    panel_to_json,
    panel_to_csv,
    panel_to_report,
    HistoricalPanel,
)
from src.xbrl.evidence import FinancialFactEvidence, FilingMetadata, build_evidence
from src.xbrl.resolver import extract_and_resolve
from datetime import date


# Paths
PROFILE_PATH = Path("docs/tcs_consolidated_pl_profile.json")
OUTPUT_DIR = Path("examples")

# FY2025 and FY2026 periods
FINANCIAL_YEARS = [2025, 2026]


def build_pl_panel() -> tuple[object, list]:
    """Build the P&L panel using the presentation profile."""
    from src.xbrl.historical import assemble_historical_panel
    
    result = assemble_historical_panel(
        symbol="TCS",
        basis="consolidated",
        audit_status="audited",
        financial_years=[2025, 2026],
        data_dir="data",
        verify_urls=False,
    )
    return result.panel, result.warnings


def filter_pl_rows(panel: object) -> list:
    """Filter panel line items to only P&L rows from the profile."""
    profile = load_profile("docs/tcs_consolidated_pl_profile.json")
    pl_concept_qnames = set()
    
    for row in profile.rows:
        if row.concept_qnames:
            for qname in row.concept_qnames:
                pl_concept_qnames.add(qname)
    
    # Filter panel line items to only those in our P&L profile
    filtered_items = []
    for item in panel.line_items:
        if item.identity.concept_qname in pl_concept_qnames:
            # Rebuild observations to only include FY2025 and FY2026
            filtered_obs = {}
            for fy in [2025, 2026]:
                if fy in item.observations:
                    item.observations[fy] = item.observations[fy]
                    filtered_obs[fy] = item.observations[fy]
                else:
                    from src.xbrl.historical import Observation
                    filtered_obs[fy] = None
            # Create new line item with filtered observations
            from src.xbrl.historical import HistoricalLineItem
            filtered_items.append(
                type(panel.line_items[0])(
                    identity=item.identity,
                    label=item.label,
                    observations=filtered_obs
                )
            )
    
    return filtered_items


def main():
    """Main entry point."""
    print("Building TCS Consolidated P&L Panel for FY2025 and FY2026...")
    
    # Load the profile
    profile = load_profile("docs/tcs_consolidated_pl_profile.json")
    print(f"Loaded profile with {len(profile.rows)} rows")
    print(f"Data rows: {len(profile.get_data_rows())}")
    print(f"Section headers: {len(profile.get_section_headers())}")
    print(f"Subtotals: {len(profile.get_subtotals())}")
    print(f"Totals: {len(profile.get_totals())}")
    
    # Build the historical panel
    print("\nAssembling historical panel...")
    from src.xbrl.historical import assemble_historical_panel
    
    result = assemble_historical_panel(
        symbol="TCS",
        basis="consolidated",
        audit_status="audited",
        financial_years=[2025, 2026],
        data_dir="data",
        verify_urls=False,
    )
    panel = result.panel
    
    if result.warnings:
        print(f"Warnings: {len(result.warnings)}")
        for w in result.warnings:
            print(f"  - {w.message}")
    
    # Filter to only P&L profile concepts
    profile = load_profile("docs/tcs_consolidated_pl_profile.json")
    pl_concept_qnames = set()
    for row in profile.rows:
        if row.concept_qnames:
            for qname in row.concept_qnames:
                pl_concept_qnames.add(qname)
    
    print(f"\nProfile has {len(pl_concept_qnames)} unique concept QNames")
    
    # Filter panel line items
    filtered_items = []
    for item in panel.line_items:
        if item.identity.concept_qname in pl_concept_qnames:
            # Keep only FY2025 and FY2026 observations
            filtered_obs = {}
            for fy in [2025, 2026]:
                if fy in item.observations:
                    filtered_obs[fy] = item.observations[fy]
            from src.xbrl.historical import HistoricalLineItem
            filtered_items.append(
                type(panel.line_items[0])(
                    identity=item.identity,
                    label=item.label,
                    observations=item.observations  # Keep all observations, will filter in output
                )
            )
    
    # Create filtered panel
    from src.xbrl.historical import HistoricalPanel
    pl_panel = HistoricalPanel(
        symbol=panel.symbol,
        basis=panel.basis,
        audit_status=panel.audit_status,
        financial_years=(2025, 2026),
        line_items=tuple(filtered_items),
        snapshot_metadata=panel.snapshot_metadata,
    )
    
    # Generate outputs
    OUTPUT_DIR = Path("examples")
    OUTPUT_DIR.mkdir(exist_ok=True)
    
    # JSON
    json_path = Path("examples") / "TCS_FY2025_FY2026_PL_Panel.json"
    print(f"\nWriting JSON to {json_path}...")
    json_path.write_text(panel_to_json(pl_panel), encoding="utf-8")
    
    # CSV
    csv_path = Path("examples") / "TCS_FY2025_FY2026_PL_Panel.csv"
    print(f"Writing CSV to {csv_path}...")
    csv_path.write_text(panel_to_csv(pl_panel), encoding="utf-8")
    
    # Markdown
    md_path = Path("examples") / "TCS_FY2025_FY2026_PL_Panel.md"
    print(f"Writing Markdown to {md_path}...")
    md_path.write_text(panel_to_report(pl_panel), encoding="utf-8")
    
    # Print summary
    print(f"\n=== Panel Summary ===")
    print(f"Total line items: {len(pl_panel.line_items)}")
    print(f"Financial years: {pl_panel.financial_years}")
    
    # Count OBSERVED/ABSENT per year
    for fy in [2025, 2026]:
        observed = sum(1 for item in pl_panel.line_items 
                       if fy in item.observations and item.observations[fy] 
                       and item.observations[fy].status == "OBSERVED")
        absent = sum(1 for item in pl_panel.line_items
                     if fy in item.observations and item.observations[fy] 
                     and item.observations[fy].status == "ABSENT")
        unavailable = sum(1 for item in pl_panel.line_items
                          if fy in item.observations 
                          and item.observations[fy].status == "UNAVAILABLE")
        print(f"  FY{fy}: {observed} OBSERVED, {absent} ABSENT, {unavailable} UNAVAILABLE")
    
    print("\nDone!")


if __name__ == "__main__":
    main()
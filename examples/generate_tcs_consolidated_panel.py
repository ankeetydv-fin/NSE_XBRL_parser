import os
from pathlib import Path
from src.xbrl.historical import (
    assemble_historical_panel,
    panel_to_json,
    panel_to_csv,
    panel_to_report
)
from src.nse.client import build_client

def main():
    out_dir = Path("examples")
    out_dir.mkdir(exist_ok=True)
    
    print("Assembling historical panel for TCS FY2022-FY2026...")
    client = build_client()
    result = assemble_historical_panel(
        symbol="TCS",
        basis="consolidated",
        audit_status="audited",
        financial_years=[2022, 2023, 2024, 2025, 2026],
        data_dir="data",
        client=client,
        verify_urls=False  # Speed up if already downloaded or to skip extra head probes
    )
    
    panel = result.panel
    
    json_path = out_dir / "TCS_FY2022_FY2026_Consolidated_Panel.json"
    csv_path = out_dir / "TCS_FY2022_FY2026_Consolidated_Panel.csv"
    md_path = out_dir / "TCS_FY2022_FY2026_Consolidated_Panel.md"
    
    print(f"Writing {json_path}...")
    json_path.write_text(panel_to_json(panel), encoding="utf-8")
    
    print(f"Writing {csv_path}...")
    csv_path.write_text(panel_to_csv(panel), encoding="utf-8")
    
    print(f"Writing {md_path}...")
    md_path.write_text(panel_to_report(panel), encoding="utf-8")
    
    print(f"Generated {len(panel.line_items)} line items across {len(panel.financial_years)} years.")
    if result.warnings:
        print("Warnings:")
        for w in result.warnings:
            print(f" - {w.financial_year}: {w.message}")
    print("Done.")

if __name__ == "__main__":
    main()

"""Generate hierarchical statement panels for TCS Consolidated FY2025/FY2026."""

from pathlib import Path

from src.xbrl.historical import build_year_snapshot
from src.xbrl.presentation_profile import load_profile, load_hierarchy
from src.xbrl.statement_assembly import assemble_statement_panel
from src.xbrl.statement_hierarchy import (
    panel_to_hierarchical_markdown,
    panel_to_hierarchical_json,
    panel_to_hierarchical_csv,
)


def build_panel(symbol: str, basis: str, audit_status: str, years: list[int], profile_path: str, hierarchy_path: str, period_class: str | None):
    """Build a hierarchical statement panel for the given years."""
    profiles = load_profile(profile_path)
    hierarchy = load_hierarchy(hierarchy_path)
    
    snapshots = []
    for fy in years:
        print(f"  Building snapshot for FY{fy}...")
        snapshot, _ = build_year_snapshot(
            symbol, basis, audit_status, fy,
            data_dir="tests/fixtures", verify_urls=False
        )
        if snapshot is None:
            raise RuntimeError(f"Failed to load snapshot for FY{fy}")
        snapshots.append(snapshot)
    
    panel = assemble_statement_panel(
        snapshots,
        period_class_filter=period_class,
        profile=profiles,
        hierarchy=hierarchy,
    )
    return panel


def main():
    out_dir = Path("examples")
    out_dir.mkdir(exist_ok=True)
    
    years = [2025, 2026]
    
    # Profit and Loss
    print("Building Profit and Loss panel...")
    pl_panel = build_panel(
        "TCS", "consolidated", "audited", years,
        "docs/tcs_consolidated_pl_profile.json",
        "docs/tcs_consolidated_pl_hierarchy.json",
        "full_financial_year",
    )
    
    # Balance Sheet
    print("Building Balance Sheet panel...")
    bs_panel = build_panel(
        "TCS", "consolidated", "audited", years,
        "docs/tcs_consolidated_bs_profile.json",
        "docs/tcs_consolidated_bs_hierarchy.json",
        "fy_end_instant",
    )
    
    # Cash Flow
    print("Building Cash Flow panel...")
    cf_panel = build_panel(
        "TCS", "consolidated", "audited", years,
        "docs/tcs_consolidated_cf_profile.json",
        "docs/tcs_consolidated_cf_hierarchy.json",
        None,  # Mixed period classes
    )
    
    # Write hierarchical outputs
    for name, panel in [("PL", pl_panel), ("BS", bs_panel), ("CF", cf_panel)]:
        md_path = out_dir / f"TCS_FY2025_FY2026_Consolidated_{name}_Hierarchical.md"
        json_path = out_dir / f"TCS_FY2025_FY2026_Consolidated_{name}_Hierarchical.json"
        csv_path = out_dir / f"TCS_FY2025_FY2026_Consolidated_{name}_Hierarchical.csv"
        
        print(f"Writing {md_path}...")
        md_path.write_text(panel_to_hierarchical_markdown(panel), encoding="utf-8")
        
        print(f"Writing {json_path}...")
        json_path.write_text(panel_to_hierarchical_json(panel), encoding="utf-8")
        
        print(f"Writing {csv_path}...")
        csv_path.write_text(panel_to_hierarchical_csv(panel), encoding="utf-8")
        
        print(f"  {name}: {len(panel.line_items)} line items across {len(panel.years)} years")
    
    print("Done.")


if __name__ == "__main__":
    main()
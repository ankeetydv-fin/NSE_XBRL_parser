from pathlib import Path
from src.xbrl.historical import build_year_snapshot
from src.xbrl.statement_assembly import (
    assemble_statement_panel,
    panel_to_json,
    panel_to_csv,
    panel_to_report,
)

def generate_examples():
    data_dir = Path("data")
    examples_dir = Path("examples")
    examples_dir.mkdir(exist_ok=True)
    
    print("Building snapshot for TCS FY2025...")
    s25, _ = build_year_snapshot("TCS", "consolidated", "audited", 2025, data_dir=data_dir, verify_urls=False)
    
    print("Building snapshot for TCS FY2026...")
    s26, _ = build_year_snapshot("TCS", "consolidated", "audited", 2026, data_dir=data_dir, verify_urls=False)
    
    snapshots = [s for s in [s25, s26] if s is not None]
    
    print(f"Assembling statement panel across {len(snapshots)} snapshots...")
    panel = assemble_statement_panel(snapshots)
    
    json_path = examples_dir / "TCS_FY2025_FY2026_Statement_Panel.json"
    csv_path = examples_dir / "TCS_FY2025_FY2026_Statement_Panel.csv"
    md_path = examples_dir / "TCS_FY2025_FY2026_Statement_Panel.md"
    
    json_path.write_text(panel_to_json(panel), encoding="utf-8")
    csv_path.write_text(panel_to_csv(panel), encoding="utf-8")
    md_path.write_text(panel_to_report(panel), encoding="utf-8")
    
    print(f"Generated examples in {examples_dir}/")

if __name__ == "__main__":
    generate_examples()

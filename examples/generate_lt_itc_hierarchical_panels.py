#!/usr/bin/env python
"""Generate hierarchical statement panels for LT and ITC consolidated FY2025/FY2026.

Mirrors examples/generate_tcs_hierarchical_panels.py but uses the merged
company profiles (load_company_profile) and the LT/ITC hierarchy sidecars.

LT and ITC outputs inherit the PROVISIONAL marker from the flat panels
(see docs/panel_status.md and docs/TECHNICAL_DEBT.md, DEBT-001): a year
with no discoverable filing is emitted as a synthetic UNAVAILABLE snapshot
so the column is present, never omitted.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

# Add project root to path so `from src.xbrl...` imports resolve
project_root = Path(__file__).parent.parent.absolute()
sys.path.insert(0, str(project_root))

from src.xbrl.historical import HistoricalFilingSnapshot, build_year_snapshot, fy_period_end
from src.xbrl.presentation_profile import load_company_profile, load_hierarchy
from src.xbrl.statement_assembly import assemble_statement_panel
from src.xbrl.statement_hierarchy import (
    panel_to_hierarchical_markdown,
    panel_to_hierarchical_json,
    panel_to_hierarchical_csv,
)

OUTPUT_DIR = Path("examples")
FINANCIAL_YEARS = [2025, 2026]

COMPANIES = ["LT", "ITC"]

STATEMENTS = [
    ("pl", "Profit_and_Loss", "PL", "full_financial_year"),
    ("bs", "Balance_Sheet", "BS", "fy_end_instant"),
    ("cf", "Cash_Flow_Statement", "CF", None),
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


def build_snapshots(symbol: str) -> list[HistoricalFilingSnapshot]:
    """Build FY2025 + FY2026 snapshots; missing years become UNAVAILABLE."""
    snapshots = []
    for fy in FINANCIAL_YEARS:
        snapshot, warnings = build_year_snapshot(
            symbol, "consolidated", "audited", fy,
            data_dir="data", verify_urls=False,
        )
        if snapshot is None:
            snapshot = HistoricalFilingSnapshot(
                financial_year=fy,
                period_end=fy_period_end(fy),
                filing_id=None,
                symbol=symbol,
                company_name=symbol,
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


def main() -> None:
    OUTPUT_DIR.mkdir(exist_ok=True)

    for symbol in COMPANIES:
        print(f"\n=== {symbol} ===")
        snapshots = build_snapshots(symbol)

        for stmt_key, stmt_name, short, period_filter in STATEMENTS:
            profile = load_company_profile(symbol, stmt_name)
            hierarchy = load_hierarchy(f"docs/{symbol.lower()}_consolidated_{stmt_key}_hierarchy.json")

            panel = assemble_statement_panel(
                snapshots,
                period_class_filter=period_filter,
                profile=profile,
                hierarchy=hierarchy,
            )

            base = f"{symbol}_FY2025_FY2026_Consolidated_{short}_Hierarchical"
            md_path = OUTPUT_DIR / f"{base}.md"
            json_path = OUTPUT_DIR / f"{base}.json"
            csv_path = OUTPUT_DIR / f"{base}.csv"

            print(f"Writing {md_path}...")
            md_path.write_text(mark_md_provisional(panel_to_hierarchical_markdown(panel)), encoding="utf-8")

            print(f"Writing {json_path}...")
            json_path.write_text(mark_json_provisional(panel_to_hierarchical_json(panel)), encoding="utf-8")

            print(f"Writing {csv_path}...")
            csv_path.write_text(mark_csv_provisional(panel_to_hierarchical_csv(panel)), encoding="utf-8")

            print(f"  {symbol} {short}: {len(panel.line_items)} line items, "
                  f"{len(hierarchy.entries)} hierarchy entries, years {list(panel.years)}")

    print("\nDone.")


if __name__ == "__main__":
    main()
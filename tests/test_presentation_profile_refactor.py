"""REF tests for the presentation profile base + override refactor.

Verifies that shared base profiles (profiles/) plus per-company overrides
(overrides/) merge deterministically into profiles that reproduce the
original company profiles exactly, and that generated panels remain
byte-identical (TCS) / functionally identical (LT, ITC).
"""

import importlib.util
import json
from pathlib import Path

from src.xbrl.presentation_profile import (
    PresentationProfile,
    load_company_profile,
    load_merged_profile,
    load_profile,
)
from src.xbrl.statement_assembly import assemble_statement_panel, panel_to_csv, panel_to_json, panel_to_report

ROOT = Path(__file__).parent.parent
DOCS = ROOT / "docs"
EXAMPLES = ROOT / "examples"
PROFILES = ROOT / "profiles"
OVERRIDES = ROOT / "overrides"

STATEMENTS = {
    "Profit_and_Loss": ("pl", "full_financial_year"),
    "Balance_Sheet": ("bs", "fy_end_instant"),
    "Cash_Flow_Statement": ("cf", None),
}

COMPANIES = ["TCS", "LT", "ITC"]


def _load_generator_module():
    """Load examples/generate_all_panels.py without package import."""
    spec = importlib.util.spec_from_file_location(
        "generate_all_panels", EXAMPLES / "generate_all_panels.py"
    )
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


GEN = _load_generator_module()


def _panel(snapshots, statement: str, profile):
    period_filter = STATEMENTS[statement][1]
    return assemble_statement_panel(
        list(snapshots), profile=profile, period_class_filter=period_filter
    )


# =============================================================================
# REF-01: Base + override merge is deterministic, no duplicate line_item_key
# =============================================================================

def test_ref01_merge_is_deterministic():
    """Merging the same base and override twice yields identical profiles."""
    for company in COMPANIES:
        for statement in STATEMENTS:
            a = load_company_profile(company, statement)
            b = load_company_profile(company, statement)
            assert [(r.order, r.label, r.line_item_key) for r in a.rows] == \
                   [(r.order, r.label, r.line_item_key) for r in b.rows]


def test_ref01_no_duplicate_line_item_key_in_merged():
    """Merged PL/BS profiles have unique line_item_keys; CF keeps only the
    pre-existing CashFlowsFromUsedInOperations duplicate from the source data."""
    for company in COMPANIES:
        for statement, (key, _) in STATEMENTS.items():
            profile = load_company_profile(company, statement)
            keys = [r.line_item_key for r in profile.rows if r.line_item_key]
            dups = {k for k in keys if keys.count(k) > 1}
            if key == "cf":
                assert dups == {"CashFlowsFromUsedInOperations"}, f"{company} {statement}: {dups}"
            else:
                assert not dups, f"{company} {statement}: {dups}"


def test_ref01_merged_profile_reproduces_original_company_profile():
    """Merged base+override equals the original docs company profile row-for-row.

    Exception: TCS Cash Flow. docs/tcs_consolidated_cf_profile.json is a
    deliberate customization (verified against the raw filings by
    tests/test_cf_profile_regression.py): row 2 re-mapped to
    ProfitLossForPeriod and row 36 to
    IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges.
    The shared base profile and the TCS override are intentionally left
    untouched, so the merged view no longer reproduces the docs file for
    exactly those two rows.
    """
    docs_file = {
        ("TCS", "pl"): "tcs_consolidated_pl_profile.json",
        ("TCS", "bs"): "tcs_consolidated_bs_profile.json",
        ("TCS", "cf"): "tcs_consolidated_cf_profile.json",
        ("LT", "pl"): "lt_consolidated_pl_profile.json",
        ("LT", "bs"): "lt_consolidated_bs_profile.json",
        ("LT", "cf"): "lt_consolidated_cf_profile.json",
        ("ITC", "pl"): "itc_consolidated_pl_profile.json",
        ("ITC", "bs"): "itc_consolidated_bs_profile.json",
        ("ITC", "cf"): "itc_consolidated_cf_profile.json",
    }
    for company in COMPANIES:
        for statement, (key, _) in STATEMENTS.items():
            merged = load_company_profile(company, statement)
            original = load_profile(DOCS / docs_file[(company, key)])

            def row_tuple(r):
                return (
                    r.order, r.label, r.statement_section, r.context_class,
                    r.is_section_header, r.is_subtotal, r.is_total,
                    r.line_item_key, tuple(sorted((r.qname_map or {}).items())),
                    r.dimension_filter,
                )

            merged_tuples = [row_tuple(r) for r in merged.rows]
            original_tuples = [row_tuple(r) for r in original.rows]
            if (company, key) == ("TCS", "cf"):
                diverging = [
                    i for i, (m, o) in enumerate(zip(merged_tuples, original_tuples))
                    if m != o
                ]
                assert diverging == [1, 35], \
                    f"TCS CF: unexpected divergence at rows {diverging} (expected only rows 2 and 36)"
                assert merged_tuples[1][1] == "Profit before tax"
                assert original_tuples[1][1] == "Profit for the year"
                assert original_tuples[1][7] == "ProfitLossForPeriod"
                assert original_tuples[35][7] == (
                    "IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges"
                )
            else:
                assert merged_tuples == original_tuples, \
                    f"{company} {statement} merged profile diverges from original"


# =============================================================================
# REF-02: Override files contain only differences, not full copies
# =============================================================================

def test_ref02_tcs_override_is_empty():
    """TCS matches the base exactly, so its override carries no operations."""
    data = json.loads((OVERRIDES / "TCS.json").read_text(encoding="utf-8"))
    assert data["removed"] == [] and data["modified"] == [] and data["added"] == []


def test_ref02_overrides_contain_only_differences():
    """LT/ITC overrides are tiny and contain only genuine differences:
    added keys absent from the base, modified rows differing from the base row,
    and removals that exist in the base."""
    for company in ["LT", "ITC"]:
        data = json.loads((OVERRIDES / f"{company}.json").read_text(encoding="utf-8"))

        # Override must be far smaller than any base profile (not a full copy).
        assert len(data["removed"]) + len(data["modified"]) + len(data["added"]) <= 5

        # Added rows: exactly the three known additions, all new vs the base.
        all_added_keys = {r["line_item_key"] for r in data["added"] if r.get("line_item_key")}
        assert all_added_keys == {"InvestmentProperty", "InterestIncome", "DividendIncome"}, \
            f"{company}: unexpected added keys {all_added_keys}"
        for statement, (key, _) in STATEMENTS.items():
            base = PresentationProfile(PROFILES / f"common_indas_{key}.json")
            base_keys = {r.line_item_key for r in base.get_data_rows()}
            section = base.metadata["statement_section"]
            added_keys = {
                r["line_item_key"]
                for r in data["added"]
                if r.get("statement_section") == section and r.get("line_item_key")
            }
            assert added_keys.isdisjoint(base_keys), \
                f"{company} {statement}: added rows duplicate base keys"

        # Modified rows: must differ from the matched base row.
        for mod in data["modified"]:
            match = mod["match"]
            section = match["statement_section"]
            key = next(k for k in ("pl", "bs", "cf")
                       if PresentationProfile(PROFILES / f"common_indas_{k}.json").metadata[
                           "statement_section"] == section)
            base = PresentationProfile(PROFILES / f"common_indas_{key}.json")
            matched = next(r for r in base.rows if _row_matches_criteria(r, match))
            assert mod["row"] != {
                "order": matched.order, "label": matched.label,
                "statement_section": matched.statement_section,
                "context_class": matched.context_class,
                "is_section_header": matched.is_section_header,
                "is_subtotal": matched.is_subtotal,
                "is_total": matched.is_total,
                **({"line_item_key": matched.line_item_key} if matched.line_item_key else {}),
                **({"qname_map": matched.qname_map} if matched.qname_map else {}),
            }, f"{company}: modified row is identical to the base row"

        # Removed rows: must exist in the base.
        for rem in data["removed"]:
            section = rem["statement_section"]
            key = next(k for k in ("pl", "bs", "cf")
                       if PresentationProfile(PROFILES / f"common_indas_{k}.json").metadata[
                           "statement_section"] == section)
            base = PresentationProfile(PROFILES / f"common_indas_{key}.json")
            assert any(_row_matches_criteria(r, rem) for r in base.rows), \
                f"{company}: removed row not present in base: {rem}"


def _row_matches_criteria(row, criteria):
    if criteria.get("statement_section") and row.statement_section != criteria["statement_section"]:
        return False
    if criteria.get("line_item_key") is not None:
        return row.line_item_key == criteria["line_item_key"]
    return row.order == criteria.get("order") and row.label == criteria.get("label")


# =============================================================================
# REF-03: TCS panels byte-identical before and after the refactor
# =============================================================================

def test_ref03_tcs_panels_byte_identical_to_committed_artifacts(
    tcs_pl_panel, tcs_bs_panel, tcs_cf_panel_merged
):
    """TCS panels built from merged profiles are byte-identical to the
    committed (pre-refactor) example artifacts."""
    panels = {
        "Profit_and_Loss": tcs_pl_panel,
        "Balance_Sheet": tcs_bs_panel,
        "Cash_Flow_Statement": tcs_cf_panel_merged,
    }
    for statement in STATEMENTS:
        panel = panels[statement]
        base = f"TCS_FY2025_FY2026_{statement.replace('_', ' ').replace('&', '').replace(' ', '_')}_Panel"
        assert panel_to_json(panel) == (EXAMPLES / f"{base}.json").read_text(encoding="utf-8")
        assert panel_to_csv(panel) == (EXAMPLES / f"{base}.csv").read_text(encoding="utf-8")
        assert panel_to_report(panel) == (EXAMPLES / f"{base}.md").read_text(encoding="utf-8")


# =============================================================================
# REF-04: LT/ITC panels retain provisional statuses and correct values
# =============================================================================

def test_ref04_lt_itc_panels_byte_identical_to_committed_artifacts(
    lt_pl_panel, lt_bs_panel, lt_cf_panel, itc_pl_panel, itc_bs_panel, itc_cf_panel
):
    """LT/ITC panels built from merged profiles match the committed
    provisional artifacts byte-for-byte (values, statuses, PROVISIONAL markers)."""
    panels = {
        ("LT", "Profit_and_Loss"): lt_pl_panel,
        ("LT", "Balance_Sheet"): lt_bs_panel,
        ("LT", "Cash_Flow_Statement"): lt_cf_panel,
        ("ITC", "Profit_and_Loss"): itc_pl_panel,
        ("ITC", "Balance_Sheet"): itc_bs_panel,
        ("ITC", "Cash_Flow_Statement"): itc_cf_panel,
    }
    for company in ["LT", "ITC"]:
        for statement in STATEMENTS:
            panel = panels[(company, statement)]
            base = f"{company}_FY2025_FY2026_{statement.replace('_', ' ').replace('&', '').replace(' ', '_')}_Panel"
            assert GEN.mark_json_provisional(panel_to_json(panel)) == \
                (EXAMPLES / f"{base}.json").read_text(encoding="utf-8")
            assert GEN.mark_csv_provisional(panel_to_csv(panel)) == \
                (EXAMPLES / f"{base}.csv").read_text(encoding="utf-8")
            assert GEN.mark_md_provisional(panel_to_report(panel)) == \
                (EXAMPLES / f"{base}.md").read_text(encoding="utf-8")


def test_ref04_lt_itc_panels_functionally_identical_to_original_profiles(
    lt_pl_panel, lt_bs_panel, lt_cf_panel,
    itc_pl_panel, itc_bs_panel, itc_cf_panel,
    lt_snapshots, itc_snapshots,
):
    """Merged-profile panels equal original-profile panels in every line item,
    observation value, and status."""
    panels = {
        ("LT", "pl"): lt_pl_panel,
        ("LT", "bs"): lt_bs_panel,
        ("LT", "cf"): lt_cf_panel,
        ("ITC", "pl"): itc_pl_panel,
        ("ITC", "bs"): itc_bs_panel,
        ("ITC", "cf"): itc_cf_panel,
    }
    snapshots = {"LT": lt_snapshots, "ITC": itc_snapshots}
    for company in ["LT", "ITC"]:
        for statement, (key, _) in STATEMENTS.items():
            merged_panel = panels[(company, key)]
            original_panel = _panel(snapshots[company], statement, PresentationProfile(
                DOCS / f"{company.lower()}_consolidated_{key}_profile.json"))
            assert merged_panel.line_items == original_panel.line_items
            assert merged_panel.years == original_panel.years
            for item in merged_panel.line_items:
                assert item.observations == \
                    next(o.observations for o in original_panel.line_items
                         if o.source_concept_qname == item.source_concept_qname)


def test_ref04_lt_itc_outputs_are_marked_provisional(lt_pl_panel, itc_pl_panel):
    """LT/ITC JSON artifacts carry the PROVISIONAL status and reason."""
    for company, panel in (("LT", lt_pl_panel), ("ITC", itc_pl_panel)):
        out = json.loads(GEN.mark_json_provisional(panel_to_json(panel)))
        assert out["panel_status"] == "PROVISIONAL"
        assert "DEBT-001" in out["panel_status_reason"]


# =============================================================================
# REF-05: Merge precedence - override content wins for the same line_item_key
# =============================================================================

def test_ref05_override_wins_for_duplicate_line_item_key():
    """When the override modifies a row by line_item_key, the override's
    qname_map (and other fields) win over the base."""
    base_data = {
        "metadata": {"statement_section": "Statement of Profit and Loss"},
        "rows": [
            {
                "order": 1, "label": "Revenue from operations",
                "statement_section": "Statement of Profit and Loss",
                "context_class": "full_financial_year",
                "line_item_key": "RevenueFromOperations",
                "qname_map": {"2026-01-31": "{base}RevenueFromOperations"},
            }
        ],
    }
    override_data = {
        "removed": [],
        "modified": [
            {
                "match": {"statement_section": "Statement of Profit and Loss",
                          "line_item_key": "RevenueFromOperations"},
                "row": {
                    "order": 1, "label": "Revenue from operations (override)",
                    "statement_section": "Statement of Profit and Loss",
                    "context_class": "full_financial_year",
                    "line_item_key": "RevenueFromOperations",
                    "qname_map": {"2026-01-31": "{override}RevenueFromOperations"},
                },
            }
        ],
        "added": [],
    }
    merged = PresentationProfile.from_data(base_data).merge(override_data)
    row = merged.rows[0]
    assert row.qname_map == {"2026-01-31": "{override}RevenueFromOperations"}
    assert row.label == "Revenue from operations (override)"


def test_ref05_override_add_lands_at_specified_position():
    """An added row lands at its declared order and following rows shift."""
    base_data = {
        "metadata": {"statement_section": "Balance Sheet"},
        "rows": [
            {"order": 1, "label": "Assets", "statement_section": "Balance Sheet",
             "context_class": "fy_end_instant", "is_section_header": True},
            {"order": 2, "label": "Goodwill", "statement_section": "Balance Sheet",
             "context_class": "fy_end_instant", "line_item_key": "Goodwill",
             "qname_map": {"2026-01-31": "{b}Goodwill"}},
        ],
    }
    override_data = {
        "removed": [],
        "modified": [],
        "added": [
            {"order": 2, "label": "Investment property", "statement_section": "Balance Sheet",
             "context_class": "fy_end_instant", "line_item_key": "InvestmentProperty",
             "qname_map": {"2026-01-31": "{b}InvestmentProperty"}},
        ],
    }
    merged = PresentationProfile.from_data(base_data).merge(override_data)
    assert [(r.order, r.label, r.line_item_key) for r in merged.rows] == [
        (1, "Assets", None),
        (2, "Investment property", "InvestmentProperty"),
        (3, "Goodwill", "Goodwill"),
    ]


def test_ref05_load_merged_profile_without_override_returns_base():
    """load_merged_profile with no override returns the base unchanged."""
    base = load_merged_profile(PROFILES / "common_indas_pl.json")
    assert len(base.rows) == 36
    assert base.rows == PresentationProfile(PROFILES / "common_indas_pl.json").rows
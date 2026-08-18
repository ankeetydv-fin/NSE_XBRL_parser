"""Phase 5A extension - LT and ITC Reported Statement Hierarchy Tests.

Covers:
- H-LT-01..05: LT hierarchy structure, integrity, profile alignment, values
- H-LT-06..09: ITC hierarchy structure, integrity, profile alignment, values
- H-LT-10: no float / no label inference / no canonical mapping introduced
- H-LT-11: TCS hierarchy tests still pass unchanged
- H-LT-12: existing LT/ITC flat panel outputs remain byte-identical
"""

import json
from pathlib import Path

from src.xbrl.presentation_profile import (
    load_company_profile,
    load_hierarchy,
    profile_row_key,
)
from src.xbrl.statement_assembly import (
    assemble_statement_panel,
    panel_to_csv,
    panel_to_json,
    panel_to_report,
)
from src.xbrl.statement_hierarchy import panel_to_hierarchical_markdown

ROOT = Path(__file__).resolve().parent.parent
EXAMPLES = ROOT / "examples"
FINANCIAL_YEARS = (2025, 2026)

STATEMENTS = ("pl", "bs", "cf")
STATEMENT_NAMES = {
    "pl": "Profit_and_Loss",
    "bs": "Balance_Sheet",
    "cf": "Cash_Flow_Statement",
}
PERIOD_FILTERS = {
    "pl": "full_financial_year",
    "bs": "fy_end_instant",
    "cf": None,
}

PROVISIONAL_BANNER = "STATUS: PROVISIONAL"


def _hier(symbol: str, stmt: str):
    return load_hierarchy(f"docs/{symbol.lower()}_consolidated_{stmt}_hierarchy.json")


def _merged_profile(symbol: str, stmt: str):
    return load_company_profile(symbol, STATEMENT_NAMES[stmt])


def _hier_panel(snapshots, symbol: str, stmt: str):
    """Assemble a hierarchical panel for a symbol/statement from session snapshots."""
    return assemble_statement_panel(
        list(snapshots),
        period_class_filter=PERIOD_FILTERS[stmt],
        profile=_merged_profile(symbol, stmt),
        hierarchy=_hier(symbol, stmt),
    )


def _flat_panel(snapshots, symbol: str, stmt: str):
    """Assemble a flat panel (no hierarchy) for a symbol/statement."""
    return assemble_statement_panel(
        list(snapshots),
        period_class_filter=PERIOD_FILTERS[stmt],
        profile=_merged_profile(symbol, stmt),
    )


def _flat_file(symbol: str, stmt: str, ext: str) -> Path:
    return EXAMPLES / f"{symbol}_FY2025_FY2026_{STATEMENT_NAMES[stmt]}_Panel.{ext}"


# =============================================================================
# H-LT-01: LT Balance Sheet hierarchy has expected top-level sections
# =============================================================================
def test_hl01_lt_bs_top_level_sections(lt_snapshots):
    panel = _hier_panel(lt_snapshots, "LT", "bs")
    hp = panel.to_hierarchical()
    root_labels = [n.label for n in hp.roots]
    assert "ASSETS" in root_labels, f"Expected ASSETS root, got {root_labels}"
    assert "EQUITY AND LIABILITIES" in root_labels, \
        f"Expected EQUITY AND LIABILITIES root, got {root_labels}"


# =============================================================================
# H-LT-02: LT hierarchy has no missing parents
# =============================================================================
def test_hl02_lt_no_missing_parents():
    for stmt in STATEMENTS:
        hier = _hier("LT", stmt)
        hier.validate_against(_merged_profile("LT", stmt))


# =============================================================================
# H-LT-03: LT hierarchy has no cycles
# =============================================================================
def test_hl03_lt_no_cycles():
    for stmt in STATEMENTS:
        _hier("LT", stmt).validate_integrity()


# =============================================================================
# H-LT-04: LT hierarchy rows align exactly with merged LT profile rows
# =============================================================================
def test_hl04_lt_rows_align_with_merged_profile():
    for stmt in STATEMENTS:
        profile = _merged_profile("LT", stmt)
        hier = _hier("LT", stmt)
        profile_keys = {profile_row_key(r) for r in profile.rows}
        hier_keys = set(hier.by_key)
        assert profile_keys == hier_keys, (
            f"LT {stmt}: profile keys not equal to hierarchy keys; "
            f"missing={sorted(profile_keys - hier_keys)} "
            f"extra={sorted(hier_keys - profile_keys)}"
        )
        for r in profile.rows:
            entry = hier.by_key[profile_row_key(r)]
            expected = (
                "header" if r.is_section_header
                else ("subtotal" if r.is_subtotal
                      else ("total" if r.is_total else "data"))
            )
            assert entry.section_type == expected, (
                f"LT {stmt}: row order={r.order} key={profile_row_key(r)!r} "
                f"section_type={entry.section_type}, expected {expected}"
            )


# =============================================================================
# H-LT-05: LT hierarchical values match flat panel values
# =============================================================================
def test_hl05_lt_values_match_flat_panel(lt_snapshots):
    for stmt in STATEMENTS:
        flat = _flat_panel(lt_snapshots, "LT", stmt)
        hier = _hier_panel(lt_snapshots, "LT", stmt)
        assert len(flat.line_items) == len(hier.line_items)
        for flat_li, hier_li in zip(flat.line_items, hier.line_items):
            assert flat_li.identity_id == hier_li.identity_id
            assert flat_li.source_concept_qname == hier_li.source_concept_qname
            for fy in flat.years:
                fo = flat_li.observations[fy]
                ho = hier_li.observations[fy]
                assert fo.status == ho.status
                assert fo.value == ho.value
                assert fo.raw_value == ho.raw_value
                assert fo.evidence_id == ho.evidence_id
                assert fo.source_ordinal == ho.source_ordinal
                assert fo.xbrl_sha256 == ho.xbrl_sha256
                assert fo.filing_id == ho.filing_id
                assert fo.source_concept_qname == ho.source_concept_qname


# =============================================================================
# H-LT-06: ITC Balance Sheet hierarchy has expected top-level sections
# =============================================================================
def test_hl06_itc_bs_top_level_sections(itc_snapshots):
    panel = _hier_panel(itc_snapshots, "ITC", "bs")
    hp = panel.to_hierarchical()
    root_labels = [n.label for n in hp.roots]
    assert "ASSETS" in root_labels, f"Expected ASSETS root, got {root_labels}"
    assert "EQUITY AND LIABILITIES" in root_labels, \
        f"Expected EQUITY AND LIABILITIES root, got {root_labels}"
    assert len(hp.roots) == 2, f"Expected exactly 2 roots, got {root_labels}"


# =============================================================================
# H-LT-07: ITC hierarchy has no missing parents / cycles
# =============================================================================
def test_hl07_itc_no_missing_parents_or_cycles():
    for stmt in STATEMENTS:
        hier = _hier("ITC", stmt)
        hier.validate_integrity()
        hier.validate_against(_merged_profile("ITC", stmt))


# =============================================================================
# H-LT-08: ITC hierarchy rows align exactly with merged ITC profile rows
# =============================================================================
def test_hl08_itc_rows_align_with_merged_profile():
    for stmt in STATEMENTS:
        profile = _merged_profile("ITC", stmt)
        hier = _hier("ITC", stmt)
        profile_keys = {profile_row_key(r) for r in profile.rows}
        hier_keys = set(hier.by_key)
        assert profile_keys == hier_keys, (
            f"ITC {stmt}: profile keys not equal to hierarchy keys; "
            f"missing={sorted(profile_keys - hier_keys)} "
            f"extra={sorted(hier_keys - profile_keys)}"
        )
        for r in profile.rows:
            entry = hier.by_key[profile_row_key(r)]
            expected = (
                "header" if r.is_section_header
                else ("subtotal" if r.is_subtotal
                      else ("total" if r.is_total else "data"))
            )
            assert entry.section_type == expected, (
                f"ITC {stmt}: row order={r.order} key={profile_row_key(r)!r} "
                f"section_type={entry.section_type}, expected {expected}"
            )


# =============================================================================
# H-LT-09: ITC hierarchical values match flat panel values
# =============================================================================
def test_hl09_itc_values_match_flat_panel(itc_snapshots):
    for stmt in STATEMENTS:
        flat = _flat_panel(itc_snapshots, "ITC", stmt)
        hier = _hier_panel(itc_snapshots, "ITC", stmt)
        assert len(flat.line_items) == len(hier.line_items)
        for flat_li, hier_li in zip(flat.line_items, hier.line_items):
            assert flat_li.identity_id == hier_li.identity_id
            assert flat_li.source_concept_qname == hier_li.source_concept_qname
            for fy in flat.years:
                fo = flat_li.observations[fy]
                ho = hier_li.observations[fy]
                assert fo.status == ho.status
                assert fo.value == ho.value
                assert fo.raw_value == ho.raw_value
                assert fo.evidence_id == ho.evidence_id
                assert fo.source_ordinal == ho.source_ordinal
                assert fo.xbrl_sha256 == ho.xbrl_sha256
                assert fo.filing_id == ho.filing_id
                assert fo.source_concept_qname == ho.source_concept_qname


# =============================================================================
# H-LT-10: no float, no label inference, no canonical mapping introduced
# =============================================================================
def test_hl10_no_float_no_canonical_no_label_inference(lt_snapshots, itc_snapshots):
    import ast

    for name in ("statement_assembly.py", "statement_hierarchy.py"):
        source = (ROOT / "src" / "xbrl" / name).read_text(encoding="utf-8")
        tree = ast.parse(source)
        for node in ast.walk(tree):
            if isinstance(node, ast.Call):
                if isinstance(node.func, ast.Name) and node.func.id == "float":
                    assert False, f"Found float() call in {name}"
            if isinstance(node, ast.Constant) and isinstance(node.value, float):
                if node.value not in (0.0, 1.0, -1.0):
                    assert False, f"Found float literal {node.value} in {name}"

    # Sidecar labels must be a subset of profile labels (no invented labels).
    for symbol in ("LT", "ITC"):
        for stmt in STATEMENTS:
            profile = _merged_profile(symbol, stmt)
            hier = _hier(symbol, stmt)
            profile_labels = {r.label for r in profile.rows}
            for e in hier.entries:
                if e.label is not None:
                    assert e.label in profile_labels, (
                        f"{symbol} {stmt}: sidecar label {e.label!r} not in profile labels"
                    )

    # Markdown rendering uses only profile labels (no canonical mapping).
    for symbol, snapshots in (("LT", lt_snapshots), ("ITC", itc_snapshots)):
        panel = _hier_panel(snapshots, symbol, "bs")
        md = panel_to_hierarchical_markdown(panel)
        profile_labels = {r.label for r in _merged_profile(symbol, "bs").rows}
        for line in md.split("\n"):
            if "├─" in line or "└─" in line:
                connector_idx = line.index("├─") if "├─" in line else line.index("└─")
                label = line[connector_idx + 2:].strip()
                if label:
                    assert label in profile_labels, (
                        f"{symbol} BS: markdown label {label!r} not in profile labels"
                    )


# =============================================================================
# H-LT-11: TCS hierarchy tests still pass unchanged
# =============================================================================
def test_hl11_tcs_hierarchy_unchanged(tcs_snapshot_2026):
    snapshot = tcs_snapshot_2026

    bs_profile = load_company_profile("TCS", "Balance_Sheet")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    panel = assemble_statement_panel(
        [snapshot], period_class_filter="fy_end_instant",
        profile=bs_profile, hierarchy=bs_hier,
    )
    hp = panel.to_hierarchical()

    root_labels = [n.label for n in hp.roots]
    assert "ASSETS" in root_labels
    assert "EQUITY AND LIABILITIES" in root_labels

    ppe = hp.nodes_by_key.get("PropertyPlantAndEquipment")
    assert ppe is not None
    assert ppe.parent_key == "Balance Sheet::2::Non-current assets"
    assert ppe.depth == 3

    total_assets = hp.nodes_by_key.get("Assets")
    assert total_assets is not None
    assert total_assets.parent_key == "Balance Sheet::1::ASSETS"
    assert total_assets.depth == 2
    assert total_assets.section_type == "total"


# =============================================================================
# H-LT-12: existing flat panel outputs remain byte-identical
# =============================================================================
def test_hl12_flat_outputs_byte_identical(lt_snapshots, itc_snapshots):
    for symbol, snapshots in (("LT", lt_snapshots), ("ITC", itc_snapshots)):
        for stmt in STATEMENTS:
            flat = _flat_panel(snapshots, symbol, stmt)

            # JSON: strip the provisional marker fields from the committed file.
            committed_json = json.loads(
                _flat_file(symbol, stmt, "json").read_text(encoding="utf-8")
            )
            committed_json.pop("panel_status", None)
            committed_json.pop("panel_status_reason", None)
            assert committed_json == json.loads(panel_to_json(flat)), (
                f"{symbol} {stmt}: flat JSON no longer byte-identical"
            )

            # CSV: strip the provisional comment row from the committed file.
            committed_csv = _flat_file(symbol, stmt, "csv").read_text(encoding="utf-8")
            if committed_csv.startswith("#"):
                committed_csv = committed_csv.split("\n", 1)[1]
            assert committed_csv == panel_to_csv(flat), (
                f"{symbol} {stmt}: flat CSV no longer byte-identical"
            )

            # Markdown: strip the provisional banner from the committed file.
            committed_md = _flat_file(symbol, stmt, "md").read_text(encoding="utf-8")
            lines = committed_md.split("\n")
            out_lines = []
            skip_next_blank = False
            for ln in lines:
                if PROVISIONAL_BANNER in ln:
                    # mark_md_provisional wraps the banner in blank lines
                    # ([title, "", banner, ""] + rest); drop banner and the
                    # blank line that preceded it.
                    if out_lines and out_lines[-1] == "":
                        out_lines.pop()
                    skip_next_blank = True
                    continue
                if skip_next_blank and ln == "":
                    skip_next_blank = False
                    continue
                out_lines.append(ln)
            assert "\n".join(out_lines).strip() == panel_to_report(flat).strip(), (
                f"{symbol} {stmt}: flat Markdown no longer byte-identical"
            )
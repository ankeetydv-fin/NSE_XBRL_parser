"""Phase 5A - Reported Statement Hierarchy Tests."""

import json
from decimal import Decimal
from pathlib import Path

from src.xbrl.historical import build_year_snapshot
from src.xbrl.presentation_profile import load_profile, load_hierarchy, profile_row_key
from src.xbrl.statement_assembly import assemble_statement_panel
from src.xbrl.statement_hierarchy import (
    panel_to_hierarchical_json,
    panel_to_hierarchical_markdown,
    panel_to_hierarchical_csv,
    build_hierarchical_panel,
)

FIXTURE_DIR = Path(__file__).parent / "fixtures"


def _get_snapshot(symbol: str, basis: str, audit_status: str, financial_year: int):
    """Helper to get a snapshot, asserting it exists."""
    snapshot, _ = build_year_snapshot(
        symbol, basis, audit_status, financial_year,
        data_dir=FIXTURE_DIR, verify_urls=False
    )
    assert snapshot is not None
    return snapshot


# ============================================================
# H01: TCS Balance Sheet hierarchy has expected top-level sections
# ============================================================
def test_h01_bs_top_level_sections():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant", 
                                      profile=bs_profile, hierarchy=bs_hier)
    hp = panel.to_hierarchical()
    
    root_labels = [n.label for n in hp.roots]
    assert "ASSETS" in root_labels, f"Expected ASSETS root, got {root_labels}"
    assert "EQUITY AND LIABILITIES" in root_labels, f"Expected EQUITY AND LIABILITIES root, got {root_labels}"


# ============================================================
# H02: PropertyPlantAndEquipment is nested under NON-CURRENT ASSETS
# ============================================================
def test_h02_ppe_under_noncurrent_assets():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                      profile=bs_profile, hierarchy=bs_hier)
    hp = panel.to_hierarchical()
    
    ppe_node = hp.nodes_by_key.get("PropertyPlantAndEquipment")
    assert ppe_node is not None, "PPE node not found"
    assert ppe_node.parent_key == "Balance Sheet::2::Non-current assets", \
        f"PPE parent is {ppe_node.parent_key}, expected Non-current assets"
    assert ppe_node.depth == 3, f"PPE depth is {ppe_node.depth}, expected 3"


# ============================================================
# H03: TOTAL ASSETS appears at depth 2 under ASSETS and is a total row
# ============================================================
def test_h03_total_assets():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                      profile=bs_profile, hierarchy=bs_hier)
    hp = panel.to_hierarchical()
    
    total_assets = hp.nodes_by_key.get("Assets")
    assert total_assets is not None, "Total Assets node not found"
    assert total_assets.parent_key == "Balance Sheet::1::ASSETS", \
        f"Total Assets parent is {total_assets.parent_key}, expected ASSETS"
    assert total_assets.depth == 2, f"Total Assets depth is {total_assets.depth}, expected 2"
    assert total_assets.section_type == "total", \
        f"Total Assets section_type is {total_assets.section_type}, expected total"


# ============================================================
# H04a: no missing parents
# ============================================================
def test_h04a_no_missing_parents():
    for profile_path, hier_path in [
        ("docs/tcs_consolidated_pl_profile.json", "docs/tcs_consolidated_pl_hierarchy.json"),
        ("docs/tcs_consolidated_bs_profile.json", "docs/tcs_consolidated_bs_hierarchy.json"),
        ("docs/tcs_consolidated_cf_profile.json", "docs/tcs_consolidated_cf_hierarchy.json"),
    ]:
        profile = load_profile(profile_path)
        hier = load_hierarchy(hier_path)
        # validate_against checks this
        hier.validate_against(profile)


# ============================================================
# H04b: no cycles
# ============================================================
def test_h04b_no_cycles():
    for hier_path in [
        "docs/tcs_consolidated_pl_hierarchy.json",
        "docs/tcs_consolidated_bs_hierarchy.json",
        "docs/tcs_consolidated_cf_hierarchy.json",
    ]:
        hier = load_hierarchy(hier_path)
        # validate_integrity checks this
        hier.validate_integrity()


# ============================================================
# H04c: no orphans (all nodes reachable from roots)
# ============================================================
def test_h04c_no_orphans():
    for hier_path in [
        "docs/tcs_consolidated_pl_hierarchy.json",
        "docs/tcs_consolidated_bs_hierarchy.json",
        "docs/tcs_consolidated_cf_hierarchy.json",
    ]:
        hier = load_hierarchy(hier_path)
        hier.validate_integrity()  # checks orphans


# ============================================================
# H04d: supplied depth equals derived depth
# ============================================================
def test_h04d_depth_matches_derived():
    for hier_path in [
        "docs/tcs_consolidated_pl_hierarchy.json",
        "docs/tcs_consolidated_bs_hierarchy.json",
        "docs/tcs_consolidated_cf_hierarchy.json",
    ]:
        hier = load_hierarchy(hier_path)
        hier.validate_integrity()  # checks depth


# ============================================================
# H05: Number of leaf/data rows equals number of profile data rows
# ============================================================
def test_h05_data_row_count():
    # PL
    pl_profile = load_profile("docs/tcs_consolidated_pl_profile.json")
    pl_hier = load_hierarchy("docs/tcs_consolidated_pl_hierarchy.json")
    pl_data_rows = sum(1 for r in pl_profile.rows 
                       if not r.is_section_header and not r.is_subtotal and not r.is_total)
    pl_hier_data = sum(1 for e in pl_hier.entries if e.section_type == "data")
    assert pl_hier_data == pl_data_rows, f"PL: hierarchy data={pl_hier_data} vs profile data={pl_data_rows}"
    
    # BS
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    bs_data_rows = sum(1 for r in bs_profile.rows 
                       if not r.is_section_header and not r.is_subtotal and not r.is_total)
    bs_hier_data = sum(1 for e in bs_hier.entries if e.section_type == "data")
    assert bs_hier_data == bs_data_rows, f"BS: hierarchy data={bs_hier_data} vs profile data={bs_data_rows}"
    
    # CF
    cf_profile = load_profile("docs/tcs_consolidated_cf_profile.json")
    cf_hier = load_hierarchy("docs/tcs_consolidated_cf_hierarchy.json")
    cf_data_rows = sum(1 for r in cf_profile.rows 
                       if not r.is_section_header and not r.is_subtotal and not r.is_total)
    cf_hier_data = sum(1 for e in cf_hier.entries if e.section_type == "data")
    assert cf_hier_data == cf_data_rows, f"CF: hierarchy data={cf_hier_data} vs profile data={cf_data_rows}"


# ============================================================
# H06: Values remain identical to the approved flat panel
# ============================================================
def test_h06_values_identical():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    # Flat panel (no hierarchy)
    flat_panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant", 
                                           profile=bs_profile)
    # Hierarchical panel
    hier_panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                           profile=bs_profile, hierarchy=bs_hier)
    
    # Compare line items
    assert len(flat_panel.line_items) == len(hier_panel.line_items)
    for flat_li, hier_li in zip(flat_panel.line_items, hier_panel.line_items):
        assert flat_li.identity_id == hier_li.identity_id
        assert flat_li.source_concept_qname == hier_li.source_concept_qname
        for fy in flat_panel.years:
            flat_obs = flat_li.observations[fy]
            hier_obs = hier_li.observations[fy]
            assert flat_obs.status == hier_obs.status
            assert flat_obs.value == hier_obs.value
            assert flat_obs.raw_value == hier_obs.raw_value
            assert flat_obs.evidence_id == hier_obs.evidence_id
            assert flat_obs.source_ordinal == hier_obs.source_ordinal
            assert flat_obs.xbrl_sha256 == hier_obs.xbrl_sha256
            assert flat_obs.filing_id == hier_obs.filing_id
            assert flat_obs.source_concept_qname == hier_obs.source_concept_qname
    
    # Also verify flat JSON output is unchanged
    flat_json = assemble_statement_panel([s26], period_class_filter="fy_end_instant", 
                                          profile=bs_profile, hierarchy=None)
    hier_json = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                          profile=bs_profile, hierarchy=bs_hier)
    # The line items should be identical
    for f, h in zip(flat_json.line_items, hier_json.line_items):
        assert f.identity_id == h.identity_id
        for fy in flat_json.years:
            assert f.observations[fy].value == h.observations[fy].value


# ============================================================
# H07: Provenance fields remain present and unchanged
# ============================================================
def test_h07_provenance_preserved():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                      profile=bs_profile, hierarchy=bs_hier)
    
    for li in panel.line_items:
        for fy in panel.years:
            obs = li.observations[fy]
            if obs.status == "OBSERVED":
                assert obs.evidence_id is not None, "evidence_id missing"
                assert obs.source_ordinal is not None, "source_ordinal missing"
                assert obs.xbrl_sha256 is not None, "xbrl_sha256 missing"
                assert obs.filing_id is not None, "filing_id missing"
                assert obs.source_concept_qname is not None, "source_concept_qname missing"


# ============================================================
# H08: Markdown output shows indentation reflecting hierarchy
# ============================================================
def test_h08_markdown_indentation():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                      profile=bs_profile, hierarchy=bs_hier)
    md = panel_to_hierarchical_markdown(panel)
    
    # Check tree characters present
    assert "├─" in md, "Missing ├─ tree character"
    assert "└─" in md, "Missing └─ tree character"
    assert "│" in md, "Missing │ tree character"
    
    # Check ASSETS at top level (no indent before ├─)
    assets_line = None
    ppe_line = None
    for line in md.split("\n"):
        if "├─ ASSETS" in line or "└─ ASSETS" in line:
            assets_line = line
        if "Property, plant and equipment" in line:
            ppe_line = line
    
    assert assets_line is not None, "ASSETS not found in markdown"
    assert ppe_line is not None, "PPE not found in markdown"
    
    # PPE should be more indented than ASSETS
    assets_connector_idx = assets_line.index("├─") if "├─" in assets_line else assets_line.index("└─")
    ppe_connector_idx = ppe_line.index("├─") if "├─" in ppe_line else ppe_line.index("└─")
    assert ppe_connector_idx > assets_connector_idx, \
        f"PPE (idx={ppe_connector_idx}) not more indented than ASSETS (idx={assets_connector_idx})"


# ============================================================
# H09: JSON/CSV include parent_line_item_key and depth columns
# ============================================================
def test_h09_json_csv_hierarchy_fields():
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                      profile=bs_profile, hierarchy=bs_hier)
    
    # JSON
    j = panel_to_hierarchical_json(panel)
    data = json.loads(j)
    assert "hierarchy" in data
    for entry in data["hierarchy"]:
        assert "parent_line_item_key" in entry, "parent_line_item_key missing in JSON hierarchy"
        assert "depth" in entry, "depth missing in JSON hierarchy"
    
    # CSV
    csv_str = panel_to_hierarchical_csv(panel)
    header = csv_str.split("\n")[0]
    assert "parent_line_item_key" in header, "parent_line_item_key missing in CSV header"
    assert "depth" in header, "depth missing in CSV header"
    assert "section_type" in header, "section_type missing in CSV header"


# ============================================================
# H10: No float, no canonical mapping, no label inference introduced
# ============================================================
def test_h10_no_float_no_canonical():
    import ast
    
    # Check statement_assembly.py for float()
    source = Path(__file__).parent.parent / "src" / "xbrl" / "statement_assembly.py"
    tree = ast.parse(source.read_text(encoding="utf-8"))
    for node in ast.walk(tree):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "float":
                assert False, "Found float() call in statement_assembly.py"
    
    # Check statement_hierarchy.py for float()
    source2 = Path(__file__).parent.parent / "src" / "xbrl" / "statement_hierarchy.py"
    tree2 = ast.parse(source2.read_text(encoding="utf-8"))
    for node in ast.walk(tree2):
        if isinstance(node, ast.Call):
            if isinstance(node.func, ast.Name) and node.func.id == "float":
                assert False, "Found float() call in statement_hierarchy.py"
        if isinstance(node, ast.Constant) and isinstance(node.value, float):
            if node.value not in (0.0, 1.0, -1.0):
                assert False, f"Found float literal {node.value} in statement_hierarchy.py"
    
    # Verify hierarchical markdown labels are subset of profile labels (no invented labels)
    s26 = _get_snapshot("TCS", "consolidated", "audited", 2026)
    bs_profile = load_profile("docs/tcs_consolidated_bs_profile.json")
    bs_hier = load_hierarchy("docs/tcs_consolidated_bs_hierarchy.json")
    panel = assemble_statement_panel([s26], period_class_filter="fy_end_instant",
                                      profile=bs_profile, hierarchy=bs_hier)
    md = panel_to_hierarchical_markdown(panel)
    
    profile_labels = {r.label for r in bs_profile.rows}
    for line in md.split("\n"):
        if "├─" in line or "└─" in line:
            # Extract label after tree connector
            connector_idx = line.index("├─") if "├─" in line else line.index("└─")
            label = line[connector_idx + 2:].strip()
            if label and label not in profile_labels:
                # Could be a section title or disclaimer
                if not line.startswith("#") and not line.startswith("**") and not line.startswith("DISCLAIMER"):
                    assert False, f"Label '{label}' not in profile labels"
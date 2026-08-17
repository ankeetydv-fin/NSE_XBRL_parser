"""Phase 5A - Reported Statement Hierarchy.

Transforms the flat StatementPanel into a hierarchical representation using
a curated hierarchy sidecar (stable key -> parent_key, depth, section_type).

Boundaries:
- No canonical mapping ("Revenue", "Assets", "EBITDA" etc.).
- No statement reconstruction from raw XBRL alone.
- No calculations or ratios.
- No LLM or semantic inference.
- No taxonomy required.
- Missing values are None with status ABSENT or UNAVAILABLE, never 0.
- Decimal only; zero float anywhere in this module.
"""

from __future__ import annotations

import csv
import io
import json
import logging
from dataclasses import dataclass, replace
from decimal import Decimal
from typing import Any, Optional

from .display_format import add_display_columns
from .presentation_profile import HierarchyEntry
from .statement_assembly import StatementLineItem, StatementPanel

logger = logging.getLogger(__name__)


@dataclass(frozen=True, slots=True)
class HierarchicalStatementNode:
    """A node in the hierarchical statement tree."""
    key: str
    label: Optional[str]
    section_type: str
    depth: int
    parent_key: Optional[str]
    order: Optional[int]
    line_item: Optional[StatementLineItem]
    children: tuple["HierarchicalStatementNode", ...] = ()


@dataclass(frozen=True, slots=True)
class HierarchicalStatementPanel:
    """Hierarchical view of a StatementPanel."""
    symbol: str
    basis: str
    audit_status: str
    years: tuple[int, ...]
    sections: tuple[str, ...]
    roots: tuple[HierarchicalStatementNode, ...]
    nodes_by_key: dict[str, HierarchicalStatementNode]
    line_items: tuple[StatementLineItem, ...]
    snapshot_metadata: tuple[dict, ...]


def build_hierarchical_panel(panel: StatementPanel) -> HierarchicalStatementPanel:
    """Build a HierarchicalStatementPanel from a StatementPanel with attached hierarchy."""
    hierarchy = panel.hierarchy
    if not hierarchy:
        raise ValueError("StatementPanel has no hierarchy attached; assemble the panel with a hierarchy definition.")
    nodes: dict[str, HierarchicalStatementNode] = {}
    for entry in hierarchy.values():
        nodes[entry.key] = HierarchicalStatementNode(
            key=entry.key,
            label=entry.label,
            section_type=entry.section_type,
            depth=entry.depth,
            parent_key=entry.parent_key,
            order=entry.order,
            line_item=None,
        )
    for li in panel.line_items:
        node = nodes.get(li.source_concept_qname)
        if node is not None and node.line_item is None:
            nodes[node.key] = replace(node, line_item=li)
    # Build parent -> list of child KEYS
    children_map: dict[str, list[str]] = {}
    for node in nodes.values():
        if node.parent_key is not None:
            children_map.setdefault(node.parent_key, []).append(node.key)
    # Sort child keys by order
    for parent_key, child_keys in children_map.items():
        children_map[parent_key] = sorted(child_keys, key=lambda k: (nodes[k].order if nodes[k].order is not None else 1 << 30, k))
    # Process parents in bottom-up order (deepest first) so children are ready when parents are built
    parent_keys_sorted = sorted(children_map.keys(), key=lambda k: -nodes[k].depth)
    for parent_key in parent_keys_sorted:
        child_keys = children_map[parent_key]
        parent = nodes[parent_key]
        child_nodes = tuple(nodes[k] for k in child_keys)
        nodes[parent_key] = replace(parent, children=child_nodes)
    roots = tuple(sorted((n for n in nodes.values() if n.parent_key is None), key=lambda n: (n.order if n.order is not None else 1 << 30, n.key)))
    return HierarchicalStatementPanel(
        symbol=panel.symbol,
        basis=panel.basis,
        audit_status=panel.audit_status,
        years=panel.years,
        sections=panel.sections,
        roots=roots,
        nodes_by_key=nodes,
        line_items=tuple(panel.line_items),
        snapshot_metadata=panel.snapshot_metadata,
    )


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return str(o)
        return super().default(o)


def _obs_to_dict(o: Any) -> dict:
    return {
        "identity_id": o.identity_id,
        "financial_year": o.financial_year,
        "filing_id": o.filing_id,
        "value": str(o.value) if o.value is not None else None,
        "raw_value": o.raw_value,
        "display_value": o.display_value,
        "status": o.status,
        "unit": o.unit,
        "source_ordinal": o.source_ordinal,
        "evidence_id": o.evidence_id,
        "xbrl_sha256": o.xbrl_sha256,
        "period_class": o.period_class,
        "dimensions": [list(d) for d in o.dimensions] if o.dimensions else None,
        "source_concept_qname": o.source_concept_qname,
    }


def _node_to_dict(node: HierarchicalStatementNode) -> dict:
    d = {
        "key": node.key,
        "label": node.label,
        "section_type": node.section_type,
        "depth": node.depth,
        "parent_line_item_key": node.parent_key,
        "order": node.order,
        "children": [_node_to_dict(c) for c in node.children],
    }
    if node.line_item is not None:
        d["line_item_key"] = node.line_item.source_concept_qname
        d["observations"] = {str(y): _obs_to_dict(node.line_item.observations[y]) for y in node.line_item.observations}
    return d


def panel_to_hierarchical_markdown(panel: StatementPanel) -> str:
    """Render the hierarchical statement as Markdown with tree characters."""
    hp = build_hierarchical_panel(panel)
    lines = []
    lines.append(f"# Financial Statement Panel: {panel.symbol} (hierarchical)")
    lines.append(f"**Basis:** {panel.basis} | **Audit Status:** {panel.audit_status}")
    lines.append("")
    lines.append("DISCLAIMER: Values are raw XBRL facts. No canonical financial mapping has been applied.")
    lines.append("Concept names are observed local names, not financial labels.")
    lines.append("")
    lines.append("Hierarchy reflects the reported presentation structure from the curated profile.")
    lines.append("")
    title = panel.sections[0] if panel.sections else "Statement"
    lines.append(f"## {title}")
    lines.extend(_tree_lines(hp.roots))
    return "\n".join(lines)


def _tree_lines(roots: tuple[HierarchicalStatementNode, ...]) -> list[str]:
    out = []
    def walk(nodes: tuple[HierarchicalStatementNode, ...], prefix: str, last: bool) -> None:
        count = len(nodes)
        for i, node in enumerate(nodes):
            is_last = i == count - 1
            connector = "└─ " if is_last else "├─ "
            out.append(f"{prefix}{connector}{node.label or node.key}")
            if node.children:
                child_prefix = prefix + ("   " if is_last else "│  ")
                walk(node.children, child_prefix, is_last)
    walk(roots, "", True)
    return out


def panel_to_hierarchical_json(panel: StatementPanel) -> str:
    """Serialize the hierarchical statement to JSON with tree and flat line items."""
    hp = build_hierarchical_panel(panel)
    panel = add_display_columns(panel)
    hier = panel.hierarchy
    assert hier is not None
    out = {
        "symbol": panel.symbol,
        "basis": panel.basis,
        "audit_status": panel.audit_status,
        "years": list(panel.years),
        "sections": list(panel.sections),
        "hierarchy": [
            {
                "key": e.key,
                "parent_line_item_key": e.parent_key,
                "depth": e.depth,
                "section_type": e.section_type,
                "label": e.label,
                "order": e.order,
            }
            for e in hier.values()
        ],
        "tree": [_node_to_dict(n) for n in hp.roots],
        "line_items": [
            {
                "statement_section": li.statement_section,
                "label": li.label,
                "source_concept_qname": li.source_concept_qname,
                "identity_id": li.identity_id,
                "observations": {str(y): _obs_to_dict(li.observations[y]) for y in panel.years},
            }
            for li in panel.line_items
        ],
        "snapshot_metadata": [dict(m) for m in panel.snapshot_metadata],
    }
    return json.dumps(out, cls=_DecimalEncoder, indent=2, ensure_ascii=False)


def panel_to_hierarchical_csv(panel: StatementPanel) -> str:
    """Serialize the hierarchical statement to CSV with parent/depth/section_type columns."""
    build_hierarchical_panel(panel)
    from .statement_assembly import _CSV_COLUMNS
    cols = list(_CSV_COLUMNS) + ["parent_line_item_key", "depth", "section_type"]
    buf = io.StringIO()
    writer = csv.writer(buf, lineterminator="\n")
    writer.writerow(cols)
    panel = add_display_columns(panel)
    hierarchy = panel.hierarchy
    for item in panel.line_items:
        identity = item.identity
        entry = hierarchy.get(item.source_concept_qname) if hierarchy else None
        for fy in panel.years:
            obs = item.observations.get(fy)
            if obs is None:
                continue
            row = [
                identity.identity_id,
                identity.statement_section or "",
                identity.local_name,
                identity.concept_qname,
                identity.namespace_uri,
                identity.unit_measure or "",
                identity.context_signature or "",
                json.dumps([list(d) for d in identity.dimensions], sort_keys=True, ensure_ascii=False),
                item.label or "",
                str(fy),
                obs.status,
                str(obs.value) if obs.value is not None else "",
                obs.raw_value or "",
                obs.display_value or "",
                obs.unit or "",
                obs.period_class or "",
                str(obs.source_ordinal) if obs.source_ordinal is not None else "",
                obs.evidence_id or "",
                obs.xbrl_sha256 or "",
                obs.filing_id or "",
                obs.source_concept_qname or "",
            ]
            row += [entry.parent_key or "" if entry else "", str(entry.depth) if entry else "", entry.section_type if entry else ""]
            writer.writerow(row)
    return buf.getvalue()
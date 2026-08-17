"""Presentation Profile Module for TCS Consolidated P&L.

This module provides a manually curated presentation profile that maps
HTML P&L table rows to XBRL concept QNames. The profile is static JSON
loaded at runtime - NO runtime label matching or inference is performed.

The profile explicitly maps each P&L row in the NSE iXBRL HTML table
to exact XBRL concept QNames from the in-capmkt taxonomy.

Profiles are organized as shared base profiles (common across companies)
plus per-company override files that are merged at load time.
"""

from __future__ import annotations

import dataclasses
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Literal, Optional

ProfileContextClass = Literal[
    "full_financial_year",
    "year_to_date",
    "quarter",
    "fy_end_instant",
    "interim_instant",
    "previous_year_duration",
    "other_duration",
    "other_instant",
    "forever",
    "unknown",
]


@dataclass(frozen=True, slots=True)
class ProfileRow:
    """One row in the presentation profile.

    Maps a P&L HTML table row to XBRL concept QNames.
    """
    order: int
    """Row order from HTML table (1-based)."""

    label: str
    """Human-readable label from HTML table."""

    statement_section: str
    """Statement section name, e.g., 'Statement of Profit and Loss'."""

    concept_qnames: tuple[str, ...]
    """Exact XBRL concept QNames (Clark notation) from in-capmkt taxonomy.
    Empty tuple for section headers/subtotals with no direct XBRL fact.
    DEPRECATED: Use line_item_key and qname_map instead."""

    context_class: str
    """Expected period class: 'full_financial_year' or 'quarter'."""

    is_section_header: bool = False
    """True for section headers like 'Income', 'Expenses'."""

    is_subtotal: bool = False
    """True for subtotal rows like 'Total income', 'Total expenses'."""

    is_total: bool = False
    """True for grand total rows like 'Total profit (loss) for period'."""

    line_item_key: str | None = None
    """Stable key for cross-year alignment (e.g., 'RevenueFromOperations').
    None for section headers/subtotals without direct XBRL facts."""

    qname_map: dict[str, str] | None = None
    """Mapping from taxonomy version (e.g., '2026-01-31') to namespace-specific QName.
    Used to select the correct QName for a given filing year.
    None for section headers/subtotals without direct XBRL facts."""

    dimension_filter: dict | None = None
    """Filter to select the correct fact among multiple with the same QName.
    Default: {"require_no_dimensions": true} for data rows.
    If None and row has line_item_key, default filter applies.
    Supported keys:
    - "require_no_dimensions": bool (default true) — if true, only facts with empty dimensions pass.
    - "allowed_dimension_axes": list[str] — only facts with these dimension axes pass.
    - "excluded_dimension_axes": list[str] — facts with these axes are excluded."""

    def get_qname_for_version(self, version: str) -> str | None:
        """Get the QName for a specific taxonomy version.
        
        Args:
            version: Taxonomy version string (e.g., '2026-01-31')
            
        Returns:
            The QName for that version, or None if not available.
        """
        if self.qname_map:
            return self.qname_map.get(version)
        # Fallback to old concept_qnames (deprecated)
        for qname in self.concept_qnames:
            if version in qname:
                return qname
        return None


def _build_row(item: dict) -> ProfileRow:
    """Build a ProfileRow from a profile JSON row dict, applying defaults.

    Handles both old format (concept_qnames) and new format
    (line_item_key + qname_map).
    """
    concept_qnames = tuple(item.get("concept_qnames", []))
    line_item_key = item.get("line_item_key")
    qname_map = item.get("qname_map")
    dimension_filter = item.get("dimension_filter")

    # If new format not present but concept_qnames exists, derive line_item_key from first QName
    if line_item_key is None and concept_qnames:
        first_qname = concept_qnames[0]
        if "}" in first_qname:
            line_item_key = first_qname.split("}")[1]
        else:
            line_item_key = first_qname

    # Apply default dimension_filter for data rows
    if dimension_filter is None and line_item_key:
        dimension_filter = {"require_no_dimensions": True}

    return ProfileRow(
        order=item["order"],
        label=item["label"],
        statement_section=item["statement_section"],
        concept_qnames=concept_qnames,
        context_class=item["context_class"],
        is_section_header=item.get("is_section_header", False),
        is_subtotal=item.get("is_subtotal", False),
        is_total=item.get("is_total", False),
        line_item_key=line_item_key,
        qname_map=qname_map,
        dimension_filter=dimension_filter,
    )


def _profile_row_to_dict(row: ProfileRow) -> dict:
    """Serialize a ProfileRow back to a profile JSON row dict."""
    d = {
        "order": row.order,
        "label": row.label,
        "statement_section": row.statement_section,
        "context_class": row.context_class,
        "is_section_header": row.is_section_header,
        "is_subtotal": row.is_subtotal,
        "is_total": row.is_total,
    }
    if row.line_item_key:
        d["line_item_key"] = row.line_item_key
    if row.qname_map is not None:
        d["qname_map"] = dict(row.qname_map)
    if row.concept_qnames:
        d["concept_qnames"] = list(row.concept_qnames)
    if row.dimension_filter is not None:
        d["dimension_filter"] = row.dimension_filter
    return d


def _row_matches(row: ProfileRow, criteria: dict) -> bool:
    """True if row matches the given criteria dict.

    Criteria keys:
    - statement_section: must equal row's statement section.
    - line_item_key: match data rows by key.
    - order/label: match keyless rows by order and label.
    """
    if criteria.get("statement_section") and row.statement_section != criteria["statement_section"]:
        return False
    if "line_item_key" in criteria and criteria["line_item_key"] is not None:
        return row.line_item_key == criteria["line_item_key"]
    if "order" in criteria:
        return row.order == criteria.get("order") and row.label == criteria.get("label")
    return False


class PresentationProfile:
    """Manually curated presentation profile for TCS Consolidated P&L.

    Loads profile from static JSON. No runtime label matching.
    """

    def __init__(self, profile_path: str | Path):
        self.profile_path = Path(profile_path)
        self._metadata: dict = {}
        self._rows: list[ProfileRow] = []
        self._load()

    @classmethod
    def from_data(cls, data: dict, profile_path: str | Path = "<merged>") -> PresentationProfile:
        """Build a profile directly from a profile JSON data dict."""
        obj = cls.__new__(cls)
        obj.profile_path = Path(profile_path)
        obj._metadata = {}
        obj._rows = []
        obj._load_data(data)
        return obj

    def _load(self) -> None:
        with open(self.profile_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self._load_data(data)

    def _load_data(self, data: dict) -> None:
        self._metadata = dict(data.get("metadata", {}))
        self._rows = [_build_row(item) for item in data.get("rows", [])]

    def merge(self, override_data: dict) -> PresentationProfile:
        """Merge this base profile with a company override data dict.

        Override operations (all deterministic):
        - removed: list of match dicts; keyless rows are matched by
          (statement_section, order, label), data rows by line_item_key.
        - modified: list of {"match": {...}, "row": {...}}; the row replaces
          the matched base row wholesale (override content wins).
        - added: list of full row dicts; each row's order is its final
          position in the merged sequence. Base rows fill the remaining
          positions in their original order.

        After applying operations, all rows are renumbered 1..N by position,
        so the merged profile reproduces the original company profile exactly.
        Raises ValueError on unresolvable matches or duplicate line_item_key.
        """
        section = self._metadata.get("statement_section", "")

        # 1. Apply removals (section-filtered).
        rows = list(self._rows)
        for entry in override_data.get("removed", []):
            if entry.get("statement_section") != section:
                continue
            rows = [r for r in rows if not _row_matches(r, entry)]

        # 2. Apply modifications (override row wins for matched line_item_key).
        for mod in override_data.get("modified", []):
            match = mod.get("match", {})
            if match.get("statement_section") != section:
                continue
            new_row = _build_row(mod["row"])
            idx = next((i for i, r in enumerate(rows) if _row_matches(r, match)), None)
            if idx is None:
                raise ValueError(
                    f"Override 'modified' row has no match in base profile: {match}"
                )
            rows[idx] = new_row

        # 3. Apply additions at their final positions (section-filtered).
        added = [
            _build_row(a)
            for a in override_data.get("added", [])
            if a.get("statement_section") == section
        ]
        added.sort(key=lambda r: r.order)

        merged = []
        base_iter = iter(rows)
        pos = 1
        while True:
            if added and added[0].order == pos:
                merged.append(added.pop(0))
            else:
                try:
                    merged.append(next(base_iter))
                except StopIteration:
                    merged.extend(added)
                    added = []
                    break
            pos += 1

        # 4. Renumber rows by position 1..N.
        for i, row in enumerate(merged, start=1):
            merged[i - 1] = dataclasses.replace(row, order=i)

        # 5. Guard: the merge must not introduce new duplicate line_item_key
        # values (pre-existing duplicates in the base profile are preserved).
        base_keys = [r.line_item_key for r in self._rows if r.line_item_key]
        base_dups = {k for k, c in Counter(base_keys).items() if c > 1}
        merged_keys = [r.line_item_key for r in merged if r.line_item_key]
        new_dups = {k for k, c in Counter(merged_keys).items() if c > 1}
        if new_dups - base_dups:
            raise ValueError(
                f"Merged profile introduced duplicate line_item_key values: {sorted(new_dups - base_dups)}"
            )

        data = {
            "metadata": dict(self._metadata),
            "rows": [_profile_row_to_dict(r) for r in merged],
        }
        return PresentationProfile.from_data(data, self.profile_path)

    @property
    def metadata(self) -> dict:
        return dict(self._metadata)

    @property
    def rows(self) -> tuple[ProfileRow, ...]:
        return tuple(self._rows)

    def get_data_rows(self) -> tuple[ProfileRow, ...]:
        """Return only rows with line_item_key (data rows, not headers)."""
        return tuple(r for r in self._rows if r.line_item_key)

    def get_section_headers(self) -> tuple[ProfileRow, ...]:
        """Return section header rows."""
        return tuple(r for r in self._rows if r.is_section_header)

    def get_subtotals(self) -> tuple[ProfileRow, ...]:
        """Return subtotal rows."""
        return tuple(r for r in self._rows if r.is_subtotal)

    def get_totals(self) -> tuple[ProfileRow, ...]:
        """Return total rows."""
        return tuple(r for r in self._rows if r.is_total)


def load_profile(profile_path: str | Path) -> PresentationProfile:
    """Convenience function to load a profile."""
    return PresentationProfile(profile_path)


def load_merged_profile(base_path: str | Path, override_path: str | Path | None = None) -> PresentationProfile:
    """Load a base profile and merge the company override file on top of it.

    If override_path is None, returns the base profile unchanged.
    """
    base = PresentationProfile(base_path)
    if override_path is None:
        return base
    with open(override_path, "r", encoding="utf-8") as f:
        override_data = json.load(f)
    return base.merge(override_data)


_STATEMENT_KEYS = {
    "pl": "pl",
    "profit_and_loss": "pl",
    "balance_sheet": "bs",
    "bs": "bs",
    "cash_flow_statement": "cf",
    "cf": "cf",
}


def load_company_profile(
    company: str,
    statement: str,
    base_dir: str | Path = "profiles",
    override_dir: str | Path = "overrides",
) -> PresentationProfile:
    """Load the merged presentation profile for a company and statement.

    Resolves profiles/<common_indas_{statement}.json> as the base and
    overrides/<COMPANY>.json as the company-specific override file.
    Supported statement values: 'pl', 'Profit_and_Loss', 'bs',
    'Balance_Sheet', 'cf', 'Cash_Flow_Statement'.
    """
    stmt_key = _STATEMENT_KEYS.get(str(statement).lower())
    if stmt_key is None:
        raise ValueError(f"Unknown statement: {statement!r}")
    base_path = Path(base_dir) / f"common_indas_{stmt_key}.json"
    override_path = Path(override_dir) / f"{company.upper()}.json"
    return load_merged_profile(base_path, override_path)


_SECTION_TYPES = frozenset({"header", "data", "subtotal", "total"})


@dataclass(frozen=True, slots=True)
class HierarchyEntry:
    """One node in the reported presentation hierarchy (Phase 5A)."""
    key: str
    """Stable key: line_item_key if present, else '{statement_section}::{order}::{label}'."""
    parent_key: Optional[str]
    """Parent's stable key; None for root nodes."""
    depth: int
    """Depth from root (root = 1)."""
    section_type: str
    """One of 'header', 'data', 'subtotal', 'total'."""
    label: Optional[str] = None
    """Display label from profile."""
    order: Optional[int] = None
    """Profile row order for deterministic sorting."""


def profile_row_key(row: ProfileRow) -> str:
    """Compute stable key for a profile row."""
    if row.line_item_key:
        return row.line_item_key
    return f"{row.statement_section}::{row.order}::{row.label}"


class StatementHierarchy:
    """Parsed hierarchy sidecar: stable key -> parent/depth/section_type."""

    def __init__(self, hierarchy_path: str | Path):
        self.path = Path(hierarchy_path)
        with open(self.path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self._entries = self._build_entries(data)

    @classmethod
    def from_data(cls, data: dict, path: str = "<hierarchy>") -> "StatementHierarchy":
        obj = cls.__new__(cls)
        obj.path = Path(path)
        obj._entries = obj._build_entries(data)
        return obj

    @staticmethod
    def _build_entries(data: dict) -> tuple[HierarchyEntry, ...]:
        entries = []
        for item in data.get("entries", []):
            sec = item.get("section_type", "data")
            if sec not in _SECTION_TYPES:
                raise ValueError(f"Invalid section_type: {sec!r}")
            entries.append(HierarchyEntry(
                key=item["key"],
                parent_key=item.get("parent_key"),
                depth=int(item["depth"]),
                section_type=sec,
                label=item.get("label"),
                order=item.get("order"),
            ))
        keys = [e.key for e in entries]
        if len(keys) != len(set(keys)):
            raise ValueError("Duplicate keys in hierarchy")
        return tuple(entries)

    @property
    def entries(self) -> tuple[HierarchyEntry, ...]:
        return self._entries

    @property
    def by_key(self) -> dict[str, HierarchyEntry]:
        return {e.key: e for e in self._entries}

    def validate_integrity(self) -> None:
        by_key = self.by_key
        for e in self._entries:
            if e.parent_key is not None and e.parent_key not in by_key:
                raise ValueError(f"Hierarchy entry {e.key!r} has missing parent {e.parent_key!r}")
        for e in self._entries:
            seen = {e.key}
            node = e
            depth = 1
            while node.parent_key is not None:
                node = by_key[node.parent_key]
                if node.key in seen:
                    raise ValueError(f"Hierarchy cycle detected at {node.key!r}")
                seen.add(node.key)
                depth += 1
            if depth != e.depth:
                raise ValueError(f"Hierarchy entry {e.key!r} has depth {e.depth} but derived depth {depth}")
        children: dict[str, list[str]] = {e.key: [] for e in self._entries}
        for e in self._entries:
            if e.parent_key is not None:
                children[e.parent_key].append(e.key)
        reachable: set[str] = set()
        stack = [e.key for e in self._entries if e.parent_key is None]
        while stack:
            k = stack.pop()
            if k in reachable:
                continue
            reachable.add(k)
            stack.extend(children.get(k, []))
        if reachable != set(by_key):
            missing = sorted(set(by_key) - reachable)
            raise ValueError(f"Hierarchy has orphan nodes not reachable from roots: {missing}")

    def validate_against(self, profile: PresentationProfile) -> None:
        self.validate_integrity()
        profile_keys: dict[str, list[ProfileRow]] = {}
        for r in profile.rows:
            profile_keys.setdefault(profile_row_key(r), []).append(r)
        hier_keys = set(self.by_key)
        if set(profile_keys) != hier_keys:
            missing = sorted(set(profile_keys) - hier_keys)
            extra = sorted(hier_keys - set(profile_keys))
            raise ValueError(f"Hierarchy keys do not match profile: missing={missing} extra={extra}")
        for key, rows in profile_keys.items():
            entry = self.by_key[key]
            for r in rows:
                expected = "header" if r.is_section_header else ("subtotal" if r.is_subtotal else ("total" if r.is_total else "data"))
                if entry.section_type != expected:
                    raise ValueError(f"Hierarchy entry {key!r} section_type {entry.section_type!r} does not match profile row order={r.order} ({expected})")
                if entry.label is not None and all(r.label != entry.label for r in rows):
                    raise ValueError(f"Hierarchy entry {key!r} label {entry.label!r} does not match any profile label for that key")


def load_hierarchy(hierarchy_path: str | Path) -> StatementHierarchy:
    """Load a hierarchy definition from a JSON sidecar file."""
    return StatementHierarchy(hierarchy_path)
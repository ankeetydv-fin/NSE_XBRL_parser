"""Presentation Profile Module for TCS Consolidated P&L.

This module provides a manually curated presentation profile that maps
HTML P&L table rows to XBRL concept QNames. The profile is static JSON
loaded at runtime - NO runtime label matching or inference is performed.

The profile explicitly maps each P&L row in the NSE iXBRL HTML table
to exact XBRL concept QNames from the in-capmkt taxonomy.
"""

from __future__ import annotations

import json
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
    Empty tuple for section headers/subtotals with no direct XBRL fact."""

    context_class: str
    """Expected period class: 'full_financial_year' or 'quarter'."""

    is_section_header: bool = False
    """True for section headers like 'Income', 'Expenses'."""

    is_subtotal: bool = False
    """True for subtotal rows like 'Total income', 'Total expenses'."""

    is_total: bool = False
    """True for grand total rows like 'Total profit (loss) for period'."""


class PresentationProfile:
    """Manually curated presentation profile for TCS Consolidated P&L.

    Loads profile from static JSON. No runtime label matching.
    """

    def __init__(self, profile_path: str | Path):
        self.profile_path = Path(profile_path)
        self._rows: list[ProfileRow] = []
        self._load()

    def _load(self) -> None:
        with open(self.profile_path, "r", encoding="utf-8") as f:
            data = json.load(f)

        rows = []
        for item in data.get("rows", []):
            rows.append(ProfileRow(
                order=item["order"],
                label=item["label"],
                statement_section=item["statement_section"],
                concept_qnames=tuple(item.get("concept_qnames", [])),
                context_class=item["context_class"],
                is_section_header=item.get("is_section_header", False),
                is_subtotal=item.get("is_subtotal", False),
                is_total=item.get("is_total", False),
            ))
        self._rows = rows

    @property
    def rows(self) -> tuple[ProfileRow, ...]:
        return tuple(self._rows)

    def get_data_rows(self) -> tuple[ProfileRow, ...]:
        """Return only rows with concept_qnames (data rows, not headers)."""
        return tuple(r for r in self._rows if r.concept_qnames)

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
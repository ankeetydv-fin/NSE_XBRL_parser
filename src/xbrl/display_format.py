"""Safe financial display formatting for statement panels.

Decimal-only. No float anywhere. No scaling of stored values: display
strings are derived views; ``raw_value`` and ``value`` are never modified.
"""

from __future__ import annotations

import re
from dataclasses import replace
from decimal import Decimal
from typing import TYPE_CHECKING, Optional

if TYPE_CHECKING:
    from .statement_assembly import StatementPanel

LAKH: Decimal = Decimal("100000")
CRORE: Decimal = Decimal("10000000")

_RUPEES = "\u20b9"


def _unit_local_names(unit: Optional[str]) -> tuple[str, ...]:
    """Extract local names from an XBRL unit descriptor, deterministically.

    Handles the unit forms produced by :func:`historical._first_unit_measure`:

    - ``{http://www.xbrl.org/2003/iso4217}INR`` -> ``("INR",)``
    - ``DIVIDE:{...}INR/{...}shares`` -> ``("INR", "shares")``
    - legacy ``iso4217:INR`` -> ``("INR",)``
    """
    if not unit:
        return ()
    s = unit
    if s.startswith("DIVIDE:"):
        s = s[len("DIVIDE:"):]
    names: list[str] = []
    for part in re.split(r"[/,]", s):
        name = part.rsplit("}", 1)[-1]
        name = name.rsplit(":", 1)[-1]
        if name:
            names.append(name)
    return tuple(names)


def _is_inr(unit: Optional[str]) -> bool:
    return "INR" in _unit_local_names(unit)


def _is_inr_per_share(unit: Optional[str]) -> bool:
    names = _unit_local_names(unit)
    return "INR" in names and ("shares" in names or "PerShare" in names)


def to_lakhs(value: Decimal) -> Decimal:
    """Convert a Decimal value to lakhs (divide by 100,000). Exact Decimal arithmetic."""
    return value / LAKH


def to_crores(value: Decimal) -> Decimal:
    """Convert a Decimal value to crores (divide by 10,000,000). Exact Decimal arithmetic."""
    return value / CRORE


def _group_integer_digits(digits: str) -> str:
    """Apply Indian digit grouping (last 3, then groups of 2) to a digit string."""
    if len(digits) <= 3:
        return digits
    head, tail = digits[:-3], digits[-3:]
    parts = []
    while len(head) > 2:
        parts.append(head[-2:])
        head = head[:-2]
    parts.append(head)
    return ",".join(reversed(parts)) + "," + tail


def format_indian_number(value: Decimal) -> str:
    """Format a Decimal with Indian digit grouping, without changing its value.

    - zero -> ``"0"``
    - negative -> leading ``-`` on the grouped magnitude
    - decimal fraction kept, trailing zeros stripped
    """
    if value is None:
        return ""
    if value == 0:
        return "0"
    sign = "-" if value < 0 else ""
    fixed = format(abs(value), "f")
    int_part, dot, frac_part = fixed.partition(".")
    if not dot:
        frac_part = ""
    frac_part = frac_part.rstrip("0")
    grouped = _group_integer_digits(int_part)
    if frac_part:
        return f"{sign}{grouped}.{frac_part}"
    return f"{sign}{grouped}"


def format_currency(value: Decimal, unit: str) -> str:
    """Format a Decimal for display based on its XBRL unit.

    - INR monetary facts: convert to crore if ``abs(value) >= 10,000,000``,
      else to lakh if ``abs(value) >= 100,000``, else keep INR. Always uses
      Indian digit grouping and a ``crore`` / ``lakh`` suffix when converted.
    - INR-per-share facts: never converted; ``"₹134.19"`` style.
    - Other / missing units: value left as-is; unit appended if available.
    """
    if value is None:
        return ""

    names = _unit_local_names(unit)
    is_inr = "INR" in names

    if not is_inr:
        suffix = "/".join(names)
        if suffix:
            return f"{format_indian_number(value)} {suffix}"
        return format_indian_number(value)

    if _is_inr_per_share(unit):
        sign = "-" if value < 0 else ""
        return f"{sign}{_RUPEES}{format_indian_number(abs(value))}"

    sign = "-" if value < 0 else ""
    abs_value = abs(value)
    if abs_value >= CRORE:
        return f"{sign}{_RUPEES}{format_indian_number(to_crores(abs_value))} crore"
    if abs_value >= LAKH:
        return f"{sign}{_RUPEES}{format_indian_number(to_lakhs(abs_value))} lakh"
    return f"{sign}{_RUPEES}{format_indian_number(abs_value)}"


def add_display_columns(panel: "StatementPanel") -> "StatementPanel":
    """Return a new panel with a ``display_value`` string on each OBSERVED observation.

    The raw ``value`` / ``raw_value`` and all provenance fields are preserved
    unchanged (frozen dataclasses are rebuilt via ``replace``). ABSENT and
    UNAVAILABLE observations keep ``display_value=None``.

    Idempotent and deterministic: applying it twice yields the same result.
    """
    new_line_items = []
    for li in panel.line_items:
        new_observations = {}
        for fy, obs in li.observations.items():
            if obs.status == "OBSERVED" and obs.value is not None:
                display = format_currency(obs.value, obs.unit or "")
            else:
                display = None
            new_observations[fy] = replace(obs, display_value=display)
        new_line_items.append(replace(li, observations=new_observations))
    return replace(panel, line_items=new_line_items)
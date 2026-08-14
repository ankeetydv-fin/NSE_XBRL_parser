"""Deterministic fingerprints for XBRL contexts and units."""

from __future__ import annotations

from typing import Iterable


def context_fingerprint(
    entity_scheme: str | None,
    entity_identifier: str | None,
    period_type: str | None,
    start_date: str | None,
    end_date: str | None,
    instant: str | None,
    dimensions: Iterable[tuple[str, str]],
) -> tuple:
    """Build a canonical context fingerprint.

    Dimension pairs are sorted by ``(dim_qname, member_qname)`` before
    comparison so that contexts differing only in dimension declaration
    order are treated as semantically identical.

    Returns:
        A hashable tuple.
    """
    dims = tuple(sorted(tuple(dim) for dim in dimensions))
    return (
        entity_scheme,
        entity_identifier,
        period_type,
        start_date,
        end_date,
        instant,
        dims,
    )


def unit_fingerprint(measures: Iterable[str], divide: bool, numerator=(), denominator=()) -> tuple:
    """Build a canonical unit fingerprint.

    Simple units are represented as a sorted tuple of measure QNames.
    Divide units (e.g. ``INRPerShare``) are represented as a three-part
    tuple so that numerator and denominator measures are never conflated.
    """
    if not divide:
        return ("simple", tuple(sorted(measures)))
    return ("divide", tuple(sorted(numerator)), tuple(sorted(denominator)))
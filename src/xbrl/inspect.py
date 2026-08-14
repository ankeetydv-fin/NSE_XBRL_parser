"""CLI: python -m src.xbrl.inspect <path> — reconnaissance summary for one file."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from .recon import recon_document


def _fmt_qname(tag: str) -> str:
    if tag.startswith("{") and "}" in tag:
        return f"{tag[1:tag.index('}')]}:{tag[tag.index('}') + 1:]}"
    return tag


def _render(path: str) -> str:
    report = recon_document(path)
    doc = report.document
    lines = [
        f"File: {doc.path}",
        f"Size: {doc.file_size} bytes",
        f"SHA-256: {doc.sha256}",
        f"Declared encoding: {doc.declared_encoding or 'not declared'}",
        f"Root: {_fmt_qname(report.root_tag)}",
        f"SchemaRef: {report.schema_ref_href or 'none'}",
        f"Namespaces ({len(report.namespace_map)}):",
    ]
    for prefix, uri in sorted(report.namespace_map.items()):
        lines.append(f"  {prefix or '(default)'}: {uri}")
    lines.append(f"Contexts: {len(report.contexts)}")
    lines.append(f"  unique fingerprints: {len(report.unique_context_fingerprints)}")
    instants = sum(1 for c in report.contexts if c.period_type == "instant")
    durations = sum(1 for c in report.contexts if c.period_type == "duration")
    lines.append(f"  instant={instants} duration={durations}")
    with_dims = sum(1 for c in report.contexts if c.dimensions)
    lines.append(f"  with dimensions: {with_dims}")
    lines.append(f"Units: {len(report.units)}")
    lines.append(f"Facts: {len(report.facts)}")
    lines.append(f"  numeric: {len(report.numeric_facts)}")
    lines.append(f"  non-numeric: {len(report.nonnumeric_facts)}")
    lines.append(f"  interpretation failures: {report.interpretation_failures}")
    lines.append(f"Concepts: {len(report.concept_inventory)}")
    lines.append(f"Dimension members: {len(report.dimension_inventory)}")
    lines.append(f"Exact duplicate groups: {len(report.exact_duplicates)}")
    lines.append(f"Semantic duplicate groups: {len(report.semantic_duplicates)}")
    lines.append("Sample interpreted numeric facts (Decimal, raw -> interpreted):")
    shown = 0
    for fact in report.numeric_facts:
        if fact.decimals is None:
            continue
        iv = fact.interpreted_value
        if iv is None:
            continue
        lines.append(
            f"  {_fmt_qname(fact.concept)} ctx={fact.context_ref} "
            f"decimals={fact.decimals} scale={fact.scale} raw={fact.raw_value!r} "
            f"-> {iv}"
        )
        shown += 1
        if shown >= 10:
            break
    if shown == 0:
        lines.append("  (no numeric facts with decimals found)")
    return "\n".join(lines)


def _cli() -> int:
    parser = argparse.ArgumentParser(description="XBRL reconnaissance inspector")
    parser.add_argument("path", help="Path to XBRL instance XML")
    args = parser.parse_args()
    try:
        print(_render(args.path))
        return 0
    except Exception as e:
        print(f"ERROR: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
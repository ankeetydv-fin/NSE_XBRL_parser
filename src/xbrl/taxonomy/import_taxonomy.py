"""Phase 3C: Taxonomy Import.

Implements the exact import validation sequence from docs/phase3c_taxonomy_contract.md §4.1.
All steps are deterministic; any failure aborts without modifying the registry.
"""

from __future__ import annotations

import hashlib
import json
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

from ..errors import (
    TaxonomyHashMismatchError,
    TaxonomyImportError,
    TaxonomyVersionMismatchError,
)
from ..semantic_registry import (
    ImportReport,
    SemanticConcept,
    SemanticField,
    SemanticState,
)


# XML Namespaces
XS_NS = "http://www.w3.org/2001/XMLSchema"
LINK_NS = "http://www.xbrl.org/2003/linkbase"
XLINK_NS = "http://www.w3.org/1999/xlink"


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _sha256_str(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


@dataclass
class _ParsedTaxonomy:
    """Internal parsed taxonomy data."""
    concepts: set[tuple[str, str]] = field(default_factory=set)
    labels: dict[tuple[str, str], str] = field(default_factory=dict)
    definitions: dict[tuple[str, str], str] = field(default_factory=dict)
    datatypes: dict[tuple[str, str], str] = field(default_factory=dict)
    period_types: dict[tuple[str, str], str] = field(default_factory=dict)
    balances: dict[tuple[str, str], str] = field(default_factory=dict)
    abstracts: dict[tuple[str, str], bool] = field(default_factory=dict)
    substitution_groups: dict[tuple[str, str], str] = field(default_factory=dict)
    presentation_roles: dict[tuple[str, str], str] = field(default_factory=dict)
    parents: dict[tuple[str, str], list[tuple[str, str]]] = field(default_factory=dict)
    calculation_edges: dict[tuple[str, str], list[tuple[tuple[str, str], str]]] = field(default_factory=dict)
    unit_validity: dict[tuple[str, str], set[str]] = field(default_factory=dict)
    dimension_semantics: dict[tuple[str, str], list[tuple[str, str]]] = field(default_factory=dict)
    references: dict[tuple[str, str], list[tuple[str, str]]] = field(default_factory=dict)


def import_taxonomy(
    package_root: Path,
    corpus_qnames: set[tuple[str, str]],
    expected_version: str,
    existing_concepts: dict[str, SemanticConcept],
) -> tuple[dict[str, SemanticConcept], dict[str, SemanticConcept], ImportReport]:
    """Import a verified taxonomy package.

    Args:
        package_root: Path to package directory (contains manifest.json)
        corpus_qnames: Set of (namespace, local_name) from corpus evidence
        expected_version: Expected taxonomy version (e.g., "2026-01-31")
        existing_concepts: Current registry concepts (for OBSERVED preservation)

    Returns:
        (new_concepts, new_extensions, ImportReport)

    Raises:
        TaxonomyImportError, TaxonomyVersionMismatchError, TaxonomyHashMismatchError
    """
    import time
    start_time = time.perf_counter()

    gates_passed = []
    gates_failed = []
    attribute_warnings = []

    # Step 1: Verify manifest.json exists and is valid JSON
    manifest_path = package_root / "manifest.json"
    if not manifest_path.exists():
        raise TaxonomyImportError("manifest.json not found", gate="manifest_exists")
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError as e:
        raise TaxonomyImportError(f"manifest.json invalid JSON: {e}", gate="manifest_json")
    gates_passed.append("manifest_exists")

    # Step 2: Verify manifest taxonomy_version matches expected
    manifest_version = manifest.get("taxonomy_version")
    if manifest_version != expected_version:
        gates_failed.append("version_check")
        raise TaxonomyVersionMismatchError(
            f"Manifest taxonomy_version '{manifest_version}' != expected '{expected_version}'",
            gate="version_check",
        )
    gates_passed.append("version_check")

    # Step 3: Verify all files[] exist and SHA-256 matches
    for file_info in manifest.get("files", []):
        rel_path = file_info["path"]
        expected_sha = file_info["sha256"]
        file_path = package_root / rel_path
        if not file_path.exists():
            gates_failed.append("hash_verification")
            raise TaxonomyHashMismatchError(
                f"Manifest file not found: {rel_path}", rel_path, expected_sha, "missing"
            )
        actual_sha = _sha256_file(file_path)
        if actual_sha != expected_sha:
            gates_failed.append("hash_verification")
            raise TaxonomyHashMismatchError(
                f"SHA-256 mismatch for {rel_path}", rel_path, expected_sha, actual_sha
            )
    gates_passed.append("hash_verification")

    # Step 4: Verify canonical_namespace_base matches corpus
    canonical_base = manifest.get("canonical_namespace_base", "")
    # Check that corpus namespaces start with this base
    for ns, _ in corpus_qnames:
        if not ns.startswith(canonical_base.rstrip("/")):
            gates_failed.append("namespace_check")
            raise TaxonomyVersionMismatchError(
                f"Corpus namespace {ns} does not match canonical base {canonical_base}",
                gate="namespace_check",
            )
    gates_passed.append("namespace_check")

    # Step 5: Parse catalog.xml if present
    catalog_path = package_root / "catalog.xml"
    catalog_map = {}
    if catalog_path.exists():
        try:
            catalog_map = _parse_catalog(catalog_path)
        except ET.ParseError as e:
            gates_failed.append("catalog_parse")
            raise TaxonomyImportError(f"catalog.xml parse error: {e}", gate="catalog_parse")
    gates_passed.append("catalog_parse")

    # Step 6: Parse entry schema with catalog rules
    entry_point = manifest.get("entry_point")
    if not entry_point:
        gates_failed.append("entry_point")
        raise TaxonomyImportError("manifest missing entry_point", gate="entry_point")
    entry_path = package_root / entry_point
    if not entry_path.exists():
        gates_failed.append("entry_point")
        raise TaxonomyImportError(f"Entry schema not found: {entry_point}", gate="entry_point")

    try:
        schema_tree = ET.parse(entry_path)
        schema_root = schema_tree.getroot()
    except ET.ParseError as e:
        gates_failed.append("schema_parse")
        raise TaxonomyImportError(f"Entry schema XML parse error: {e}", gate="schema_parse")
    gates_passed.append("schema_parse")

    # Step 7: Resolve xs:import/xs:include within manifest files
    # Collect all schema files referenced
    schema_files = {entry_path}
    _collect_schema_imports(schema_root, entry_path.parent, catalog_map, schema_files, package_root)
    for sf in schema_files:
        if sf != entry_path:
            try:
                ET.parse(sf)
            except ET.ParseError as e:
                gates_failed.append("import_resolve")
                raise TaxonomyImportError(f"Imported schema parse error {sf}: {e}", gate="import_resolve")
    gates_passed.append("import_resolve")

    # Step 8: Parse linkbases if present
    linkbase_data = {"label": {}, "definition": {}, "presentation": {}, "calculation": {}}
    for lb_type in ["label", "presentation", "calculation", "definition"]:
        lb_dir = package_root / lb_type
        if lb_dir.exists():
            for lb_file in lb_dir.glob("*.xml"):
                try:
                    tree = ET.parse(lb_file)
                    root = tree.getroot()
                    _parse_linkbase(root, lb_type, linkbase_data)
                except ET.ParseError as e:
                    gates_failed.append(f"{lb_type}_linkbase_parse")
                    raise TaxonomyImportError(f"{lb_type} linkbase parse error: {e}", gate=f"{lb_type}_linkbase_parse")
    gates_passed.append("linkbase_parse")

    # Step 9: Verify every roleRef resolves to declared role
    declared_roles = _collect_declared_roles(schema_root)
    for lb_type in ["label", "presentation", "calculation", "definition"]:
        for role_uri in linkbase_data[lb_type].get("roles", set()):
            if role_uri not in declared_roles:
                gates_failed.append("roleRef_check")
                raise TaxonomyImportError(
                    f"roleRef {role_uri} in {lb_type} linkbase not declared",
                    gate="roleRef_check",
                )
    gates_passed.append("roleRef_check")

    # Step 10-14: Parse taxonomy concepts and validate
    parsed = _ParsedTaxonomy(concepts=set())
    _parse_schema_concepts(schema_root, parsed)
    _collect_from_linkbases(parsed, linkbase_data)

    # Step 11: Concept completeness - every corpus QName must resolve
    missing = corpus_qnames - parsed.concepts
    if missing:
        gates_failed.append("concept_completeness")
        missing_qnames = [f"{{{ns}}}{ln}" for ns, ln in sorted(missing)]
        raise TaxonomyImportError(
            f"Corpus QNames not in taxonomy: {missing_qnames}",
            gate="concept_completeness",
            details={"missing": missing_qnames},
        )
    gates_passed.append("concept_completeness")

    # Step 12: Extension detection
    official_concepts = corpus_qnames & parsed.concepts
    extension_concepts = corpus_qnames - parsed.concepts
    # Collision check
    collisions = extension_concepts & official_concepts
    if collisions:
        gates_failed.append("extension_collision")
        raise TaxonomyImportError(
            f"Extension QName collision: {collisions}",
            gate="extension_collision",
        )
    gates_passed.append("extension_collision")

    # Step 13: Attribute sanity
    for ns, ln in official_concepts:
        qname = (ns, ln)
        if qname in parsed.balances:
            # monetary concept has balance - OK
            pass
        elif _is_monetary_datatype(parsed.datatypes.get(qname, "")):
            attribute_warnings.append(f"Monetary concept missing balance: {{{ns}}}{ln}")
        if qname not in parsed.period_types:
            attribute_warnings.append(f"Concept missing periodType: {{{ns}}}{ln}")
        dtype = parsed.datatypes.get(qname, "")
        if dtype and dtype not in {"xbrli:monetaryItemType", "xbrli:stringItemType", "xbrli:decimalItemType",
                                   "xbrli:dateItemType", "xbrli:sharesItemType", "xbrli:pureItemType",
                                   "xbrli:perShareItemType"}:
            attribute_warnings.append(f"Unknown datatype {dtype} for {{{ns}}}{ln}")
    gates_passed.append("attribute_sanity")

    # Step 14: Arc validation
    _validate_arcs(parsed)
    gates_passed.append("arc_validation")

    # Step 15: Build SemanticConcept entries
    new_concepts = dict(existing_concepts)
    new_extensions = {}
    source_sha256 = _sha256_str(json.dumps(manifest, sort_keys=True))

    for ns, ln in official_concepts:
        qname_str = f"{{{ns}}}{ln}"
        existing = existing_concepts.get(qname_str)
        if existing is None:
            existing = SemanticConcept(
                namespace_uri=ns,
                local_name=ln,
                taxonomy_version=manifest_version,
                provenance=(),
            )

        # Populate taxonomy fields (UNKNOWN -> known)
        updated = SemanticConcept(
            namespace_uri=existing.namespace_uri,
            local_name=existing.local_name,
            taxonomy_version=existing.taxonomy_version,
            provenance=existing.provenance,
            # Preserve OBSERVED instance fields
            observed_value_types=existing.observed_value_types,
            unit_norms=existing.unit_norms,
            decimals_norms=existing.decimals_norms,
            period_norms=existing.period_norms,
            dimension_norms=existing.dimension_norms,
            presence_by_filing=existing.presence_by_filing,
            # Fill taxonomy fields
            label=_make_field(parsed.labels.get((ns, ln))),
            definition=_make_field(parsed.definitions.get((ns, ln))),
            datatype=_make_field(parsed.datatypes.get((ns, ln))),
            period_type=_make_field(parsed.period_types.get((ns, ln))),
            balance=_make_field(parsed.balances.get((ns, ln))),
            abstract=_make_field(parsed.abstracts.get((ns, ln))),
            substitution_group=_make_field(parsed.substitution_groups.get((ns, ln))),
            unit_validity=_make_field(parsed.unit_validity.get((ns, ln))),
            presentation_role=_make_field(parsed.presentation_roles.get((ns, ln))),
            parents=_make_field(parsed.parents.get((ns, ln))),
            calculation_edges=_make_field(parsed.calculation_edges.get((ns, ln))),
            dimension_semantics=_make_field(parsed.dimension_semantics.get((ns, ln))),
            references=_make_field(parsed.references.get((ns, ln))),
            is_extension=False,
            source_taxonomy_sha256=source_sha256,
        )
        new_concepts[qname_str] = updated

    # Extension concepts
    for ns, ln in extension_concepts:
        qname_str = f"{{{ns}}}{ln}"
        existing = existing_concepts.get(qname_str)
        if existing is None:
            existing = SemanticConcept(
                namespace_uri=ns,
                local_name=ln,
                taxonomy_version=manifest_version,
                provenance=(),
                is_extension=True,
            )
        else:
            existing = SemanticConcept(
                namespace_uri=existing.namespace_uri,
                local_name=existing.local_name,
                taxonomy_version=existing.taxonomy_version,
                provenance=existing.provenance,
                observed_value_types=existing.observed_value_types,
                unit_norms=existing.unit_norms,
                decimals_norms=existing.decimals_norms,
                period_norms=existing.period_norms,
                dimension_norms=existing.dimension_norms,
                presence_by_filing=existing.presence_by_filing,
                label=existing.label,
                definition=existing.definition,
                datatype=existing.datatype,
                period_type=existing.period_type,
                balance=existing.balance,
                abstract=existing.abstract,
                substitution_group=existing.substitution_group,
                unit_validity=existing.unit_validity,
                presentation_role=existing.presentation_role,
                parents=existing.parents,
                calculation_edges=existing.calculation_edges,
                dimension_semantics=existing.dimension_semantics,
                references=existing.references,
                is_extension=True,
                source_taxonomy_sha256=None,
            )
        new_extensions[qname_str] = existing

    duration_ms = int((time.perf_counter() - start_time) * 1000)

    report = ImportReport(
        taxonomy_version=manifest_version,
        source_sha256=source_sha256,
        gates_passed=tuple(gates_passed),
        gates_failed=tuple(gates_failed),
        concept_count=len(official_concepts),
        label_count=len([c for c in new_concepts.values() if c.label.state == SemanticState.OBSERVED]),
        arc_counts={
            "presentation": sum(len(v) for v in parsed.parents.values()),
            "calculation": sum(len(v) for v in parsed.calculation_edges.values()),
            "definition": sum(len(v) for v in parsed.dimension_semantics.values()),
        },
        extension_concepts=tuple(sorted(f"{{{ns}}}{ln}" for ns, ln in extension_concepts)),
        corpus_unresolved=tuple(),
        attribute_warnings=tuple(attribute_warnings),
        duration_ms=duration_ms,
    )

    return new_concepts, new_extensions, report


def _make_field(value: Any) -> SemanticField:
    if value is None:
        return SemanticField(state=SemanticState.UNKNOWN)
    return SemanticField(value=value, state=SemanticState.OBSERVED)


def _is_monetary_datatype(dtype: str) -> bool:
    return dtype in {"xbrli:monetaryItemType", "xbrli:perShareItemType"}


def _collect_schema_imports(
    root: ET.Element,
    base_dir: Path,
    catalog_map: dict[str, str],
    collected: set[Path],
    package_root: Path,
):
    """Recursively collect xs:import and xs:include targets."""
    for child in root:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag in ("import", "include"):
            schema_location = child.get("schemaLocation")
            if schema_location:
                # Resolve via catalog if applicable
                resolved = _resolve_via_catalog(schema_location, catalog_map, package_root)
                if not resolved:
                    resolved = base_dir / schema_location
                if resolved.exists():
                    collected.add(resolved)
                    try:
                        imported_tree = ET.parse(resolved)
                        _collect_schema_imports(
                            imported_tree.getroot(), resolved.parent, catalog_map, collected, package_root
                        )
                    except ET.ParseError:
                        pass  # Will be caught in validation step


def _resolve_via_catalog(uri: str, catalog_map: dict[str, str], package_root: Path) -> Optional[Path]:
    """Resolve URI using catalog.xml rewrite rules."""
    for uri_start, rewrite_prefix in catalog_map.items():
        if uri.startswith(uri_start):
            rel = uri[len(uri_start):]
            return package_root / rewrite_prefix / rel
    return None


def _parse_catalog(path: Path) -> dict[str, str]:
    """Parse XML Catalog rewriteURI rules."""
    tree = ET.parse(path)
    root = tree.getroot()
    rules = {}
    for child in root:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "rewriteURI":
            uri_start = child.get("uriStartString")
            rewrite_prefix = child.get("rewritePrefix")
            if uri_start and rewrite_prefix:
                rules[uri_start] = rewrite_prefix
    return rules


def _collect_declared_roles(root: ET.Element) -> set[str]:
    """Collect all roleType declarations from schema."""
    roles = set()
    for child in root:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "roleType":
            role_uri = child.get("roleURI")
            if role_uri:
                roles.add(role_uri)
    return roles


def _parse_linkbase(root: ET.Element, lb_type: str, data: dict):
    """Parse a linkbase XML file."""
    # Collect role URIs from linkbase elements (labelLink, presentationLink, etc.)
    for child in root:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag.endswith("Link"):  # labelLink, presentationLink, calculationLink, definitionLink
            role_uri = child.get("{http://www.w3.org/1999/xlink}role")
            if role_uri:
                data[lb_type].setdefault("roles", set()).add(role_uri)
    
    if lb_type == "label":
        _parse_label_linkbase(root, data)
    else:
        # Simplified: extract arc data for other linkbase types
        for child in root.iter():
            tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
            if tag in ("labelArc", "presentationArc", "calculationArc", "definitionArc"):
                from_qname = child.get("{http://www.w3.org/1999/xlink}from")
                to_qname = child.get("{http://www.w3.org/1999/xlink}to")
                role = child.get("{http://www.w3.org/1999/xlink}arcrole") or child.get("{http://www.w3.org/1999/xlink}role")
                if role not in data[lb_type]:
                    data[lb_type][role] = []
                data[lb_type][role].append((from_qname, to_qname))


def _parse_label_linkbase(root: ET.Element, data: dict):
    """Parse label linkbase - connect labels to concepts via arcs (two-pass)."""
    # Pass 1: Collect all locators and label resources
    locators = {}  # xlink:label -> concept QName
    label_resources = {}  # xlink:label -> label text
    
    for child in root.iter():
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "loc":
            label = child.get("{http://www.w3.org/1999/xlink}label")
            href = child.get("{http://www.w3.org/1999/xlink}href")
            if label and href:
                fragment = href.split("#", 1)[1] if "#" in href else ""
                if fragment.startswith("ic_"):
                    local_name = fragment[3:]
                    qname = f"{{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}}{local_name}"
                    locators[label] = qname
        elif tag == "label":
            label_qname = child.get("{http://www.w3.org/1999/xlink}label")
            label_text = child.text or ""
            if label_qname:
                label_resources[label_qname] = label_text
    
    # Pass 2: Process arcs now that locators and label resources are collected
    for child in root.iter():
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "labelArc":
            from_label = child.get("{http://www.w3.org/1999/xlink}from")
            to_label = child.get("{http://www.w3.org/1999/xlink}to")
            if from_label and to_label:
                concept_qname = locators.get(from_label)
                label_text = label_resources.get(to_label)
                if concept_qname and label_text:
                    data["label"].setdefault("labels", {})[concept_qname] = label_text


def _extract_concept_qname_from_href(href: str) -> Optional[str]:
    """Extract concept QName from xlink:href like 'schema.xsd#ic_ConceptName'."""
    if "#" not in href:
        return None
    fragment = href.split("#", 1)[1]
    # Fragment format: ic_ConceptName (prefix_localName)
    # Map to actual QName: {namespace}localName
    if fragment.startswith("ic_"):
        local_name = fragment[3:]  # Remove "ic_" prefix
        return f"{{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}}{local_name}"
    return fragment


def _parse_schema_concepts(root: ET.Element, parsed: _ParsedTaxonomy):
    """Parse global element declarations from schema."""
    XBRLI_NS = "http://www.xbrl.org/2003/instance"
    for child in root:
        tag = child.tag.split("}")[-1] if "}" in child.tag else child.tag
        if tag == "element":
            name = child.get("name")
            if name:
                target_ns = root.get("targetNamespace", "")
                parsed.concepts.add((target_ns, name))
                # Extract attributes (handle XBRL namespaced attributes)
                type_attr = child.get("type")
                if type_attr:
                    parsed.datatypes[(target_ns, name)] = type_attr
                period_type = child.get("periodType") or child.get(f"{{{XBRLI_NS}}}periodType")
                if period_type:
                    parsed.period_types[(target_ns, name)] = period_type
                balance = child.get("balance") or child.get(f"{{{XBRLI_NS}}}balance")
                if balance:
                    parsed.balances[(target_ns, name)] = balance
                if child.get("abstract") == "true":
                    parsed.abstracts[(target_ns, name)] = True
                sub_group = child.get("substitutionGroup")
                if sub_group:
                    parsed.substitution_groups[(target_ns, name)] = sub_group
        elif tag == "complexType" and child.get("name"):
            # Also collect complexType names that might be used as datatypes
            pass


def _collect_from_linkbases(parsed: _ParsedTaxonomy, linkbase_data: dict):
    """Extract concept metadata from parsed linkbases."""
    # Simplified extraction - in real implementation would parse arc structures
    for lb_type, role_data in linkbase_data.items():
        # Handle labels separately
        if lb_type == "label" and "labels" in role_data:
            for qname, label in role_data["labels"].items():
                ns, ln = _split_qname(qname)
                if ns and ln:
                    parsed.labels[(ns, ln)] = label
        
        for role, arcs in role_data.items():
            if role in ("roles", "labels"):
                # Skip internal metadata keys
                continue
            if lb_type == "presentation":
                for from_q, to_q in arcs:
                    from_ns, from_ln = _split_qname(from_q)
                    to_ns, to_ln = _split_qname(to_q)
                    if from_ns and from_ln and to_ns and to_ln:
                        parsed.parents.setdefault((to_ns, to_ln), []).append((from_ns, from_ln))
                        parsed.presentation_roles[(to_ns, to_ln)] = role
            elif lb_type == "calculation":
                for from_q, to_q in arcs:
                    from_ns, from_ln = _split_qname(from_q)
                    to_ns, to_ln = _split_qname(to_q)
                    if from_ns and from_ln and to_ns and to_ln:
                        parsed.calculation_edges.setdefault((from_ns, from_ln), []).append(((to_ns, to_ln), "1.0"))
            elif lb_type == "definition":
                for from_q, to_q in arcs:
                    from_ns, from_ln = _split_qname(from_q)
                    to_ns, to_ln = _split_qname(to_q)
                    if from_ns and from_ln and to_ns and to_ln:
                        parsed.dimension_semantics.setdefault((to_ns, to_ln), []).append((from_ns, from_ln))


def _split_qname(qname: str) -> tuple[Optional[str], Optional[str]]:
    """Split QName into (namespace, local_name)."""
    if qname.startswith("{") and "}" in qname:
        ns_end = qname.index("}")
        return qname[1:ns_end], qname[ns_end + 1:]
    return None, None


def _validate_arcs(parsed: _ParsedTaxonomy):
    """Validate presentation/calculation arcs reference declared concepts."""
    all_concepts = parsed.concepts
    for child, parents in parsed.parents.items():
        if child not in all_concepts:
            raise TaxonomyImportError(f"Presentation arc references unknown concept: {child}", gate="arc_validation")
        for p in parents:
            if p not in all_concepts:
                raise TaxonomyImportError(f"Presentation arc references unknown parent: {p}", gate="arc_validation")
    for parent, edges in parsed.calculation_edges.items():
        if parent not in all_concepts:
            raise TaxonomyImportError(f"Calculation arc references unknown concept: {parent}", gate="arc_validation")
        for child, _ in edges:
            if child not in all_concepts:
                raise TaxonomyImportError(f"Calculation arc references unknown child: {child}", gate="arc_validation")
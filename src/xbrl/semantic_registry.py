"""Phase 3C: Semantic Registry.

Implements the contract from docs/phase3c_taxonomy_contract.md:

- SemanticState: OBSERVED, ABSENT, UNKNOWN, NOT_APPLICABLE
- SemanticField: (value, state) pair — value is None when state != OBSERVED
- SemanticConcept: QName-keyed concept with instance-derived and taxonomy-derived fields
- SemanticRegistry: QName-based lookup, taxonomy import with SHA-256/version verification

Design constraints:
- No QName/local-name → label guessing
- No LLM, no fuzzy matching, no community mappings
- No statement reconstruction, no balance normalization, no financial calculation
- Taxonomy-dependent fields only populated by verified import path
- UNKNOWN is a first-class state with no value slot — guessing is structurally impossible
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from datetime import date
from decimal import Decimal
from enum import Enum
from pathlib import Path
from typing import Any, Optional


class SemanticState(Enum):
    """Semantic state of a concept field."""

    OBSERVED = "OBSERVED"
    ABSENT = "ABSENT"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


@dataclass(frozen=True, slots=True)
class SemanticField:
    """A field with explicit state. Value is None unless state == OBSERVED."""

    value: Optional[Any] = None
    state: SemanticState = SemanticState.UNKNOWN

    def __post_init__(self):
        if self.state == SemanticState.OBSERVED and self.value is None:
            raise ValueError("OBSERVED field must have a value")
        if self.state != SemanticState.OBSERVED and self.value is not None:
            raise ValueError(f"Field with state {self.state} must have value=None")

    def to_dict(self) -> dict:
        return {"value": self.value, "state": self.state.value}


@dataclass(frozen=True, slots=True)
class SemanticConcept:
    """Registry entry keyed by QName (namespace_uri, local_name).

    All taxonomy-dependent fields default to UNKNOWN. Only the verified
    import path may populate them.
    """

    # Identity (always OBSERVED)
    namespace_uri: str
    local_name: str
    taxonomy_version: str

    # Provenance (instance-derived)
    provenance: tuple[str, ...] = field(default_factory=tuple)

    # Instance-derived fields (OBSERVED/ABSENT)
    observed_value_types: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    unit_norms: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    decimals_norms: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    period_norms: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    dimension_norms: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    presence_by_filing: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )

    # Taxonomy-derived fields (UNKNOWN until verified import)
    label: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    definition: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    datatype: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    period_type: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    balance: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    abstract: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    substitution_group: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    unit_validity: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    presentation_role: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    parents: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    calculation_edges: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    dimension_semantics: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )
    references: SemanticField = field(
        default_factory=lambda: SemanticField(state=SemanticState.UNKNOWN)
    )

    # Extension handling
    is_extension: bool = False
    source_taxonomy_sha256: Optional[str] = None

    @property
    def qname(self) -> str:
        return f"{{{self.namespace_uri}}}{self.local_name}"

    def to_dict(self) -> dict:
        """Serialize with explicit state for every field."""
        result = {
            "qname": self.qname,
            "namespace_uri": self.namespace_uri,
            "local_name": self.local_name,
            "taxonomy_version": self.taxonomy_version,
            "provenance": list(self.provenance),
            "is_extension": self.is_extension,
            "source_taxonomy_sha256": self.source_taxonomy_sha256,
        }
        for field_name in self.__dataclass_fields__:
            if field_name in {
                "namespace_uri",
                "local_name",
                "taxonomy_version",
                "provenance",
                "is_extension",
                "source_taxonomy_sha256",
            }:
                continue
            sf = getattr(self, field_name)
            result[field_name] = sf.to_dict()
        return result


class SemanticRegistry:
    """QName-based concept registry with taxonomy import support.

    In taxonomy-less mode, all concepts resolve to SemanticConcept with
    UNKNOWN taxonomy fields. After verified import, taxonomy fields are
    populated for known concepts; extension concepts remain in a separate view.
    """

    def __init__(self, taxonomy_version: str = "none"):
        self._taxonomy_version = taxonomy_version
        self._concepts: dict[str, SemanticConcept] = {}  # key = qname string
        self._extensions: dict[str, SemanticConcept] = {}  # extension concepts by qname
        self._import_report: Optional[dict] = None

    @property
    def taxonomy_version(self) -> str:
        return self._taxonomy_version

    def resolve(self, namespace_uri: str, local_name: str) -> SemanticConcept:
        """Resolve a QName to its SemanticConcept.

        If concept exists in registry, returns it.
        If not, creates a new UNKNOWN concept (not an extension).
        Extension concepts are only created via import_taxonomy().
        """
        qname = f"{{{namespace_uri}}}{local_name}"
        if qname in self._concepts:
            return self._concepts[qname]
        if qname in self._extensions:
            return self._extensions[qname]

        # Create new concept in UNKNOWN state
        concept = SemanticConcept(
            namespace_uri=namespace_uri,
            local_name=local_name,
            taxonomy_version=self._taxonomy_version,
        )
        self._concepts[qname] = concept
        return concept

    def resolve_by_qname(self, qname: str) -> SemanticConcept:
        """Resolve a QName in {namespace}local format."""
        if qname.startswith("{") and "}" in qname:
            ns_end = qname.index("}")
            namespace_uri = qname[1:ns_end]
            local_name = qname[ns_end + 1 :]
        else:
            raise ValueError(f"Invalid QName format: {qname}")
        return self.resolve(namespace_uri, local_name)

    def populate_instance_observations(
        self,
        namespace_uri: str,
        local_name: str,
        *,
        observed_value_types: set[str] | None = None,
        unit_norms: set[str] | None = None,
        decimals_norms: set[str] | None = None,
        period_norms: set[str] | None = None,
        dimension_norms: set[tuple[str, ...]] | None = None,
        presence_by_filing: set[str] | None = None,
        provenance: tuple[str, ...] = (),
    ) -> SemanticConcept:
        """Populate OBSERVED instance-derived fields for a concept.

        This is called from Phase 3A evidence processing. Only instance-derived
        fields are updated; taxonomy fields remain UNKNOWN.
        """
        qname = f"{{{namespace_uri}}}{local_name}"
        existing = self._concepts.get(qname)
        if existing is None:
            existing = SemanticConcept(
                namespace_uri=namespace_uri,
                local_name=local_name,
                taxonomy_version=self._taxonomy_version,
            )
            self._concepts[qname] = existing

        # Merge provenance
        merged_provenance = tuple(
            sorted(set(existing.provenance) | set(provenance))
        )

        # Build updated concept (frozen, so create new)
        updated = SemanticConcept(
            namespace_uri=existing.namespace_uri,
            local_name=existing.local_name,
            taxonomy_version=existing.taxonomy_version,
            provenance=merged_provenance,
            observed_value_types=(
                SemanticField(value=observed_value_types, state=SemanticState.OBSERVED)
                if observed_value_types is not None
                else existing.observed_value_types
            ),
            unit_norms=(
                SemanticField(value=unit_norms, state=SemanticState.OBSERVED)
                if unit_norms is not None
                else existing.unit_norms
            ),
            decimals_norms=(
                SemanticField(value=decimals_norms, state=SemanticState.OBSERVED)
                if decimals_norms is not None
                else existing.decimals_norms
            ),
            period_norms=(
                SemanticField(value=period_norms, state=SemanticState.OBSERVED)
                if period_norms is not None
                else existing.period_norms
            ),
            dimension_norms=(
                SemanticField(value=dimension_norms, state=SemanticState.OBSERVED)
                if dimension_norms is not None
                else existing.dimension_norms
            ),
            presence_by_filing=(
                SemanticField(value=presence_by_filing, state=SemanticState.OBSERVED)
                if presence_by_filing is not None
                else existing.presence_by_filing
            ),
            # Preserve taxonomy fields as-is (UNKNOWN unless import ran)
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
            is_extension=existing.is_extension,
            source_taxonomy_sha256=existing.source_taxonomy_sha256,
        )
        self._concepts[qname] = updated
        return updated

    def import_taxonomy(self, package_root: Path, corpus_qnames: set[tuple[str, str]]) -> "ImportReport":
        """Import a verified taxonomy package.

        Validates manifest, SHA-256, version, schema, linkbases.
        Populates taxonomy fields for known concepts.
        Classifies corpus QNames not in taxonomy as EXTENSION.
        Returns ImportReport; on any failure, raises exception and registry is unchanged.
        """
        from .taxonomy.import_taxonomy import import_taxonomy as _import_taxonomy

        # Delegate to taxonomy module (allows mocking in tests)
        new_concepts, new_extensions, report = _import_taxonomy(
            package_root, corpus_qnames, self._taxonomy_version, self._concepts
        )

        # Atomically update registry on success
        self._concepts = new_concepts
        self._extensions = new_extensions
        self._import_report = report.to_dict()
        self._taxonomy_version = report.taxonomy_version
        return report

    def get_import_report(self) -> Optional[dict]:
        return self._import_report

    def all_concepts(self) -> tuple[SemanticConcept, ...]:
        return tuple(self._concepts.values())

    def all_extensions(self) -> tuple[SemanticConcept, ...]:
        return tuple(self._extensions.values())


@dataclass(frozen=True, slots=True)
class ImportReport:
    """Audit artifact from taxonomy import."""

    taxonomy_version: str
    source_sha256: str
    gates_passed: tuple[str, ...]
    gates_failed: tuple[str, ...]
    concept_count: int
    label_count: int
    arc_counts: dict[str, int]
    extension_concepts: tuple[str, ...]
    corpus_unresolved: tuple[str, ...]
    attribute_warnings: tuple[str, ...]
    duration_ms: int

    def to_dict(self) -> dict:
        return {
            "taxonomy_version": self.taxonomy_version,
            "source_sha256": self.source_sha256,
            "gates_passed": list(self.gates_passed),
            "gates_failed": list(self.gates_failed),
            "concept_count": self.concept_count,
            "label_count": self.label_count,
            "arc_counts": self.arc_counts,
            "extension_concepts": list(self.extension_concepts),
            "corpus_unresolved": list(self.corpus_unresolved),
            "attribute_warnings": list(self.attribute_warnings),
            "duration_ms": self.duration_ms,
        }


def build_registry_from_evidence(
    evidence_rows: list[Any],  # FinancialFactEvidence from Phase 3A
    taxonomy_version: str = "none",
) -> SemanticRegistry:
    """Build a registry from Phase 3A evidence rows.

    Extracts instance-derived norms (unit, decimals, period, dimensions, presence)
    and populates the registry with OBSERVED fields.
    """
    registry = SemanticRegistry(taxonomy_version=taxonomy_version)

    # Group evidence by concept QName
    from collections import defaultdict

    by_qname: dict[str, list[Any]] = defaultdict(list)
    for row in evidence_rows:
        by_qname[row.qname].append(row)

    for qname, rows in by_qname.items():
        # Parse QName
        if qname.startswith("{") and "}" in qname:
            ns_end = qname.index("}")
            namespace_uri = qname[1:ns_end]
            local_name = qname[ns_end + 1 :]
        else:
            continue  # skip malformed

        # Aggregate observed norms
        value_types = set()
        units = set()
        decimals = set()
        periods = set()
        dims = set()
        filings = set()

        for r in rows:
            if r.value_type:
                value_types.add(r.value_type)
            if r.unit_ref:
                units.add(r.unit_ref)
            if r.decimals:
                decimals.add(r.decimals)
            if r.period_type:
                periods.add(r.period_type)
            if r.dimensions:
                dim_key = tuple(
                    (d.dimension_qname, d.member_kind, d.member_qname or "", d.member_value or "", d.container)
                    for d in r.dimensions
                )
                dims.add(dim_key)
            filings.add(r.filing_id)

        registry.populate_instance_observations(
            namespace_uri=namespace_uri,
            local_name=local_name,
            observed_value_types=value_types,
            unit_norms=units,
            decimals_norms=decimals,
            period_norms=periods,
            dimension_norms=dims,
            presence_by_filing=filings,
            provenance=tuple(sorted(filings)),
        )

    return registry
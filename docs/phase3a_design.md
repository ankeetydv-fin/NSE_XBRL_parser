# Phase 3A — Financial Fact Evidence Layer Design

**Date:** 2026-08-16
**Status:** Design only — no production implementation performed.
**Phase 3B/3C/3D:** NOT STARTED.

---

## Executive Summary

Phase 3A transforms Phase 2D `ResolvedFact` representations into a complete,
auditable, machine-readable `FinancialFactEvidence` record. The layer preserves
all original XBRL information and provenance. It does NOT assign financial
meaning, reconstruct statements, or use taxonomy.

**Architectural boundary:** Phase 3A stops at the evidence layer. Semantic
mapping (Phase 3B) and statement reconstruction (Phase 3C/3D) are explicitly
excluded.

---

## 1. FinancialFactEvidence Data Model

### 1.1 Identity Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `evidence_id` | `str` | Yes | `fact_id` | Unique evidence row identifier | Immutable after creation |
| `fact_id` | `str` | Yes | `RawFact.fact_id` | Phase 2C deterministic fact ID | Immutable |
| `filing_id` | `str` | Yes | `FilingMetadata.filing_id` | Phase 2A filing identifier | Immutable |
| `source_ordinal` | `int` | Yes | `RawFact.source_ordinal` | Document-order position | Immutable |

**Collision considerations:** `evidence_id = fact_id` because `fact_id` is
already unique per filing (includes `filing_id`, `concept_qname`, `context_ref`,
`unit_ref`, `decimals`, `raw_value`, `source_ordinal` in its SHA-256 input).
No new ID scheme introduced; no Python `hash()` used.

### 1.2 XBRL Identity Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `qname` | `str` | Yes | `RawFact.concept_qname` | Full QName with namespace | Immutable |
| `namespace_uri` | `str` | Yes | `RawFact.namespace_uri` | Namespace URI | Immutable |
| `local_name` | `str` | Yes | `RawFact.local_name` | Local name portion | Immutable |

### 1.3 Value Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `raw_value` | `str \| None` | Yes | `RawFact.raw_value` | Exact lexical string from XML; `None` if `nil="true"` | Immutable |
| `interpreted_value` | `Decimal \| None` | Yes | `RawFact.interpreted_value` | `Decimal(raw_value) × 10**scale`; `None` for non-numeric or nil | Immutable |
| `decimals` | `str \| None` | Yes | `RawFact.decimals` | Original `decimals` attribute (precision marker) | Immutable |
| `scale` | `str \| None` | Yes | `RawFact.scale` | Original `scale` attribute if present | Immutable |
| `nil` | `bool` | Yes | `RawFact.nil` | `True` if `xsi:nil="true"` | Immutable |
| `value_type` | `str` | Yes | `RawFact.value_type` | `"numeric"`, `"text"`, `"nil"`, or `"unknown"` | Immutable |

**Nil semantics:** If `nil="true"` and element has no text content:
`raw_value = None`, `interpreted_value = None`. If element has text despite
`nil="true"`, preserve that text exactly in `raw_value`.

### 1.4 Context Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `context_ref` | `str \| None` | Yes | `RawFact.context_ref` | Original contextRef attribute | Immutable |
| `context_fingerprint` | `str \| None` | Yes | `RawFact.context_fingerprint` | SHA-256 of canonical context tuple | Immutable |
| `period_type` | `str \| None` | Yes | `ResolvedContext.period_type` | `"instant"`, `"duration"`, `"forever"`, `"unknown"` | Immutable |
| `period_class` | `str \| None` | Yes | `ResolvedContext.period_class` | Phase 2D classification | Immutable |
| `start_date` | `date \| None` | Yes | `ResolvedContext.start_date` | Duration start | Immutable |
| `end_date` | `date \| None` | Yes | `ResolvedContext.end_date` | Duration end | Immutable |
| `instant` | `date \| None` | Yes | `ResolvedContext.instant_date` | Instant date | Immutable |

### 1.5 Entity Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `entity_scheme` | `str \| None` | Yes | `ResolvedContext.entity_scheme` | Entity identifier scheme | Immutable |
| `entity_identifier` | `str \| None` | Yes | `ResolvedContext.entity_identifier` | Entity identifier value | Immutable |

### 1.6 Dimension Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `dimensions` | `tuple[DimensionEvidence, ...]` | Yes | `RawFact.dimensions` | Full dimension list | Immutable |

Each `DimensionEvidence`:

| Sub-field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `dimension_qname` | `str` | Yes | `DimensionMember.dimension_qname` | Axis QName | Immutable |
| `member_kind` | `str` | Yes | `DimensionMember.member_kind` | `"explicit"` or `"typed"` | Immutable |
| `member_qname` | `str \| None` | Yes | `DimensionMember.member_qname` | Member QName (explicit) | Immutable |
| `member_value` | `str \| None` | Yes | `DimensionMember.member_value` | Member value (explicit) | Immutable |
| `raw_typed_value` | `str \| None` | Yes | Element inner XML | Serialized typed member content | Immutable |
| `container` | `str` | Yes | `DimensionMember.container` | `"segment"` or `"scenario"` | Immutable |
| `axis_qname` | `str \| None` | Yes | `DimensionMember.axis_qname` | Axis QName (alternative) | Immutable |

**Typed dimension serialization:** `raw_typed_value` is the exact serialized
inner XML of the typed member element, preserving namespaces and order.
Use `ElementTree.tostring(member, encoding='unicode')` or equivalent.
Do not parse nested XML into synthetic children.

### 1.7 Unit Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `unit_ref` | `str \| None` | Yes | `RawFact.unit_ref` | Original unitRef attribute | Immutable |
| `unit_fingerprint` | `str \| None` | Yes | `RawFact.unit_fingerprint` | SHA-256 of canonical unit tuple | Immutable |
| `unit_measures` | `tuple[str, ...]` | Yes | `Unit.measures` | Simple unit measures | Immutable |
| `unit_numerator` | `tuple[str, ...]` | Yes | `Unit.numerator` | Divide numerator | Immutable |
| `unit_denominator` | `tuple[str, ...]` | Yes | `Unit.denominator` | Divide denominator | Immutable |
| `unit_is_divide` | `bool` | Yes | `Unit.is_divide` | Whether divide unit | Immutable |

### 1.8 Provenance Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `symbol` | `str` | Yes | `FilingMetadata.symbol` | NSE symbol (e.g., "TCS") | Immutable |
| `company_name` | `str` | Yes | `FilingMetadata.company_name` | Company full name | Immutable |
| `period_end` | `date` | Yes | `FilingMetadata.period_end` | Filing period end date | Immutable |
| `basis` | `str` | Yes | `FilingMetadata.basis` | `"consolidated"` or `"standalone"` | Immutable |
| `audit_status` | `str` | Yes | `FilingMetadata.audit_status` | `"audited"` | Immutable |
| `xbrl_url` | `str` | Yes | `FilingMetadata.xbrl_url` | Original XBRL download URL | Immutable |
| `source_xml_sha256` | `str` | Yes | `FactExtractionResult.document_sha256` | SHA-256 of XBRL file | Immutable |
| `source_xml_path` | `str` | Yes | `FactExtractionResult.path` | Local file path | Immutable |

### 1.9 Raw XML Fields

| Field | Type | Required | Source | Meaning | Immutability |
|---|---|---|---|---|---|
| `raw_fact_xml` | `str \| None` | Yes | `RawFact.raw_xml_snippet` | Raw XML snippet of fact element | Immutable |
| `raw_context_xml` | `str \| None` | Yes | `Context.raw_xml_snippet` | Raw XML snippet of context element | Immutable |
| `raw_unit_xml` | `str \| None` | Yes | `Unit.raw_xml_snippet` | Raw XML snippet of unit element | Immutable |

**No disk I/O:** Evidence generation uses snippets already stored on objects.
If any object lacks a snippet, that field is `None` with documented reason.

---

## 2. Decimal Semantics

### 2.1 Interpretation Rules

Given `raw_value` (string), `scale` (string or None), `decimals` (string):

```
if nil == true:
    interpreted_value = None
elif value_type != "numeric":
    interpreted_value = None
else:
    scale_val = int(scale) if scale is not None else 0
    interpreted_value = Decimal(raw_value) * Decimal(10) ** Decimal(scale_val)
```

### 2.2 Decimals vs Scale

- `decimals`: Precision marker (e.g., `"-7"` means values rounded to nearest
  crore). **Not a multiplier.** Phase 2B established NSE specimens contain zero
  `scale` attributes; all scaling is via `decimals` alone.
- `scale`: XBRL 2.1 element attribute for explicit scaling. Not observed in
  NSE specimens. Preserved as-is if present.

### 2.3 JSON Serialization

JSON cannot natively represent `Decimal`. Evidence output encodes
`interpreted_value` as a **string** using `str(Decimal(...))`:

```json
{
  "interpreted_value": "706980000000"
}
```

No JSON number conversion occurs. Raw `raw_value` remains a string.

### 2.4 Type Constraints

- **Zero `float()` in `src/xbrl/`** — enforced by `audit_static.py`
- All numeric interpretation uses `Decimal` exclusively
- Negative lexical values produce negative `Decimal`
- Zero produces `Decimal("0")`

---

## 3. Duplicate Policy

### 3.1 Exact Duplicates

Facts with identical `concept_qname`, `context_ref`, `unit_ref`, `decimals`,
`raw_value`, but different `source_ordinal` remain **separate evidence rows**.

### 3.2 Semantic Duplicates

Facts with same concept and context but different values/units remain
**separate evidence rows** — no deduplication or collapsing.

### 3.3 RPT Template Facts

Related-party transaction templates repeat with different typed members.
Each occurrence remains a **separate evidence row** with unique
`source_ordinal`.

### 3.4 Prohibited Operations

- No `SUM` aggregation
- No `GROUP BY` collapsing
- No deduplication logic
- No merging of facts

`source_ordinal` allows each occurrence to be distinguished.

---

## 4. DescriptionOf Facts

### 4.1 Representation

`DescriptionOf{Concept}` facts remain **raw structural facts** in evidence
output. No inference is made about which concept they describe.

### 4.2 Positional Pairing

If positional pairing metadata exists (same `source_ordinal` range), it is
preserved only as `source_ordinal` metadata on each evidence row. No semantic
resolution occurs.

### 4.3 Prohibited Inferences

- "this describes Revenue"
- "this describes ProfitBeforeTax"
- Any canonical financial meaning

---

## 5. Nil Facts

### 5.1 Behavior

A nil fact remains in evidence output. It is NOT silently discarded.

### 5.2 Value Representation

```python
if nil == True and element has no text:
    raw_value = None
    interpreted_value = None
elif nil == True and element has text:
    raw_value = element.text  # preserve verbatim
    interpreted_value = None
```

### 5.3 Value Type

`value_type = "nil"` for all nil facts.

---

## 6. Dimensions

### 6.1 Explicit Dimensions

Preserved exactly as `DimensionEvidence` with:
- `dimension_qname`: axis QName
- `member_kind`: `"explicit"`
- `member_qname`: member QName
- `member_value`: member value
- `container`: `"segment"` or `"scenario"`

### 6.2 Typed Dimensions

Preserved with additional `raw_typed_value` field containing the exact
serialized inner XML of the typed member element.

### 6.3 Empty Members

Preserved with `member_qname = None`, `member_value = None`.

### 6.4 Nested Typed XML

Preserved verbatim via `raw_typed_value`. Do not flatten into synthetic
children. Preserve namespaces and order.

### 6.5 Container Per Member

Each `DimensionEvidence` includes its own `container` field. A single context
may have dimensions in both `<segment>` and `<scenario>`. The model preserves
this per-dimension container information.

### 6.6 Dimension Ordering

Dimensions are sorted by `(dimension_qname, member_kind, member_qname)` as
established by Phase 2C `make_context_fingerprint`. This ordering is
deterministic and stable.

---

## 7. Provenance Model

### 7.1 Chain of Custody

```
Evidence
   ↓
ResolvedFact (Phase 2D)
   ↓
RawFact (Phase 2C)
   ↓
XML element
   ↓
XBRL file (SHA-256)
   ↓
NSE filing (Phase 2A metadata)
```

### 7.2 Metadata Propagation

A `FilingMetadata` object is supplied to `build_evidence()`:

```python
@dataclass(frozen=True, slots=True)
class FilingMetadata:
    filing_id: str
    symbol: str
    company_name: str
    period_end: date
    basis: str  # "consolidated" or "standalone"
    audit_status: str  # "audited"
    xbrl_url: str
    source_xml_sha256: str
    source_xml_path: str
```

This metadata comes from Phase 2A (or a wrapper) and must be passed
explicitly. It is NOT inferred from XML contents.

### 7.3 Traceability

A reviewer must be able to trace any evidence row back to:
1. The exact `evidence_id`
2. The original `fact_id`
3. The `RawFact` with all fields
4. The XML snippet (`raw_fact_xml`)
5. The XBRL file (`source_xml_sha256`, `source_xml_path`)
6. The NSE filing (`xbrl_url`, `symbol`, `period_end`)

---

## 8. Output Format

### 8.1 JSON (Lossless)

JSON is the primary, lossless representation. All fields serialize directly.
Nested structures (dimensions, units) serialize as JSON objects/arrays.

```json
{
  "evidence_id": "abc123def456",
  "fact_id": "abc123def456",
  "qname": "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}ProfitLossForPeriod",
  "raw_value": "137840000000",
  "interpreted_value": "137840000000",
  "nil": false,
  "dimensions": [
    {
      "dimension_qname": "...",
      "member_kind": "explicit",
      "member_qname": "...",
      "member_value": "...",
      "raw_typed_value": null,
      "container": "segment"
    }
  ]
}
```

### 8.2 CSV (Tabular Projection)

CSV is a tabular projection with deterministic serialization rules:

- `interpreted_value`: string representation of Decimal
- `dimensions`: JSON-encoded string within single cell
- `raw_typed_value`: escaped XML string within dimension JSON
- `unit_measures`, `unit_numerator`, `unit_denominator`: pipe-delimited within cell
- Empty fields: empty string (not `"None"`)

CSV may lose nested structure information but preserves all scalar fields.

### 8.3 Deterministic Serialization

- JSON: sorted keys, no trailing commas, `ensure_ascii=False`
- CSV: header row always included, `quoting=csv.QUOTE_MINIMAL`
- No random UUIDs or timestamps in output

---

## 9. Human-Readable Report

### 9.1 Format

The report shows representative facts with clear XBRL attribution:

```
Evidence Row #42
  XBRL concept: in-capmkt:ProfitLossForPeriod
  Raw value: 137840000000
  Interpreted: 137840000000
  Unit: iso4217:INR
  Period: quarter (2026-01-01 → 2026-03-31)
  Entity: 500510
  Dimensions: none
  Source ordinal: 15
```

### 9.2 Required Disclaimers

- "The displayed facts are XBRL facts, NOT canonical financial statement line items"
- "No semantic mapping has been applied"
- "Concept names are observed local names, not financial labels"

### 9.3 Generation Source

Report is generated from `FinancialFactEvidence` objects, never by ad-hoc
transformation. Same evidence objects feed JSON/CSV/report output.

---

## 10. Extraction Algorithm

### 10.1 Input

```python
def build_evidence(
    resolved: ResolvedExtraction,
    metadata: FilingMetadata,
) -> tuple[FinancialFactEvidence, ...]:
```

### 10.2 Field-by-Field Transformation

For each `ResolvedFact` in `resolved.facts`:

1. **Identity:** `evidence_id = fact.fact_id`
2. **XBRL identity:** Copy `concept_qname`, `namespace_uri`, `local_name`
3. **Value:** Copy `raw_value` (set to `None` if nil), `interpreted_value`,
   `decimals`, `scale`, `nil`, `value_type`
4. **Context:** Copy `context_ref`, `context_fingerprint`. If
   `resolved_context` exists, copy `period_type`, `period_class`,
   `start_date`, `end_date`, `instant_date`, `entity_scheme`,
   `entity_identifier`. Else set to `None`.
5. **Dimensions:** Convert each `DimensionMember` to `DimensionEvidence`,
   including `raw_typed_value` from XML snippet parsing
6. **Unit:** If `resolved_unit` exists, copy `unit_ref`, `unit_fingerprint`,
   `measures`, `numerator`, `denominator`, `is_divide`. Else set to `None`.
7. **Provenance:** Copy all `FilingMetadata` fields
8. **Raw XML:** Copy `raw_fact_xml`, `raw_context_xml`, `raw_unit_xml`

### 10.3 Validation

- `evidence_id` must be non-empty string
- `fact_id` must be non-empty string
- `raw_value` must be `None` only if `nil == True`
- `interpreted_value` must be `None` only if non-numeric or nil
- `source_ordinal` must be non-negative integer
- All provenance fields must be non-empty strings

### 10.4 Error Handling

Raise `EvidenceGenerationError` for:
- Unresolved context (context_ref not in resolved contexts)
- Unresolved unit (unit_ref not in resolved units)
- Missing provenance (required metadata field empty)
- Invalid Decimal interpretation
- Unsupported value type

Do NOT emit partial evidence rows. Fail loudly.

### 10.5 Ordering

Primary sort key: `source_ordinal` (integer).
If output includes multiple filings, sort by `filing_id` first, then
`source_ordinal`. Never rely on `set` or `hash()`.

### 10.6 Evidence ID Generation

```python
evidence_id = fact.fact_id  # already unique per filing
```

No new ID scheme. No Python `hash()`. Deterministic from source identity.

---

## 11. Ordering

### 11.1 Single Filing

Evidence rows sorted by `source_ordinal` (ascending).

### 11.2 Multiple Filings

Evidence rows sorted by `filing_id` (ascending), then `source_ordinal`
(ascending).

### 11.3 Determinism

Ordering never depends on:
- Python `set` ordering
- Dictionary insertion order assumptions
- Python `hash()`
- Runtime environment

Explicit `sorted()` with stable key function.

---

## 12. Evidence ID

### 12.1 Scheme

```python
evidence_id = fact.fact_id
```

`fact_id` is generated by `make_fact_id()` using SHA-256 of:
- `filing_id`
- `concept_qname`
- `context_ref`
- `unit_ref`
- `decimals`
- `scale`
- `sign`
- `raw_value`
- `source_ordinal`

### 12.2 Collision Considerations

SHA-256 truncated to 16 hex characters provides 64 bits of entropy.
Given the input tuple includes `source_ordinal` (unique per document
position), collisions across filings are astronomically unlikely.

### 12.3 Stability

`evidence_id` is stable across runs for the same input document.
No randomness or timestamps involved.

---

## 13. Test Plan

### T01 — All facts preserved

**Purpose:** Verify no facts are lost or added.
**Fixture:** All 5 real specimens.
**Expected:** `len(evidence) == len(resolved.facts)` for each specimen.

### T02 — Fact count equals Phase 2D

**Purpose:** Verify evidence count matches Phase 2D count.
**Fixture:** All 5 real specimens.
**Expected:** `evidence_row_count == Phase 2D resolved_fact_count`.

### T03 — Exact duplicates remain distinct

**Purpose:** Verify facts with same concept/context but different values
remain separate rows.
**Fixture:** `tcs_standalone.xml` (contains repeated RPT templates).
**Expected:** Multiple rows with same `concept_qname` and `context_ref`
but different `source_ordinal`.

### T04 — RPT repetitions remain distinct

**Purpose:** Verify related-party transaction templates are not collapsed.
**Fixture:** `lt_standalone_revision.xml` (770 RPT contexts).
**Expected:** RPT facts remain separate with unique `source_ordinal`.

### T05 — Source ordinal uniqueness

**Purpose:** Verify `source_ordinal` is unique per filing.
**Fixture:** All 5 real specimens.
**Expected:** No duplicate `source_ordinal` within a single filing.

### T06 — Nil facts preserved

**Purpose:** Verify nil facts appear in evidence output.
**Fixture:** Synthetic nil fixture (to be created).
**Expected:** Nil fact row with `nil=True`, `raw_value=None`,
`interpreted_value=None`.

### T07 — Decimal-only values

**Purpose:** Verify no `float` in `interpreted_value`.
**Fixture:** All 5 real specimens.
**Expected:** All `interpreted_value` are `Decimal` or `None`.

### T08 — No float in source

**Purpose:** Verify no `float()` calls in `src/xbrl/`.
**Fixture:** `audit_static.py` static analysis.
**Expected:** Zero `float()` calls detected.

### T09 — Explicit dimensions preserved

**Purpose:** Verify explicit dimension members survive evidence generation.
**Fixture:** `tcs_consolidated.xml` (has `ReportableSegmentsAxis`).
**Expected:** Dimension with `member_kind="explicit"` present.

### T10 — Typed dimensions preserved

**Purpose:** Verify typed dimension members survive evidence generation.
**Fixture:** Synthetic typed dimension fixture.
**Expected:** Dimension with `member_kind="typed"` and `raw_typed_value`
containing XML.

### T11 — Nested typed XML preserved

**Purpose:** Verify nested XML within typed members is preserved verbatim.
**Fixture:** `typed_nested.xml` synthetic fixture.
**Expected:** `raw_typed_value` matches original inner XML exactly.

### T12 — Segment/scenario preserved

**Purpose:** Verify container field matches original segment/scenario.
**Fixture:** `segment_vs_scenario.xml` synthetic fixture.
**Expected:** Each dimension's `container` matches original XML element.

### T13 — Empty dimension member preserved

**Purpose:** Verify empty member text is preserved.
**Fixture:** `empty_member.xml` synthetic fixture.
**Expected:** Dimension with `member_value=""` or `None` preserved.

### T14 — Provenance SHA-256 preserved

**Purpose:** Verify `source_xml_sha256` matches document hash.
**Fixture:** All 5 real specimens.
**Expected:** `evidence.source_xml_sha256 == resolved.document_sha256`.

### T15 — Evidence → RawFact lineage

**Purpose:** Verify evidence fields map back to original `RawFact`.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** For each evidence row, `fact_id` matches corresponding
`RawFact.fact_id`.

### T16 — Evidence → ResolvedContext lineage

**Purpose:** Verify context fields map back to original `ResolvedContext`.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** For each evidence row, `context_fingerprint` matches
corresponding `ResolvedContext.fingerprint`.

### T17 — Deterministic JSON

**Purpose:** Verify JSON output is identical across runs.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** `json.dumps(evidence1) == json.dumps(evidence2)`.

### T18 — Deterministic CSV

**Purpose:** Verify CSV output is identical across runs.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** `csv_output1 == csv_output2`.

### T19 — Deterministic ordering

**Purpose:** Verify evidence rows are sorted by `source_ordinal`.
**Fixture:** All 5 real specimens.
**Expected:** `evidence[i].source_ordinal < evidence[i+1].source_ordinal`.

### T20 — Deterministic evidence IDs

**Purpose:** Verify `evidence_id` is stable across runs.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** Same `evidence_id` for same input across multiple runs.

### T21 — DescriptionOf facts remain raw

**Purpose:** Verify `DescriptionOf*` facts have no financial annotation.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** `DescriptionOfOtherExpenses` appears as raw fact with no
"Revenue" or other financial label attached.

### T22 — No canonical mapping

**Purpose:** Verify no concept renaming in production code.
**Fixture:** Static analysis of `src/xbrl/`.
**Expected:** No assignments like `local_name = "profit_after_tax"`.

### T23 — No statement classification

**Purpose:** Verify no P&L/BS/CF grouping in production code.
**Fixture:** Static analysis of `src/xbrl/`.
**Expected:** No `statement_type` or `section` fields in evidence model.

### T24 — No aggregation

**Purpose:** Verify no `SUM()` or `GROUP BY` in evidence generation.
**Fixture:** Static analysis of `src/xbrl/evidence.py`.
**Expected:** No aggregation functions present.

### T25 — Performance remains linear

**Purpose:** Verify evidence generation is O(n).
**Fixture:** `tcs_standalone.xml` (11,611 facts).
**Expected:** Evidence generation completes in < 5 seconds.

### T26 — Real specimen baseline counts

**Purpose:** Verify evidence counts match Phase 2D for all real specimens.
**Fixture:** All 5 real specimens.
**Expected:**
- `tcs_consolidated.xml`: 432 facts
- `tcs_standalone.xml`: 11,611 facts
- `lt_consolidated.xml`: 501 facts
- `lt_standalone_revision.xml`: 9,737 facts
- `itc_consolidated.xml`: 398 facts

### T27 — TCS standalone volume

**Purpose:** Verify no data loss for largest specimen.
**Fixture:** `tcs_standalone.xml`.
**Expected:** Evidence includes > 11,000 facts; no loss.

### T28 — Performance regression

**Purpose:** Catch O(n²) regressions in evidence generation.
**Fixture:** `tcs_standalone.xml`.
**Expected:** Evidence generation completes in < 5 seconds on reference
machine (same as Phase 2.5 benchmark).

### T29 — JSON Decimal serialization

**Purpose:** Verify `interpreted_value` serializes as string in JSON.
**Fixture:** `tcs_consolidated.xml`.
**Expected:** JSON contains `"interpreted_value": "706980000000"` not
`"interpreted_value": 706980000000`.

### T30 — FilingMetadata propagation

**Purpose:** Verify metadata fields propagate to evidence.
**Fixture:** `tcs_consolidated.xml` with mock `FilingMetadata`.
**Expected:** All provenance fields match input metadata.

---

## 14. Static Audit

### 14.1 Float Ban

```python
# Check for float() calls
for node in ast.walk(tree):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name):
        if node.func.id == 'float':
            issues.append(f'{py_file}:{node.lineno}: float() call')
```

### 14.2 No Canonical Mapping

Static analysis flags:
- Assignments like `local_name = "profit_after_tax"` or `local_name = "pat"`
- String constants matching canonical financial names in production code
- Must not false-positive on `local_name == "Assets"` (observed QName)

### 14.3 No Statement Grouping

Static analysis flags:
- Fields named `statement_type`, `section`, `statement_category`
- Logic that assigns facts to P&L/BS/CF groups
- Must not false-positive on `period_class` (structural, not financial)

### 14.4 No Aggregation

Static analysis flags:
- `sum()`, `SUM()`, `GROUP BY`, `aggregate()`
- Must not false-positive on `len()` (count, not financial aggregation)

### 14.5 No LLM

Static analysis flags:
- Imports of `openai`, `anthropic`, `langchain`, `llama`
- API calls to external LLM services

### 14.6 No Taxonomy Dependency

Static analysis flags:
- Imports of `arelle`, `xbrl`, `taxonomy`
- References to `schemaRef`, `linkbase`, `presentationArc`

### 14.7 Audit Script

`audit_static.py` extended to cover all above checks. Run before each commit.

---

## 15. Performance

### 15.1 Regression Benchmark

```python
import time
start = time.monotonic()
evidence = build_evidence(resolved, metadata)
elapsed = time.monotonic() - start
assert elapsed < 5.0, f"Evidence generation took {elapsed:.1f}s > 5s"
```

### 15.2 Reference Machine

Same machine as Phase 2.5 benchmark (Python 3.11.9, Windows).

### 15.3 Phase 2.5 Achievement

- `tcs_standalone.xml`: 147.4s → 0.82s (180x speedup)
- No repeated XML reads via snippet indexes
- Evidence generation must maintain O(n) after Phase 2 indexing

### 15.4 Expected Performance

- `tcs_consolidated.xml` (432 facts): < 0.1s
- `tcs_standalone.xml` (11,611 facts): < 1s
- Full suite (22,679 facts): < 2s

---

## 16. Failure Policy

### 16.1 Unresolved Context

Raise `EvidenceGenerationError`:
```python
if fact.context_ref and fact.context_ref not in resolved_ctx_map:
    raise EvidenceGenerationError(
        f"Unresolved context: {fact.context_ref} for fact {fact.fact_id}"
    )
```

### 16.2 Unresolved Unit

Raise `EvidenceGenerationError`:
```python
if fact.unit_ref and fact.unit_ref not in resolved_unit_map:
    raise EvidenceGenerationError(
        f"Unresolved unit: {fact.unit_ref} for fact {fact.fact_id}"
    )
```

### 16.3 Missing Provenance

Raise `EvidenceGenerationError`:
```python
if not metadata.filing_id or not metadata.symbol:
    raise EvidenceGenerationError("Missing required provenance metadata")
```

### 16.4 Invalid Decimal

Log warning, set `interpreted_value = None`:
```python
try:
    interpreted_value = Decimal(raw_value) * Decimal(10) ** Decimal(scale_val)
except (InvalidOperation, ValueError):
    interpreted_value = None
    warnings.warn(f"Invalid Decimal for fact {fact.fact_id}: {raw_value}")
```

### 16.5 Unsupported Value Type

Raise `EvidenceGenerationError`:
```python
if fact.value_type not in ("numeric", "text", "nil", "unknown"):
    raise EvidenceGenerationError(
        f"Unsupported value type: {fact.value_type} for fact {fact.fact_id}"
    )
```

### 16.6 Partial Evidence

Do NOT emit partial evidence rows. If any field fails validation, raise
exception immediately. No silent `None` unless field is explicitly optional
and reason is documented.

---

## 17. Architectural Boundary

### 17.1 Phase 3A = Evidence

- Transform `ResolvedFact` → `FinancialFactEvidence`
- Preserve all original information
- No financial meaning assigned
- No statement reconstruction

### 17.2 Phase 3B = Future Semantic Mapping

- Map QNames to financial labels (using taxonomy)
- NOT to be implemented in Phase 3A
- Blocked on 2026 taxonomy publication

### 17.3 Phase 3C/3D = Future Statement Reconstruction

- Group facts into financial statements
- NOT to be implemented in Phase 3A
- Requires Phase 3B semantic mapping

### 17.4 Leakage Prevention

- No `statement_type` field in evidence model
- No `section` or `category` fields
- No `financial_label` or `canonical_name` fields
- Static audit enforces boundary

---

## 18. Implementation Plan

### 18.1 Files to Create

| File | Purpose |
|---|---|
| `src/xbrl/evidence.py` | `FinancialFactEvidence` model, `build_evidence()`, JSON/CSV serialization |
| `tests/test_evidence.py` | Test suite (T01-T30) |
| `docs/phase3a_design.md` | This document (already exists) |

### 18.2 Files to Modify

| File | Purpose |
|---|---|
| `README.md` | Add Phase 3A to architecture diagram |

### 18.3 Existing Architecture Reuse

- `src/xbrl/models.py`: `RawFact`, `Context`, `Unit`, `DimensionMember` — unchanged
- `src/xbrl/resolver.py`: `ResolvedFact`, `ResolvedContext`, `ResolvedExtraction` — unchanged
- `src/xbrl/fact_engine.py`: `extract_document()` — unchanged
- `src/xbrl/loader.py`: `XbrlDocument`, snippet indexes — unchanged
- `src/xbrl/contexts.py`, `src/xbrl/units.py`, `src/xbrl/facts.py` — unchanged

### 18.4 New Dependencies

None. Pure Python stdlib (dataclasses, decimal, json, csv, pathlib, datetime).

### 18.5 Implementation Order

1. Define `FilingMetadata` dataclass
2. Define `DimensionEvidence` dataclass
3. Define `FinancialFactEvidence` dataclass
4. Implement `build_evidence()`
5. Implement JSON serialization
6. Implement CSV serialization
7. Implement human-readable report generator
8. Write test suite (T01-T30)
9. Extend `audit_static.py`
10. Update `README.md`

---

## 19. Approval Gate

### 19.1 Design Completeness

All 19 sections addressed. All 30 test cases specified. All 13 review gaps
incorporated.

### 19.2 Prohibited Items

- No canonical mapping
- No statement reconstruction
- No aggregation
- No LLM
- No taxonomy dependency
- No Arelle dependency
- No float

### 19.3 Readiness

Design is ready for review and approval to proceed with implementation.

---

**PHASE 3A DESIGN STATUS: READY FOR REVIEW**

**No production implementation has been performed.**

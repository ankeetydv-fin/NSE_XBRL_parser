# Phase 2D Technical Design — XBRL Context Semantics and Resolution

**Status:** DESIGN ONLY — no implementation in this document.
**Scope:** Defines exactly what Phase 2D will do before implementation begins.
**No production code change is made by this document.**

---

## 1. Objective

Phase 2D resolves the **context semantics** of every extracted XBRL fact. It answers deterministic, structural questions about each fact:

| Question | Phase 2D answers |
|----------|------------------|
| Which entity does this fact belong to? | Yes — from `entity/scheme` + `entity/identifier` |
| What reporting period does it represent? | Yes — from `period` dates |
| Is the period instant or duration? | Yes — from `period/instant` vs `period/startDate`/`endDate` |
| What is the start date? | Yes — from `period/startDate` |
| What is the end date? | Yes — from `period/endDate` |
| Is this quarter? | Yes — deterministic classification (§3) |
| Is this YTD? | Yes — deterministic classification (§3) |
| Is this full financial year? | Yes — deterministic classification (§3) |
| Is this previous-year comparative? | Yes — deterministic classification (§3) |
| Is this balance-sheet instant? | Yes — instant type, structurally |
| What dimensions apply? | Yes — from `segment`/`scenario` |
| What unit applies? | Yes — via `unitRef` resolution |
| Is the context consolidated or standalone? | Yes — **where structurally available** (§3.3) |
| Is the fact dimensioned or undimensioned? | Yes — from context dimension set |

### 1.1 Explicitly OUT of Phase 2D scope

Phase 2D must **NOT** answer (deferred to later semantic/canonical mapping phases):

- "This is Revenue."
- "This is PAT."
- "This is Total Assets."
- "This belongs to the Balance Sheet."
- "This belongs to the P&L."

### 1.2 Guiding principle

Context resolution is **deterministic, structural, and provenance-preserving**. The original XML context must remain fully recoverable from the resolved output. No LLM inference, no label-driven guesswork, no unofficial taxonomy dependency.

---

## 2. Context Model

### 2.1 Required information per context

Every resolved context is representable by:

| Field | Type | Source |
|-------|------|--------|
| `context_id` | `str` | `xbrli:context/@id` |
| `entity_identifier` | `str | None` | `xbrli:entity/xbrli:identifier` text |
| `entity_scheme` | `str | None` | `xbrli:entity/xbrli:identifier/@scheme` |
| `period_type` | `Literal["instant","duration","forever","unknown"]` | `xbrli:period` children |
| `period_class` | `Literal["fy_end_instant","previous_fy_end_instant","interim_instant","full_financial_year","quarter","ytd","previous_year_comparative","other_duration","other_instant","unknown"]` | §3 classification |
| `start_date` | `date | None` | `xbrli:period/xbrli:startDate` |
| `end_date` | `date | None` | `xbrli:period/xbrli:endDate` |
| `instant_date` | `date | None` | `xbrli:period/xbrli:instant` |
| `dimensions` | `Tuple[DimensionMember, ...]` | `segment`/`scenario` children |
| `scenario_present` | `bool` | whether a `scenario` element exists |
| `context_fingerprint` | `str` (sha256 hex) | canonical serialization (§5) |
| `raw_xml_snippet` | `str | None` | verbatim `<context>` element text |

### 2.2 Current implementation baseline

The Phase 2C generic engine already parses these fields into the frozen `Context` dataclass (`src/xbrl/models.py`) and `parse_contexts` (`src/xbrl/contexts.py`). Phase 2D **extends** this model with period classification and a resolution layer; it does not discard or rewrite the existing parse.

### 2.3 Original context recoverability

`raw_xml_snippet` must be retained on every resolved context so that any resolved fact can be traced back to the exact `<xbrli:context id="...">...</xbrli:context>` source text. The snippet is already extracted in Phase 2C (`_extract_context_snippet`) and must be carried through.

### 2.4 Duplicate context IDs

XBRL forbids duplicate `context/@id` values within one instance. The Phase 2C engine raises `XBRLStructureError` on a genuine count mismatch (stress-20b). Phase 2D assumes the count-validation contract holds; the resolver operates on the validated, keyed context set.

---

## 3. Period Semantics

### 3.1 Instant vs Duration

Deterministic, from the `period` element:

| `xbrli:period` content | `period_type` | Dates |
|------------------------|---------------|-------|
| `<instant>YYYY-MM-DD</instant>` | `instant` | `instant_date` set |
| `<startDate>` + `<endDate>` | `duration` | `start_date`, `end_date` set |
| `<forever/>` | `forever` | none |
| none / malformed | `unknown` | none (flagged, never guessed) |

### 3.1a Instant Classification Decision Tree

For instant contexts, apply the following deterministic decision tree relative to the filing's financial year end (`reporting_period_end`):

```
INSTANT:
1. If instant_date == reporting_period_end:
       fy_end_instant

2. Else if instant_date == previous financial year end (reporting_period_end minus one year):
       previous_fy_end_instant

3. Else if instant_date falls inside the current financial year 
       (reporting_period_end minus 1 year < instant_date < reporting_period_end)
    OR instant_date falls inside the previous financial year:
       interim_instant

4. Else:
        other_instant
```

**FY2026 concrete examples (reporting_period_end = 31-Mar-2026):**

| `instant_date` | Classification | Reason |
|----------------|----------------|--------|
| 31-Mar-2026 | `fy_end_instant` | equals reporting_period_end |
| 31-Mar-2025 | `previous_fy_end_instant` | equals previous FY end |
| 31-Dec-2025 | `interim_instant` | inside current FY (01-Apr-2025 → 31-Mar-2026) |
| 30-Sep-2025 | `interim_instant` | inside current FY |
| 30-Jun-2025 | `interim_instant` | inside current FY |
| 31-Mar-2024 | `other_instant` | outside current and previous FY |

Do **NOT** classify every older 31-Mar date as `previous_fy_end_instant` — only the immediately preceding financial year end.

### 3.1c Fallback Classifications

The following classifications are **structural fallbacks**, not financial meanings:

- **`other_instant`**: An instant date that falls outside both the current financial year (reporting_period_end minus 1 year to reporting_period_end) and the immediately preceding financial year. This includes instants from earlier comparative years, post-filing dates, or any date not matching the decision tree above. It carries **no implication** about the financial statement type (balance sheet, P&L, etc.).
- **`other_duration`**: A duration that matches none of the defined patterns (full financial year, quarter, YTD, previous-year duration). This includes cross-FY spans, mid-year non-quarter ranges, or any duration not aligning to the Indian FY calendar. It carries **no implication** about the reporting period type.

Both fallbacks must be accompanied by an `ambiguity_note` explaining why the classification was not more specific (e.g., "instant_date=2024-03-31; falls outside current and previous FY").

**Grounding:** classification uses actual `instant_date` and the filing's financial-year start/end. It must **never** infer a period from a concept label.

Real evidence (LT FY2026 standalone): `31-Mar-2026` → current FY-end; `31-Dec-2025` → **interim instant** (770 contexts in the LT specimen); `31-Mar-2025` → previous-FY-end. The 31-Dec-2025 contexts must **not** be classified as previous-year comparatives — they are interim balance-sheet instants inside the current financial year.

### 3.1b Forever Context Handling

- `period_type = "forever"` is a valid `period_type` value (see §2.1 table).
- `period_class = "forever"` for forever contexts.
- Must not crash; must preserve the context with all dimensions and entity information.
- Test: `forever_context.xml` (synthetic fixture) must resolve without error and preserve dimensions.

### 3.2 Duration Classification Decision Tree

For duration contexts, apply the following deterministic decision tree:

```
DURATION:
1. If start_date == 01-Apr and end_date == 31-Mar of the following calendar year:
       full_financial_year

2. Else if duration exactly matches one Indian FY quarter:
       Q1: 01-Apr → 30-Jun
       Q2: 01-Jul → 30-Sep
       Q3: 01-Oct → 31-Dec
       Q4: 01-Jan → 31-Mar
       quarter

3. Else if start_date == 01-Apr and end_date < 31-Mar and end_date is a quarter boundary:
       year_to_date

4. Else if duration exactly matches the previous financial year (01-Apr → 31-Mar of prior year):
       previous_year_duration

5. Else:
       other_duration
```

Cross-FY or mid-year non-quarter durations must be `other_duration`. No day-count heuristics.

### 3.2 Duration classification table

| Class | Rule (deterministic) |
|-------|----------------------|
| **Full financial year** | **Calendar alignment:** `start_date` = 01-Apr and `end_date` = 31-Mar of the following calendar year. Example: 01-Apr-2025 → 31-Mar-2026 is one full financial year. Do **not** use a day-count rule (`duration >= 1 year` or `>= 365 days`); 2025-04-01 → 2026-03-31 spans 364 days by date difference yet is exactly one financial year. |
| **Quarter** | Duration of exactly one fiscal quarter aligned to quarter boundaries relative to the Indian FY (01-Apr → 30-Jun, 01-Jul → 30-Sep, 01-Oct → 31-Dec, 01-Jan → 31-Mar) |
| **Year-to-date (YTD)** | `start_date` = 01-Apr and `end_date` = a quarter boundary *after* the first quarter within the same financial year (e.g. 01-Apr → 31-Dec) — duration covers the fiscal year to date but not the full year |
| **Previous-year duration** | Duration exactly matches the previous financial year: 01-Apr → 31-Mar of the prior calendar year |
| **Other duration** | Any duration matching none of the above — classified as `other_duration` with an ambiguity note, never forced |

**Grounding:** classification uses actual `start_date`, `end_date`, the filing's reporting period, and context structure. It must **never** infer a period from a concept label.

### 3.2c Fallback Classification: other_duration

`other_duration` is a **structural fallback**, not a financial meaning. It applies to any duration that matches none of the defined patterns (full financial year, quarter, YTD, previous-year duration). This includes:

- Cross-FY spans (e.g., 01-Jul-2025 → 30-Jun-2026)
- Mid-year non-quarter ranges (e.g., 15-Apr-2025 → 15-Oct-2025)
- Durations with non-standard start/end dates
- Any duration not aligning to the Indian FY calendar

It carries **no implication** about the reporting period type (quarterly, annual, etc.). When `other_duration` is assigned, an `ambiguity_note` must explain why (e.g., "start=2025-04-15, end=2025-10-15; does not align to quarter boundaries").

### 3.3 Consolidated vs Standalone

Where **structurally available** in the instance, record a `basis` hint as a **resolved metadata field** on the context:

- If the instance document itself declares basis information (e.g. document-level metadata, submission metadata, entity entry-point, or a structural indicator), record it deterministically.
- Where no structural indicator exists, record `basis = None` and **do not guess**.
- No concept-name or statement-placement inference is permitted.

The consolidated-vs-standalone distinction for the *filing* is already known from NSE submission metadata (Phase 2A `metadata.json` basis field); Phase 2D associates that filing-level basis with contexts **only where structure supports it**.

The `basis` hint is **metadata only**. It must **not** affect context identity and must **not** be part of the context fingerprint key (§6). Two contexts that differ only in `basis` are the same context for identity and fingerprinting purposes.

### 3.3a Basis Propagation Rules

- Basis **must be supplied explicitly by the caller** (e.g. `basis="consolidated"` or `basis="standalone"` from Phase 2A `metadata.json`).
- Do **NOT** infer basis from:
  - concept names
  - labels
  - dimensions
  - English text
  - statement placement
- Basis must not affect:
  - context identity
  - context fingerprint
- Basis is stored as a resolved metadata field on the resolved context only.
- Test C01 (basis hint propagation) verifies this behavior.

### 3.4 Ambiguity handling

When classification is ambiguous, the resolver must:

1. Record the most specific deterministic classification it can support; and
2. Append an explicit ambiguity note (e.g. `"span=120 days; overlaps quarter and half-year boundaries; classified as other_duration"`).

Never silently choose between two plausible classes without recording the ambiguity.

---

## 4. Dimension Handling

### 4.1 Preservation

For every context, preserve **all** dimension information without collapse:

| Field | Preserved |
|-------|-----------|
| explicit dimensions | yes — `DimensionMember(dimension_qname, member_qname, None)` |
| typed dimensions | yes — `DimensionMember(dimension_qname, None, typed_value)` |
| dimension QName | yes — resolved Clark notation `{uri}local` |
| member QName / value | yes — explicit member QName or typed value |
| dimension ordering | yes — document order preserved in a parallel ordering list; canonical order used only for fingerprinting |
| context fingerprint | yes — §5 |

### 4.2 No collapsing

Different dimensional contexts must remain distinct even when the concept is identical. Example:

```
Revenue, Geography=India        → distinct context
Revenue, Geography=Europe      → distinct context
```

The existing `make_context_fingerprint` already includes the full sorted dimension tuple, so two contexts differing only in member will have different fingerprints. Phase 2D must not weaken this.

### 4.3 Malformed dimensions and current parsing behavior

The design matches the current Phase 2C implementation in `src/xbrl/contexts.py:165-173`:

- An element **with** a `dimension` attribute whose text resolves to an `explicitMember` QName → `DimensionMember(dimension_qname, member_qname, None)`.
- An element **with** a `dimension` attribute that is not an `explicitMember` → treated as a typed dimension; the value lives in the child typed element's text, captured as `typed_value`.
- **An element WITHOUT a `dimension` attribute is currently interpreted as a typed dimension** (`contexts.py:165-173`): `dimension_qname` is inferred from the element tag and `typed_value` from its text. This behavior is **preserved as-is** during Phase 2D — it is not silently changed.
- A dimension element with a missing/unresolvable `dimension` attribute value is recorded as-is (unresolved QName) and flagged, not silently dropped.
- An `explicitMember` with empty text is flagged as malformed.
- A typedMember with no text content is flagged as malformed.

> **Note:** If Phase 2D ever proposes changing the no-`dimension`-attribute behavior, it must be marked as a **deliberate design change requiring implementation review** — it must not happen silently.

### 4.4 Segment vs Scenario Container Preservation

Phase 2D must explicitly preserve the original container for every dimension:

| XBRL container | Recorded as |
|----------------|-------------|
| `<xbrli:entity><xbrli:segment>` | `container = "segment"` |
| `<xbrli:entity><xbrli:scenario>` | `container = "scenario"` |

If dimensions are represented in a union structure, preserve the original source/container for each dimension member.

**Non-collapse rule:** Two otherwise-identical contexts must remain distinguishable if their dimensions occur in different containers.

- Context A: dimension in `segment` → `container = "segment"`
- Context B: same dimension in `scenario` → `container = "scenario"`

These are **different contexts** with different fingerprints (the container is part of the canonical serialization for fingerprinting).

**Test:** `segment_vs_scenario.xml` — same explicit member in segment vs scenario must produce distinct context fingerprints and must not silently collapse.

---

## 5. Dimension Data Model

### 5.1 DimensionMember Fields

Every dimension member is represented as a `DimensionMember` with explicit fields:

| Field | Type | Description |
|-------|------|-------------|
| `dimension_qname` | `str` | Clark notation `{uri}local` of the dimension QName |
| `member_kind` | `Literal["explicit", "typed"]` | Kind of member |
| `member_qname` | `str | None` | Clark notation of explicit member QName (explicit only) |
| `member_value` | `str | None` | Raw typed member value/serialized XML (typed only) |
| `container` | `Literal["segment", "scenario"]` | Original XBRL container (§4.4) |
| `axis_qname` | `str | None` | Clark notation of axis QName if available (from `dimension` attribute) |

For typed dimensions:
- **Preserve raw typed-member XML/content** as `member_value` (string serialization).
- Do not normalize away meaningful nested structure.

Canonical dimension ordering for fingerprinting: deterministic sort by `(dimension_qname, member_kind, member_qname or member_value, container)`. Document order is preserved in a parallel `dimension_order` list.

### 5.2 Preservation

For every context, preserve **all** dimension information without collapse:

| Field | Preserved |
|-------|-----------|
| explicit dimensions | yes — `DimensionMember(..., member_kind="explicit", member_qname=..., member_value=None, container=...)` |
| typed dimensions | yes — `DimensionMember(..., member_kind="typed", member_qname=None, member_value=..., container=...)` |
| dimension QName | yes — resolved Clark notation `{uri}local` |
| member QName / value | yes — explicit member QName or typed value/XML |
| container | yes — `segment` or `scenario` per dimension member |
| dimension ordering | yes — document order preserved in a parallel ordering list; canonical order used only for fingerprinting |
| context fingerprint | yes — §6 |

### 5.3 No collapsing

Different dimensional contexts must remain distinct even when the concept is identical. Example:

```
Revenue, Geography=India        → distinct context
Revenue, Geography=Europe      → distinct context
```

The existing `make_context_fingerprint` already includes the full sorted dimension tuple, so two contexts differing only in member will have different fingerprints. Phase 2D must not weaken this. Container (`segment` vs `scenario`) is now part of the fingerprint key.

### 5.4 Malformed dimensions and current parsing behavior

The design matches the current Phase 2C implementation in `src/xbrl/contexts.py:165-173`:

- An element **with** a `dimension` attribute whose text resolves to an `explicitMember` QName → `DimensionMember(dimension_qname, member_qname, None)`.
- An element **with** a `dimension` attribute that is not an `explicitMember` → treated as a typed dimension; the value lives in the child typed element's text, captured as `typed_value`.
- **An element WITHOUT a `dimension` attribute is currently interpreted as a typed dimension** (`contexts.py:165-173`): `dimension_qname` is inferred from the element tag and `typed_value` from its text. This behavior is **preserved as-is** during Phase 2D — it is not silently changed.
- A dimension element with a missing/unresolvable `dimension` attribute value is recorded as-is (unresolved QName) and flagged, not silently dropped.
- An `explicitMember` with empty text is flagged as malformed.
- A typedMember with no text content is flagged as malformed.

> **Note:** If Phase 2D ever proposes changing the no-`dimension`-attribute behavior, it must be marked as a **deliberate design change requiring implementation review** — it must not happen silently.

### 5.1 Definition

The fingerprint is generated as:

1. **Canonical serialization** — build a canonical tuple of scalars in a fixed order: entity scheme, entity identifier, period type, start date ISO, end date ISO, instant ISO, sorted tuple of `(dimension_qname, member_kind, member_qname_or_value, container)`. **Filing-level basis is intentionally NOT part of the key** (see §3.3 and the Invariants). The `container` field (`segment` or `scenario`) distinguishes contexts with dimensions in different containers.
2. **Stable hash** — `sha256(utf-8(canonical_tuple_string))`, hex-encoded.

**Stability requirement:** the Phase 2D context fingerprint for an unchanged raw context **MUST equal the Phase 2C fingerprint** (`make_context_fingerprint` in `src/xbrl/models.py`). Phase 2D does not extend or alter the canonical key; period classification and basis are stored as separate resolved metadata, never inside the fingerprint.

### 5.2 Distinguishability

The fingerprint must distinguish:

- different entities (scheme + identifier differ)
- different periods (start/end/instant dates differ)
- different instant dates (instant differs)
- different dimensions (axis differs)
- typed-member differences (typed value differs)
- explicit-member differences (member QName differs)
- different containers (`segment` vs `scenario`)

### 5.3 Stability

- **Do not use Python `hash()`** — values are randomized per process (`PYTHONHASHSEED`).
- Use SHA-256 over the canonical serialization (this is exactly the Phase 2C approach in `make_context_fingerprint`).
- Keep the **transparent canonical tuple** (`fingerprint_key`) alongside the hash for auditability.

### 5.4 Validation of the fingerprint

Tests must assert: equal canonical tuples ⇒ equal fingerprint; any single field change ⇒ different fingerprint; two different processes produce the same fingerprint for the same context (determinism); and **Phase 2D fingerprints equal Phase 2C fingerprints for the same unchanged contexts** (stability across phases, using existing Phase 2C contexts).

---

## 6. Unit Semantics

### 6.1 Preservation

Phase 2D preserves and resolves:

| Field | Preserved |
|-------|-----------|
| `unit_id` | yes |
| measure QName(s) | yes — resolved Clark notation |
| numerator / denominator | yes — for divide units |
| original unit structure | yes — `raw_xml_snippet` retained |
| unit fingerprint | yes — existing `make_unit_fingerprint` |

### 6.2 Numeric interpretation stays Decimal

- Numeric interpretation continues to use `decimal.Decimal` exclusively (Phase 2C rule: **zero `float`** in `src/xbrl/`).
- No float introduced for financial values.

### 6.3 No silent unit conversion

Phase 2D must **not** silently convert:

```
INR          INR/share          percentage          pure          shares
```

Each resolves to a distinct unit fingerprint. Any consumer-level comparison must explicitly handle unit compatibility; Phase 2D records units faithfully and never normalizes across unit families without explicit, documented policy.

---

## 7. Fact + Context Relationship

### 7.1 Conceptual graph

```
Raw Fact
   ├── concept (QName, namespace URI, local name)
   ├── lexical value (verbatim)
   ├── decimals / scale / sign (verbatim attributes)
   ├── unit ──────────► Unit (unit_id, measures, numerator/denominator, fingerprint)
   └── context_ref ────► Context
                          ├── entity (scheme + identifier)
                          ├── period (type, start, end, instant)
                          └── dimensions (tuple)
```

### 7.2 Reference, don't duplicate

- `RawFact.context_ref` references the context by ID; `context_fingerprint` caches the resolved fingerprint.
- `RawFact.unit_ref` references the unit by ID; `unit_fingerprint` caches the resolved fingerprint.
- The semantic layer (later phase) must reference the original `RawFact` (by `fact_id`) and must not duplicate fact data.
- Resolution in Phase 2D produces a **context-resolution view keyed by context** plus per-fact resolved references — one source of truth.

---

## 8. Test Specification (before implementation)

Phase 2D tests must be written and pass against real NSE specimens whenever possible, plus synthetic fixtures for malformed cases. **The final test-spec count is 39** (34 core + 5 mandatory checks).

### 8.1 Explicitly Enumerated Test Suite

| Test ID | Test Name | Purpose | Fixture | Expected Result |
|---------|-----------|---------|---------|-----------------|
| T01 | instant context | instant period resolved, `instant_date` correct | real (TCS `OneI`) + synthetic | `period_type=instant`, `instant_date` correct, `period_class=fy_end_instant` |
| T02 | duration context | duration period resolved, start/end correct | real (TCS `FourD`) + synthetic | `period_type=duration`, `start_date`/`end_date` correct, `period_class=full_financial_year` |
| T03 | annual duration | 01-Apr → 31-Mar classified full financial year | real (TCS `FourD`) | `period_class=full_financial_year` |
| T04 | quarterly duration | 01-Jan → 31-Mar classified quarter | real (TCS `OneD`) | `period_class=quarter` (Q4) |
| T05 | YTD duration | 01-Apr → non-year-end classified year_to_date | synthetic + real where present | `period_class=year_to_date` |
| T06 | previous-year duration | prior-year 01-Apr → 31-Mar classified previous_year_duration | synthetic | `period_class=previous_year_duration` |
| T07 | FY-end instant | instant at FY end classified `fy_end_instant` | real (TCS `OneI`) | `period_class=fy_end_instant` |
| T08 | previous-FY-end instant | instant at prior FY end classified `previous_fy_end_instant` | real (TCS `PY_I`) | `period_class=previous_fy_end_instant` |
| T09 | interim instant | instant inside current FY but not FY-end classified `interim_instant` (31-Dec-2025 in LT FY2026) | real (LT `2025-12-31` instants) | `period_class=interim_instant`, NOT `previous_fy_end_instant` |
| T10 | interim instant Q2 | instant 30-Sep-2025 in FY2026 classified `interim_instant` | synthetic | `period_class=interim_instant` |
| T11 | interim instant Q1 | instant 30-Jun-2025 in FY2026 classified `interim_instant` | synthetic | `period_class=interim_instant` |
| T12 | older FY-end instant | 31-Mar-2024 in FY2026 filing classified `other_instant` | synthetic | `period_class=other_instant` |
| T13 | forever context | `<forever/>` period handled without crash | synthetic `forever_context.xml` | `period_type=forever`, `period_class=forever`, dimensions preserved |
| T14 | dimensioned context | explicit-member dims preserved | real (TCS `OneReportable1D`) | dimensions tuple matches, `container=segment` |
| T15 | undimensioned context | empty dims, undimensioned flag | real (TCS `FourD`) | `dimensions=()`, undimensioned flag true |
| T16 | explicit member | `member_qname` resolved, `member_value` None, `member_kind=explicit` | real | `member_kind=explicit`, `member_qname` set |
| T17 | typed member | `member_value` preserved, `member_qname` None, `member_kind=typed` | real (TCS `I_OtherNoncurrentFinancialAssets1`) | `member_kind=typed`, `member_value` preserved |
| T18 | multiple dimensions | all axes preserved, sorted canonical order | synthetic | all axes in canonical order |
| T19 | segment vs scenario non-collapse | same dim in segment vs scenario → distinct fingerprints | synthetic `segment_vs_scenario.xml` | different context fingerprints |
| T20 | same concept / different period | same concept, two periods ⇒ distinct fingerprints | synthetic | fingerprints differ |
| T21 | same concept / different dimension | same concept, two members ⇒ distinct fingerprints | real (segments) | fingerprints differ |
| T22 | same concept / different entity | two entities ⇒ distinct fingerprints | synthetic | fingerprints differ |
| T23 | same context / multiple facts | many facts share one context ref | real | all facts reference same context_id |
| T24 | nil fact context resolution | nil RawFact retains context association | synthetic `nil_fact.xml` | nil fact's context resolved, not dropped |
| T25 | duplicate context IDs | genuine duplicate id ⇒ `XBRLStructureError` | synthetic `dup_context_id.xml` | `XBRLStructureError` raised with context ID |
| T26 | malformed context | malformed `period` ⇒ `unknown`, flagged | synthetic | `period_type=unknown`, ambiguity flag |
| T27 | missing period | no `period` element ⇒ `XBRLStructureError` | synthetic | `XBRLStructureError` with context ID, "period" |
| T28 | missing entity | no `entity/identifier` ⇒ `XBRLStructureError` | synthetic | `XBRLStructureError` with context ID, "entity" |
| T29 | malformed dimension | bad `explicitMember` ⇒ flagged, not dropped; element without `dimension` attribute per §5.4 | synthetic | flagged, not silently dropped |
| T30 | unit mismatch | two unit families ⇒ distinct unit fingerprints | synthetic `same_concept_diff_unit.xml` | three distinct unit fingerprints |
| T31 | empty explicit member | `member == ""` preserved, flagged | synthetic | empty member_qname preserved, flagged |
| T32 | dimension XML ordering | same dimensions different XML order → same canonical fingerprint | synthetic `dim_order_1.xml`, `dim_order_2.xml` | fingerprints equal |
| T33 | typed dimension nested XML | preserve raw inner XML as string | synthetic `typed_nested.xml` | raw XML preserved in `member_value` |
| T34 | scenario with explicit + typed | scenario contains both kinds → both preserved | synthetic `scenario_mixed.xml` | both dimension members present with `container=scenario` |

**Mandatory supplementary checks (automated, not optional):**

| Check ID | Check Name | Description | Fixture | Pass Criteria |
|----------|------------|-------------|---------|---------------|
| C01 | basis hint propagation | caller-supplied `basis` metadata set correctly; must NOT change context identity or fingerprint | real (filing-level basis from NSE `metadata.json`) + synthetic | `basis` metadata present, fingerprint unchanged vs no-basis |
| C02 | cross-phase fingerprint regression | Phase 2D fingerprint == Phase 2C fingerprint for ALL contexts in all 5 real specimens | 5 real specimens (TCS cons, TCS stand, LT stand, LT cons, ITC) | 100% equality, automated |
| C03 | RawFact immutability | after resolution, every RawFact field byte-identical to input | all fixtures | all RawFact fields unchanged |
| C04 | zero-float enforcement | no `float` literals, `float()`, or financial float arithmetic in new `src/xbrl/` files | static check | zero occurrences |
| C05 | context count preservation | resolved_context_count == raw_context_count for all 5 real specimens | 5 real specimens | counts equal, no silent skip/merge/dedup |

> **Count:** 34 core tests (T01–T34) + 5 mandatory checks (C01–C05) = **39 total**.

### 8.2 Test Hygiene

- No `pytest.skip`, `pytest.xfail`, placeholder assertions, or unreachable branches.
- Every classification test asserts the concrete outcome and the ambiguity note when applicable.
- All error tests assert exact exception type (`XBRLStructureError`), message includes context ID and missing component.

---

## 9. Real TCS FY2026 Consolidated Examples

Source: `tests/fixtures/xbrl/tcs_consolidated.xml` (official NSE Reg 33 Ind AS specimen, entity `532540`).

### 9.1 Annual duration

| Field | Value |
|-------|-------|
| context ID | `FourD` |
| entity | `532540` (scheme = SEBI CIN/company code scheme) |
| period | duration, `2025-04-01` → `2026-03-31` |
| dimensions | none (undimensioned) |
| expected classification | `full_financial_year` (01-Apr → 31-Mar, one financial year) |

### 9.2 Quarterly duration

| Field | Value |
|-------|-------|
| context ID | `OneD` |
| entity | `532540` |
| period | duration, `2026-01-01` → `2026-03-31` |
| dimensions | none (undimensioned) |
| expected classification | `quarter` (Q4 FY2026) |

### 9.3 Instant

| Field | Value |
|-------|-------|
| context ID | `OneI` |
| entity | `532540` |
| period | instant, `2026-03-31` |
| dimensions | none (undimensioned) |
| expected classification | `fy_end_instant` (current FY-end, 31-Mar-2026) |

### 9.4 Previous-year comparative instant

| Field | Value |
|-------|-------|
| context ID | `PY_I` |
| entity | `532540` |
| period | instant, `2025-03-31` |
| dimensions | none |
| expected classification | `previous_fy_end_instant` (previous FY-end relative to FY2026 filing) |

### 9.4a Interim instant (LT FY2026 standalone evidence)

Source: `tests/fixtures/xbrl/lt_standalone_revision.xml` (official NSE Reg 33 Ind AS specimen, entity `500510`).

| Field | Value |
|-------|-------|
| context IDs | LT contexts with `instant = 2025-12-31` (770 contexts) |
| entity | `500510` |
| period | instant, `2025-12-31` |
| dimensions | varies (dimensioned and undimensioned variants) |
| expected classification | `interim_instant` — date is **inside** FY2026 (01-Apr-2025 → 31-Mar-2026), not the FY-end, and **not** a previous-year comparative |

### 9.5 Dimensioned context (explicit member)

| Field | Value |
|-------|-------|
| context ID | `OneReportable1D` |
| entity | `532540` |
| period | duration, `2026-01-01` → `2026-03-31` |
| dimensions | `{...}ReportableSegmentsAxis` = explicit member `{...}ReportableSegments1Member` |
| expected classification | `quarter`, dimensioned (segment 1) |

### 9.6 Dimensioned context (typed member)

| Field | Value |
|-------|-------|
| context ID | `I_OtherNoncurrentFinancialAssets1` |
| entity | `532540` |
| period | instant, `2026-03-31` |
| dimensions | `{...}OtherNoncurrentFinancialAssetsAxis` = typed value `OtherNoncurrentFinancialAssetsDomain1` |
| expected classification | `fy_end_instant`, dimensioned (typed domain member) |

### 9.7 Unit examples (from the same specimen)

| unit_id | structure | type |
|---------|-----------|------|
| `INR` | measure `{iso4217}INR` | simple |
| `pure` | measure `{instance}pure` | simple |
| `INRPerShare` | numerator `{iso4217}INR`, denominator `{instance}shares` | divide |

These must resolve to three distinct unit fingerprints; no silent conversion.

> Note: for the examples above, no financial meaning (Revenue / PAT / Assets) is assigned — the examples are purely structural.

---

## 10. Provenance Requirement

Phase 2D must preserve the full chain:

```
NSE source URL (Phase 2A discovery / metadata.json)
   ↓
downloaded XML (data/raw/nse/..., SHA-256 recorded)
   ↓
SHA-256 (document_sha256 on FactExtractionResult)
   ↓
raw XBRL fact (RawFact, raw_xml_snippet, fact_id, source_ordinal)
   ↓
context (Context, raw_xml_snippet, context_id)
   ↓
resolved semantic fact (future phase, references RawFact by fact_id)
```

Every resolved output in Phase 2D must carry enough back-reference (fact_id / context_id / document SHA-256) that a user can trace any number to its source XBRL fact and, from there, to the source URL. Phase 2D itself adds the context-resolution view; it must not sever any link in this chain.

---

## 11. Error Handling Requirements

### 11.1 Missing Entity / Missing Period

Malformed contexts must NOT produce partial Context objects.

- **Missing entity** (no `entity/identifier`): raise `XBRLStructureError` with message including `context_id` and `"entity"`.
- **Missing period** (no `period` element): raise `XBRLStructureError` with message including `context_id` and `"period"`.

These are structural errors — the instance is invalid and must not be silently processed with `None` values.

Tests: T27 (missing period), T28 (missing entity).

### 11.2 Duplicate Context IDs

If multiple context elements have the same XML `id` attribute:

- Raise `XBRLStructureError` with the duplicate `context_id`.
- Do not silently overwrite.
- Do not treat them as separate contexts.

Test: T25 (duplicate context IDs) using existing `dup_context_id.xml` fixture.

---

## 12. Cross-Phase Fingerprint Regression

**Hard requirement:** For ALL FIVE real specimens (TCS consolidated, TCS standalone, LT standalone, LT consolidated, ITC):

```
Phase 2C fingerprint (make_context_fingerprint)
    ==
Phase 2D resolved-context fingerprint
```

for every corresponding context.

This must be an **automated test** (C02). No manual spot-check.

The test iterates all contexts in each specimen, computes both fingerprints, and asserts exact equality. Any mismatch fails the suite.

---

## 13. RawFact Immutability

Phase 2D resolution must not mutate any `RawFact` field.

**Hard test (C03):** After Phase 2D resolution, every `RawFact` field must remain exactly unchanged:

| Field | Must be unchanged |
|-------|-------------------|
| `fact_id` | yes |
| `concept_qname` | yes |
| `concept_local_name` | yes |
| `raw_value` | yes |
| `lexical_value` | yes |
| `decimals` | yes |
| `scale` | yes |
| `sign` | yes |
| `context_ref` | yes |
| `unit_ref` | yes |
| `context_fingerprint` | yes |
| `unit_fingerprint` | yes |
| `source_ordinal` | yes |
| `document_sha256` | yes |
| `nil` state | yes |

If Phase 2D creates wrapper objects, wrappers must reference rather than mutate `RawFact`.

---

## 14. Zero-Float Enforcement

The zero-float check must cover all new Phase 2D source files under `src/xbrl/`.

**Static check (C04):** Verify no:
- `float` literals (e.g. `1.0`, `3.14`)
- `float()` calls
- financial float arithmetic (`+`, `-`, `*`, `/` on `float`)

within any new Phase 2D modules. Only `decimal.Decimal` for financial values.

---

## 15. Context Count Preservation

For all five real specimens:

```
resolved_context_count == raw_context_count
```

No context may be:
- silently skipped
- merged
- deduplicated
- discarded

except where the design explicitly raises a structural error (`XBRLStructureError`).

Test C05 (automated) asserts exact count equality for each specimen.

---

## 16. Architectural Boundaries

### 16.1 PHASE 2D DOES

- context resolution
- period classification
- entity resolution
- dimension preservation
- unit resolution
- fact/context association
- deterministic fingerprints

### 16.2 PHASE 2D DOES NOT

- Revenue mapping
- PAT mapping
- EBITDA calculation
- financial statement reconstruction
- P&L reconstruction
- Balance Sheet reconstruction
- Cash Flow reconstruction
- canonical financial taxonomy
- financial ratios
- LLM extraction
- PDF parsing

### 16.3 Non-goals / constraints

- No new production dependency (Arelle stays non-production; 2026 taxonomy validation remains deferred per `docs/arelle_taxonomy_recovery.md`).
- No `float` in financial interpretation.
- No label-driven period/semantic inference.
- No silent unit conversion.

---

## 17. Phase 2D Invariants

The following invariants hold throughout Phase 2D and are enforced by tests:

- **Phase 2D does not change raw facts.** `RawFact` objects are read and referenced, never mutated or replaced.
- **Phase 2D does not change raw lexical values.** `raw_value`, `decimals`, `scale`, `sign` remain byte-exact.
- **Phase 2D does not change Phase 2C context fingerprints.** The canonical key and hash for an unchanged context are identical to Phase 2C (`make_context_fingerprint`).
- **Basis metadata does not alter context identity.** `basis` is resolved metadata only; it is never part of the fingerprint key and never changes `context_id` or identity.
- **Dimensions are never silently collapsed.** Different dimensional contexts remain distinct (§5.3).
- **Financial meaning is not assigned.** No Revenue/PAT/BS/P&L/CF mapping (§1.1, §16.2).
- **No float is introduced.** Numeric interpretation stays `decimal.Decimal` (§7.2).
- **Provenance remains recoverable.** Every resolved fact traces to its source XBRL fact, context, document SHA-256, and NSE source URL (§10).
- **Context count is preserved.** `resolved_context_count == raw_context_count` for all specimens (§15).
- **Segment vs scenario distinction preserved.** Contexts differing only in container (`segment` vs `scenario`) remain distinct (§4.4).

---

## 18. Phase 2D Implementation Gate

**Implementation is NOT authorized until all items below are CHECKED:**

| Item | Requirement | Document Reference |
|------|-------------|-------------------|
| [ ] | Period decision tree documented (instant + duration) with FY2026 examples | §3.1a, §3.2 |
| [ ] | Segment vs scenario behavior documented (container preservation, non-collapse) | §4.4 |
| [ ] | Complete test list enumerated (34 core + 5 mandatory = 39) with Test ID, name, purpose, fixture, expected result | §8.1 |
| [ ] | Forever context handling documented | §3.1b |
| [ ] | Nil fact handling documented (context resolution, not dropped) | §8.1 T24 |
| [ ] | Explicit/typed DimensionMember model documented (fields, container, axis) | §5.1 |
| [ ] | Missing entity/period → XBRLStructureError with context ID and missing component | §11.1 |
| [ ] | Duplicate context IDs → XBRLStructureError | §11.2 |
| [ ] | Basis propagation documented (explicit caller-supplied, never inferred, never affects fingerprint) | §3.3a |
| [ ] | Cross-phase fingerprint regression specified (automated equality for all 5 specimens) | §12 |
| [ ] | RawFact immutability specified (all fields, wrapper references not mutates) | §13 |
| [ ] | Zero-float requirement specified (static check across new src/xbrl/ files) | §14 |
| [ ] | Context count preservation specified (resolved == raw for all 5 specimens) | §15 |
| [ ] | Additional stress tests specified (empty member, dim ordering, typed nested XML, scenario mixed, malformed entity/period) | §8.1 T31–T34, T27–T28 |

**This document is a design specification only. No implementation has been performed.**
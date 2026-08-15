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

### 3.2 Duration classification

For duration contexts, classify **where deterministically possible**:

| Class | Rule (deterministic) |
|-------|----------------------|
| **Full financial year** | `start_date` = 1 April, `end_date` = 31 March of a later year, span ≥ 1 year, and aligned with the filing's financial-year end |
| **Quarter** | Duration of exactly one fiscal quarter aligned to quarter boundaries (e.g. 01-Jan → 31-Mar, 01-Apr → 30-Jun, 01-Jul → 30-Sep, 01-Oct → 31-Dec) |
| **Year-to-date (YTD)** | `start_date` = 1 April and `end_date` = a non-year-end quarter boundary within the same financial year (e.g. 01-Apr → 30-Jun, 01-Apr → 31-Dec) — duration covers the fiscal year to date |
| **Previous-year comparative** | Dates fall entirely within the *previous* financial year relative to the filing's financial-year end, or the period is otherwise identified as prior-year by date arithmetic |
| **Other duration** | Any duration matching none of the above — classified as `other_duration` with an ambiguity note, never forced |

**Grounding:** classification uses actual `start_date`, `end_date`, the filing's reporting period, and context structure. It must **never** infer a period from a concept label.

### 3.3 Consolidated vs Standalone

Where **structurally available** in the instance, record a `basis` hint on the context:

- If the instance document itself declares basis information (e.g. document-level metadata, submission metadata, entity entry-point, or a structural indicator), record it deterministically.
- Where no structural indicator exists, record `basis = None` and **do not guess**.
- No concept-name or statement-placement inference is permitted.

The consolidated-vs-standalone distinction for the *filing* is already known from NSE submission metadata (Phase 2A `metadata.json` basis field); Phase 2D associates that filing-level basis with contexts **only where structure supports it**.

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

### 4.3 Malformed dimensions

- A dimension element with a missing/unresolvable `dimension` attribute is recorded as-is with a `None`/unresolved QName and flagged, not silently dropped.
- An `explicitMember` with empty text is flagged as malformed.
- A `typedMember` with no text content is flagged as malformed.

---

## 5. Context Fingerprint

### 5.1 Definition

The fingerprint is generated as:

1. **Canonical serialization** — build a canonical tuple of scalars in a fixed order (see §2.1 order): entity scheme, entity identifier, period type, start date ISO, end date ISO, instant ISO, sorted tuple of `(dimension_qname, member_qname, typed_value)`. If a filing-level basis hint is structurally available, append it to the canonical key.
2. **Stable hash** — `sha256(utf-8(canonical_tuple_string))`, hex-encoded.

### 5.2 Distinguishability

The fingerprint must distinguish:

- different entities (scheme + identifier differ)
- different periods (start/end/instant dates differ)
- different instant dates (instant differs)
- different dimensions (axis differs)
- typed-member differences (typed value differs)
- explicit-member differences (member QName differs)

### 5.3 Stability

- **Do not use Python `hash()`** — values are randomized per process (`PYTHONHASHSEED`).
- Use SHA-256 over the canonical serialization (this is exactly the Phase 2C approach in `make_context_fingerprint`).
- Keep the **transparent canonical tuple** (`fingerprint_key`) alongside the hash for auditability.

### 5.4 Validation of the fingerprint

Tests must assert: equal canonical tuples ⇒ equal fingerprint; any single field change ⇒ different fingerprint; two different processes produce the same fingerprint for the same context (determinism).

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

Phase 2D tests must be written and pass against real NSE specimens whenever possible, plus synthetic fixtures for malformed cases.

| Test case | Description | Fixture |
|-----------|-------------|---------|
| instant context | instant period resolved, `instant_date` correct | real (TCS `OneI`) + synthetic |
| duration context | duration period resolved, start/end correct | real (TCS `FourD`) + synthetic |
| annual duration | 01-Apr → 31-Mar classified full financial year | real (TCS `FourD`) |
| quarterly duration | 01-Jan → 31-Mar classified quarter | real (TCS `OneD`) |
| YTD duration | 01-Apr → non-year-end classified YTD | synthetic + real where present |
| previous-year comparative | prior-year dates classified PY | real (TCS `PY_I` instant) + synthetic duration |
| dimensioned context | explicit-member dims preserved | real (TCS `OneReportable1D`) |
| undimensioned context | empty dims, undimensioned flag | real (TCS `FourD`) |
| explicit member | `member_qname` resolved, `typed_value` None | real |
| typed member | `typed_value` preserved, `member_qname` None | real (TCS `I_OtherNoncurrentFinancialAssets1`) |
| multiple dimensions | all axes preserved, sorted canonical order | synthetic |
| same concept / different period | same concept, two periods ⇒ distinct fingerprints | synthetic |
| same concept / different dimension | same concept, two members ⇒ distinct fingerprints | real (segments) |
| same concept / different entity | two entities ⇒ distinct fingerprints | synthetic |
| same context / multiple facts | many facts share one context ref | real |
| duplicate context IDs | genuine duplicate ⇒ `XBRLStructureError` (already covered) | synthetic `dup_context_id.xml` |
| malformed context | malformed `period` ⇒ `unknown`, flagged | synthetic |
| missing period | no `period` ⇒ `unknown`, flagged | synthetic |
| missing entity | no `entity/identifier` ⇒ `entity_identifier=None`, flagged | synthetic |
| malformed dimension | bad `explicitMember` ⇒ flagged, not dropped | synthetic |
| unit mismatch | two unit families ⇒ distinct unit fingerprints | synthetic `same_concept_diff_unit.xml` |

### 8.1 Test hygiene

- No `pytest.skip`, `pytest.xfail`, placeholder assertions, or unreachable branches.
- Every classification test asserts the concrete outcome and the ambiguity note when applicable.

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
| expected classification | `full_financial_year` (1 Apr → 31 Mar, 365 days) |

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
| expected classification | `instant` (balance-sheet date structurally) |

### 9.4 Previous-year comparative instant

| Field | Value |
|-------|-------|
| context ID | `PY_I` |
| entity | `532540` |
| period | instant, `2025-03-31` |
| dimensions | none |
| expected classification | `instant`, previous financial year relative to FY2026 filing |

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
| expected classification | `instant`, dimensioned (typed domain member) |

### 9.7 Unit examples (from the same specimen)

| unit_id | structure | type |
|---------|-----------|------|
| `INR` | measure `{iso4217}INR` | simple |
| `pure` | measure `{instance}pure` | simple |
| `INRPerShare` | numerator `{iso4217}INR`, denominator `{instance}shares` | divide |

These must resolve to three distinct unit fingerprints; no silent conversion.

> Note: for the four examples above, no financial meaning (Revenue / PAT / Assets) is assigned — the examples are purely structural.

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

## 11. Architectural Boundaries

### 11.1 PHASE 2D DOES

- context resolution
- period classification
- entity resolution
- dimension preservation
- unit resolution
- fact/context association
- deterministic fingerprints

### 11.2 PHASE 2D DOES NOT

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

### 11.3 Non-goals / constraints

- No new production dependency (Arelle stays non-production; 2026 taxonomy validation remains deferred per `docs/arelle_taxonomy_recovery.md`).
- No `float` in financial interpretation.
- No label-driven period/semantic inference.
- No silent unit conversion.

---

## 12. Implementation Plan (for when Phase 2D is approved)

1. Extend the context model with resolution fields (classification, basis hint, ambiguity notes) — new module under `src/xbrl/`, e.g. `src/xbrl/resolver.py`.
2. Implement deterministic period classifier (`classify_period`) with the table in §3.2.
3. Implement fingerprint determinism tests (§5.4) and unit resolution tests (§6, §8).
4. Wire resolution into a `resolve(result: FactExtractionResult) -> ResolvedExtraction` view that references `RawFact`/`Context`/`Unit` without duplication.
5. Add synthetic fixtures for every malformed case in §8 and real-specimen tests for every valid case.
6. Full suite must remain green (207 existing tests plus new Phase 2D tests), no skips/xfails.

**This document is a design specification only. No implementation has been performed.**
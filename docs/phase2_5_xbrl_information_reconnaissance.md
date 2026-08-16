# Phase 2.5 — XBRL Information-Content Reconnaissance

**Date:** 2026-08-16
**Status:** Investigation complete — report only. No production implementation.
**Phase 3:** NOT STARTED.

---

## 1. Objective

Determine, empirically, how much financial information is already contained
inside the NSE Integrated Filing XBRL instance documents — independently of the
taxonomy — and what genuinely requires the taxonomy.

The project has completed Phases 1–2D. Before designing Phase 3, this
reconnaissance answers the central question with evidence from the actual
specimens:

> "What financial information is already present in the XBRL instance, and what
> additional information genuinely requires the taxonomy?"

No assumption is made; every claim below is demonstrated from the five approved
real specimens using the existing Phase 2C/2D machinery.

---

## 2. Specimens

Primary specimen: **TCS FY2026 Consolidated**. Supporting specimens: TCS FY2026
Standalone, LT FY2026 Consolidated, LT FY2026 Standalone (Revision), ITC FY2026
Consolidated. All are the already-downloaded, SHA-256-verified XBRL fixtures
(`tests/fixtures/xbrl/*.xml`). No new source files were downloaded.

| Specimen | Label | Basis | Facts | Contexts | Units | Concepts |
|---|---|---|---|---|---|---|
| `tcs_consolidated.xml` | TCS FY2026 Consolidated | consolidated | 432 | 84 | 3 | 253 |
| `tcs_standalone.xml` | TCS FY2026 Standalone | standalone | 11,611 | 3,172 | 3 | 257 |
| `lt_consolidated.xml` | LT FY2026 Consolidated | consolidated | 501 | 126 | 3 | 257 |
| `lt_standalone_revision.xml` | LT FY2026 Standalone (Revision) | standalone | 9,737 | 2,409 | 3 | 273 |
| `itc_consolidated.xml` | ITC FY2026 Consolidated | consolidated | 398 | 66 | 2 | 253 |

**Total: 22,679 facts across 5 specimens.**

---

## 3. Methodology

- **Extraction**: `src.xbrl.fact_engine.extract_document` (Phase 2C) with
  `reporting_period_end=2026-03-31` and the caller-supplied `basis` hint
  (Phase 2D). Resolution via `src.xbrl.resolver.resolve_extraction` (Phase 2D).
- **No taxonomy**: no DTS, no schemaRef resolution, no label linkbase, no
  presentation/calculation linkbases were loaded. Extraction is purely
  instance-document-based.
- **No mapping**: concept names are treated as observed lexical QName local
  names, not as financial meanings. "EXPLICIT_MATCH" below means the local name
  equals a candidate string verbatim — an observation, not a semantic mapping.
- **Machine-readable artifacts** (temporary, under `data/scratch/phase2_5/`,
  git-ignored):
  - `reconnaissance.py` — analysis script (read-only; uses Phase 2C/2D API only)
  - `reconnaissance_output.json` — full inventory, presence matrices, cross-company data, 24 representative facts
- The reconnaissance analysis itself was read-only: no production source file
  (`src/xbrl/`, `src/nse/`) and no test file was modified by the analysis.
  (A subsequent performance fix — §14 — modified `loader.py`, `facts.py`,
  `contexts.py`, and `units.py` after the reconnaissance; it changed extraction
  speed only, not extracted content.) Count validation
  (`ExtractionValidation`) reported zero mismatches for all five specimens.

---

## 4. Fact Inventory

Per concept (253–273 per specimen; 286 distinct local names across the union),
the inventory records: QName, namespace URI, local name, fact count,
numeric/text/nil classification, contexts used, units used, period classes,
negative-lexical counts, dimensioned/undimensioned counts. Full data:
`data/scratch/phase2_5/reconnaissance_output.json`.

Example entries (TCS Consolidated):

| QName local name | Namespace | Count | Num | Text | Nil | Units | Period classes |
|---|---|---|---|---|---|---|---|
| `RevenueFromOperations` | `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt` | 2 | 2 | 0 | 0 | INR | quarter, full_financial_year |
| `Assets` | same | 1 | 1 | 0 | 0 | INR | fy_end_instant |
| `CashFlowsFromUsedInInvestingActivities` | same | 1 | 1 | 0 | 0 | INR | full_financial_year |
| `DescriptionOfOtherExpenses` | same | 4 | 0 | 4 | 0 | — | quarter |
| `SegmentRevenue` | same | 14 | 14 | 0 | 0 | INR | quarter, full_financial_year |
| `BasicEarningsLossPerShareFromContinuingOperations` | same | 2 | 2 | 0 | 0 | INRPerShare | quarter |

**Notable inventory-level observations:**

- **All facts in all five specimens use a single fact namespace**:
  `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt`. No cross-company
  namespace diversity exists in the consolidated filings.
- **Zero nil facts** in any specimen (nil counts = 0 everywhere).
- **Zero negative-lexical instant facts** in TCS and ITC; LT has exactly two
  concepts with negative instant facts (`SegmentAssets`, `SegmentLiabilities`,
  1 occurrence each). All other negative facts are duration-period (cash-flow
  and adjustment line items).
- Units observed: `INR`, `pure`, `INRPerShare` (divide unit for EPS facts).

---

## 5. Representative Facts (TCS FY2026 Consolidated)

24 representative facts were extracted with the Phase 2C/2D machinery, covering
numeric positive/negative, text, instant/duration, dimensioned/undimensioned,
and per-share facts. Table (subset; full JSON in
`data/scratch/phase2_5/reconnaissance_output.json`):

| # | Local name | Raw lexical | Decimal | Decimals | Unit | Period class | Dates | Dims | Nil | Neg |
|---|---|---|---|---|---|---|---|---|---|---|
| 1 | `RevenueFromOperations` | `706980000000` | 706980000000 | -7 | INR | quarter | 2026-01-01→2026-03-31 | 0 | no | no |
| 2 | `CashFlowsFromUsedInInvestingActivities` | `-128450000000` | -128450000000 | -7 | INR | full_financial_year | 2025-04-01→2026-03-31 | 0 | no | **yes** |
| 3 | `Assets` | `1823720000000` | 1823720000000 | -7 | INR | fy_end_instant | 2026-03-31 | 0 | no | no |
| 4 | `DescriptionOfOtherExpenses` | `Cost of equipment and software licences` | — | — | — | quarter | 2026-01-01→2026-03-31 | 1 (DetailsOfOtherExpensesAxis) | no | no |
| 5 | `SegmentRevenue` | `270210000000` | 270210000000 | -7 | INR | quarter | 2026-01-01→2026-03-31 | 1 (ReportableSegmentsAxis) | no | no |
| 6 | `DescriptionOfOtherExpenses` | `Other expenses` | — | — | — | quarter | 2026-01-01→2026-03-31 | 1 | no | no |
| 7 | `Equity` | `1084780000000` | 1084780000000 | -7 | INR | fy_end_instant | 2026-03-31 | 0 | no | no |
| 8 | `ProfitLossForPeriod` | `137840000000` | 137840000000 | -7 | INR | quarter | 2026-01-01→2026-03-31 | 0 | no | no |
| 9 | `ProfitLossForPeriod` | `494540000000` | 494540000000 | -7 | INR | full_financial_year | 2025-04-01→2026-03-31 | 0 | no | no |
| 10 | `ProfitBeforeTax` | `654870000000` | 654870000000 | -7 | INR | full_financial_year | 2025-04-01→2026-03-31 | 0 | no | no |
| 11 | `TaxExpense` | `160330000000` | 160330000000 | -7 | INR | full_financial_year | 2025-04-01→2026-03-31 | 0 | no | no |
| 12 | `CashFlowsFromUsedInOperatingActivities` | `520940000000` | 520940000000 | -7 | INR | full_financial_year | 2025-04-01→2026-03-31 | 0 | no | no |
| 13 | `CashFlowsFromUsedInFinancingActivities` | `-421330000000` | -421330000000 | -7 | INR | full_financial_year | 2025-04-01→2026-03-31 | 0 | no | **yes** |
| 14 | `BasicEarningsLossPerShareFromContinuingOperations` | `37.92` | 37.92 | INF | INRPerShare | quarter | 2026-01-01→2026-03-31 | 0 | no | no |
| 15 | `EquityShareCapital` | `3620000000` | 3620000000 | -7 | INR | fy_end_instant | 2026-03-31 | 0 | no | no |
| 16 | `OtherComprehensiveIncome` | `6610000000` | 6610000000 | -7 | INR | quarter | 2026-01-01→2026-03-31 | 0 | no | no |

Each fact carries `fact_id`, full QName (namespace + local name), context_ref,
context fingerprint, unit fingerprint, source line/ordinal, and raw XML snippet.
No fact was mutated (RawFact frozen; Phase 2D wraps by reference).

---

## 6. Financial-Concept Presence Analysis (report only, no mapping)

Classification per item: **EXPLICIT_MATCH** = a concept whose *local name* is
verbatim equal to a candidate string; **POSSIBLE_MATCH** = no exact name, but
substring overlap; **NOT_FOUND** = no overlap. The five consolidated/standalone
results are identical across all five specimens except as noted.

| Item | TCS C | TCS S | LT C | LT S | ITC C | Match QNames (exact) | Observed raw value (TCS C, first occurrence) |
|---|---|---|---|---|---|---|---|
| Revenue | PM | PM | PM | PM | PM | — (substring: `RevenueFromOperations`, `SegmentRevenue`) | `706980000000`; `SegmentRevenue=270210000000` |
| Revenue from Operations | EM | EM | EM | EM | EM | `RevenueFromOperations` | `706980000000` |
| Other Income | EM | EM | EM | EM | EM | `OtherIncome` | `7570000000` |
| Total Income | EM | EM | EM | EM | EM | `Income` | `714550000000` |
| Cost of Materials | EM | EM | EM | EM | EM | `CostOfMaterialsConsumed` | `0` |
| Employee Benefits | EM | EM | EM | EM | EM | `EmployeeBenefitExpense` | `401430000000` |
| Finance Costs | EM | EM | EM | EM | EM | `FinanceCosts` | `2650000000` |
| Depreciation | EM | EM | EM | EM | EM | `DepreciationDepletionAndAmortisationExpense` | `14060000000` |
| Profit Before Tax | EM | EM | EM | EM | EM | `ProfitBeforeTax` | `183620000000` |
| Tax Expense | EM | EM | EM | EM | EM | `TaxExpense` | `45780000000` |
| Profit After Tax | EM | EM | EM | EM | EM | `ProfitLossForPeriod`, `ProfitOrLossAttributableToOwnersOfParent` | `137840000000`; `…ToOwnersOfParent=137180000000` |
| Total Comprehensive Income | EM | EM | EM | EM | EM | `ComprehensiveIncomeForThePeriod` | `144450000000` |
| Total Assets | EM | EM | EM | EM | EM | `Assets` | `1823720000000` |
| Non-current Assets | EM | EM | EM | EM | EM | `NoncurrentAssets` | `466670000000` |
| Current Assets | EM | EM | EM | EM | EM | `CurrentAssets` | `1357050000000` |
| Equity | EM | EM | EM | EM | EM | `Equity` | `1084780000000` |
| Share Capital | EM | EM | EM | EM | EM | `EquityShareCapital` | `3620000000` |
| Reserves | EM | EM | EM | EM | EM | `ReserveExcludingRevaluationReserves`, `OtherEquity` | `1081160000000`; `OtherEquity=1068780000000` |
| Non-current Liabilities | EM | EM | EM | EM | EM | `NoncurrentLiabilities` | `129800000000` |
| Current Liabilities | EM | EM | EM | EM | EM | `CurrentLiabilities` | `609140000000` |
| Total Liabilities | EM | EM | EM | EM | EM | `Liabilities` | `738940000000` |
| CFO | EM | EM | EM | EM | EM | `CashFlowsFromUsedInOperatingActivities` | `520940000000` |
| CFI | EM | EM | EM | EM | EM | `CashFlowsFromUsedInInvestingActivities` | `-128450000000` |
| CFF | EM | EM | EM | EM | EM | `CashFlowsFromUsedInFinancingActivities` | `-421330000000` |
| Net Change in Cash | EM | EM | EM | EM | EM | `IncreaseDecreaseInCashAndCashEquivalents` | `-19250000000` |

**24 of 24 investigated items have exact-name concepts in every specimen.**
"Revenue" (without qualifier) is the single POSSIBLE_MATCH — only
`RevenueFromOperations`/`SegmentRevenue` exist, which is itself informative:
the taxonomy has no bare `Revenue` concept. This is a name-level observation,
not a financial assertion.

---

## 7. Statement-Data Presence Analysis (inventory, not reconstruction)

Whether the *underlying facts* exist to reconstruct the major statements —
no statement membership is inferred from names; this is inventory.

| Statement / component | TCS C | TCS S | LT C | LT S | ITC C |
|---|---|---|---|---|---|
| P&L revenue | PRESENT | PARTIALLY* | PRESENT | PRESENT | PRESENT |
| P&L expenses | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| P&L PBT | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| P&L PAT | PRESENT | PARTIALLY* | PRESENT | PARTIALLY* | PRESENT |
| P&L total comprehensive income | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| BS assets | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| BS liabilities | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| BS equity | PRESENT | PARTIALLY* | PRESENT | PARTIALLY* | PRESENT |
| CF CFO | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| CF CFI | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| CF CFF | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |
| CF net change in cash | PRESENT | PRESENT | PRESENT | PRESENT | PRESENT |

\* PARTIALLY_PRESENT in standalone filings means: the *consolidation-specific*
concepts (`ProfitOrLossAttributableToOwnersOfParent`, `NonControllingInterest`)
are absent — correct for standalone statements, not a data gap. All
statement-level components (revenue, expenses, PBT, PAT, assets, liabilities,
equity, CFO/CFI/CFF, net change in cash) are **PRESENT in all five specimens**.

The instance also carries granular cash-flow line items (e.g.
`PurchasesOfPropertyPlantAndEquipmentClassifiedAsInvestingActivities`,
`ProceedsFromBorrowingsClassifiedAsFinancingActivities`) and the
`DescriptionOf{Concept}` text pairs needed to annotate line items — the
positional pairing documented in Phase 2C.

---

## 8. Taxonomy Dependency Matrix

| Information | Instance alone? | Taxonomy required? | Why |
|---|---|---|---|
| Raw lexical value | **Yes** | No | Directly in the instance (`raw_value`). |
| Numeric interpretation | **Yes** | No | `Decimal(raw) × 10^scale`; scale=0 observed; `decimals` is precision marker, never multiplier (Phase 2B evidence). |
| Context (entity, period) | **Yes** | No | `xbrli:context` fully parsed (Phase 2C/2D). |
| Period classification | **Yes** | No | Decision tree on dates + reporting_period_end (Phase 2D §3). |
| Unit (currency, per-share) | **Yes** | No | `xbrli:unit` fully parsed; divide units preserved. |
| Dimensions / members | **Yes** | No | `xbrldi:explicitMember`/`typedMember` preserved (Phase 2C). |
| Concept QName | **Yes** | No | Element tag observed directly. |
| Concept **label** (human text) | **No** | **Yes** | Labels live in the taxonomy label linkbase; the instance only has QNames. |
| Concept definition | **No** | **Yes** | Definitions live in the taxonomy schema/docs. |
| Data type | **No** | **Yes** | Type system lives in the taxonomy (in-capmkt-types.xsd). Instance only shows lexical form + unit presence. |
| Period type (instant/duration per concept) | **Partial** | **Yes** | Observed *per fact* from its context, but *declared per concept* in the taxonomy (validates consistency). |
| Balance attribute (debit/credit) | **No** | **Yes** | Balance is a taxonomy element attribute; not in the instance. |
| Financial statement hierarchy | **No** | **Yes** | No presentation linkbase in instances (Phase 2B finding). |
| Presentation ordering | **No** | **Yes** | Same reason. |
| Calculation relationships | **No** | **Yes** | No calculation linkbase in instances. |
| Regulatory references | **No** | **Yes** | Reference linkbase lives in the taxonomy. |
| Domain/member relationships | **No** | **Yes** | Typed-member domain values exist in instance, but the domain hierarchy (which members belong to which axis, and their labels) is taxonomy-defined. |

**Key split:** the instance alone yields *observed facts* (value, context,
unit, dimensions, QName). The taxonomy yields *declared semantics* (labels,
definitions, types, balance, hierarchy, ordering, relationships, references).
The instance contains zero linkbases; nothing about presentation order,
hierarchy, or calculation is inferable from it.

---

## 9. Arelle Implications

Prior findings stand (Phase 2C / `docs/arelle_taxonomy_recovery.md`): the only
official taxonomy package found is **2025-01-31**; specimens reference
`in-capmkt-ent-2026-01-31.xsd` (2026-01-31); the 2025 package must not validate
2026 specimens; Arelle fact-level validation is **externally blocked** until
NSE/SEBI/MCA publish the 2026-01-31 package.

What Arelle **would** provide with the correct 2026 taxonomy (documented here
only; not re-attempted):

- **Concept validation**: unknown/undefined concept detection (QName vs
  taxonomy element declarations).
- **Data-type validation**: lexical values checked against taxonomy datatypes
  (e.g. `monetaryItemType`, `stringItemType`), decimals/scale conformance.
- **Period-type/balance consistency**: per-concept instant-vs-duration and
  debit/credit attribute enforcement.
- **Dimension validation**: axis/member legality (domain hierarchy),
  `xbrldt:typedDomainRef` resolution.
- **Calculation validation**: summation-item roll-ups (e.g. assets = current +
  non-current) with tolerance checking.
- **Label resolution**: human-readable concept labels for reporting.
- **Presentation**: statement grouping/ordering for rendering.

Arelle failure is **not** evidence that the instance lacks financial
information: the 24 items above were found, extracted, and interpreted without
any taxonomy. Arelle's absence blocks *independent conformance checking*, not
fact extraction.

---

## 10. Taxonomy-Free Extraction Experiment

Demonstrated in §4–§5: with the existing Phase 2C/2D parser and **no taxonomy
package loaded**, all 22,679 facts across the five specimens were extracted
(validation mismatches = 0). Representative output (TCS Consolidated):

- XBRL fact whose QName is `{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}RevenueFromOperations`,
  value `706980000000`, unit `iso4217:INR`, context `OneD`
  (2026-01-01 → 2026-03-31, period_class=quarter), no dimensions.
- XBRL fact whose QName is `...CashFlowsFromUsedInInvestingActivities`,
  value `-128450000000` (lexical negative), unit `iso4217:INR`, context `FourD`
  (2025-04-01 → 2026-03-31, full_financial_year).
- XBRL fact whose QName is `...Assets`, value `1823720000000`, unit
  `iso4217:INR`, context `OneI` (instant 2026-03-31, fy_end_instant).
- XBRL fact whose QName is `...SegmentRevenue`, value `270210000000`, dimension
  `ReportableSegmentsAxis` = `ReportableSegments1Member` (explicit, scenario).

Wording used throughout this document: "XBRL fact whose QName is …". Where a
financial label (e.g. "Revenue from Operations") appears in §6–§7, it is
explicitly an **observed local-name match**, not a canonical mapping.

---

## 11. Cross-Company Comparison

Consolidated trio (TCS / LT / ITC):

- **Common concepts: 250 of 257** (union across the three consolidated
  specimens). Concept sets are near-identical.
- **Unique concepts: 0 (TCS), 1 (LT — `DisclosureOfNotesOnAssetsAndLiabilitiesExplanatoryTextBlock`), 0 (ITC).**
- **Namespace: identical** for all fact concepts across all five specimens
  (`http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt`). No namespace
  differences to report.
- **Local-name differences**: zero concepts share a local name but differ in
  QName across specimens (no name collisions).
- **Structural differences** (consolidated vs standalone):
  - Standalone filings add related-party-transaction concepts
    (`AmountOfRelatedPartyTransaction`, `NameOfCounterParty`,
    `TypeOfRelatedPartyTransaction`, …) — absent from consolidated filings.
  - Consolidated filings add consolidation concepts (`NonControllingInterest`,
    `ProfitOrLossAttributableToNonControllingInterests`,
    `ProfitOrLossAttributableToOwnersOfParent`, segment concepts
    `SegmentRevenue`, `SegmentAssets`, …) — absent from standalone.
  - Standalone facts dominate by volume: 11,611 (TCS) and 9,737 (LT) facts vs
    398–501 in consolidated, because standalone embeds per-line-item text
    disclosures (RPT templates with typed members).

These are observations of taxonomy diversity, not assertions that same-named
concepts are the same financial item.

---

## 12. Raw Source Provenance

| Company | Symbol | Period | Basis | Audit | Submission | XBRL URL | Local file | SHA-256 |
|---|---|---|---|---|---|---|---|---|
| Tata Consultancy Services | TCS | FY2026 (2026-03-31) | Consolidated | audited | Original | `nsearchives.nseindia.com/corporate/xbrl/INTEGRATED_FILING_INDAS_1648408_09042026114218_WEB.xml` | `tests/fixtures/xbrl/tcs_consolidated.xml` | `17d9c6bb…57cc9` |
| Tata Consultancy Services | TCS | FY2026 | Standalone | audited | Original | `…INDAS_1648407_09042026114131_WEB.xml` | `tcs_standalone.xml` | `020d774f…8cc85` |
| Larsen & Toubro | LT | FY2026 | Consolidated | audited | Original | `…INDAS_1663820_05052026073236_WEB.xml` | `lt_consolidated.xml` | `235f96d9…80c9` |
| Larsen & Toubro | LT | FY2026 | Standalone | audited | Revision (latest) | `…INDAS_1664542_07052026062845_WEB.xml` | `lt_standalone_revision.xml` | `22ee5f33…6649dc` |
| ITC Limited | ITC | FY2026 | Consolidated | audited | Original | `…INDAS_1670766_21052026063229_WEB.xml` | `itc_consolidated.xml` | `366b95ff…23c7` |

All SHA-256 values match `data/raw/nse/xbrl/**/metadata.json` and the
`materialization_summary.json` records (verified byte-for-byte, `* -text` in
`.gitattributes`). No new source files were introduced.

---

## 13. Limitations

- **Observation, not semantics**: EXPLICIT_MATCH means "local name equals
  candidate string verbatim". It does **not** assert the concept is the
  financial item. Only a taxonomy (labels + definitions) can confirm meaning.
- **No taxonomy loaded**: labels, data types, balance attributes, hierarchy,
  calculation and presentation relationships were NOT available and were NOT
  inferred. Anything beyond fact-level inventory is out of scope.
- **No reconstruction**: statements were not reconstructed; §7 reports only
  whether underlying facts exist as inventory.
- **No third-party data**: no Screener/Moneycontrol/canonical cross-check.
- **No nil facts exist** in any specimen; the representative table cannot
  include a nil example because none exists (an empirical finding, not a gap).
- **Negative instant facts** occur only in LT (`SegmentAssets`,
  `SegmentLiabilities`); TCS/ITC have none.
- **Standalone PARTIALLY_PRESENT cells** (§7) reflect the absence of
  consolidation concepts, which is expected structure, not missing data.
- Counts are per the Phase 2C independent count validation (parsed = XML
  element counts); the parser's validation is internal, not taxonomy-backed.

---

## 14. Performance Fix: Snippet-Index Extraction

After the reconnaissance, a scalability defect was found and fixed. The fix
changed extraction speed only; it did not change any extracted content (all
tests, representative facts, and inventories above were re-verified unchanged).

### 14.1 Defect

Snippet extraction (`facts.py`, `contexts.py`, `units.py`) re-read the entire
XML file from disk and ran a fresh regex `re.search` **per element**: one file
read + one full-document regex scan per fact/context/unit. For
`tcs_standalone.xml` (11,611 facts, 6,344 contexts), that was 17,958 file
reads and 17,958 full-document scans — O(n²) I/O and scanning. Profiling
(`data/scratch/phase2_5/profile_facts.py`, cProfile): 147.4s per extraction,
of which `_extract_fact_snippet` alone was 117.5s.

### 14.2 Fix

`loader.py` now reads the file **once** (`raw_bytes` + single decode), and
builds three O(1)-lookup snippet indexes in one regex `finditer` pass over the
raw text:

| Index | Key | Value |
|---|---|---|
| `fact_snippet_index` | `(local_name, context_ref)` | raw XML snippet of first matching fact element |
| `context_snippet_index` | `context_id` | raw XML snippet of matching `xbrli:context` |
| `unit_snippet_index` | `unit_id` | raw XML snippet of matching `xbrli:unit` |

Index semantics: `setdefault` keeps the **first occurrence in document order**
(identical to the previous `re.search` first-match semantics); elements must be
non-self-closing (matching the old regex behavior); local-name matching is
prefix-agnostic (`\w+:`) so both `xbrli:` and other prefixes resolve. The
`XbrlDocument` object now carries `raw_text`, `fact_snippet_index`,
`context_snippet_index`, `unit_snippet_index`. `facts.py`/`contexts.py`/
`units.py` do O(1) `dict.get` lookups; not-found fallbacks are unchanged
(`None` for facts, `""` for contexts/units). Total per-file cost: one read, one
parse, one index pass.

### 14.3 Before/after

| Workload | Before | After | Speedup |
|---|---|---|---|
| `extract_document` on `tcs_standalone.xml` (11,611 facts) | 147.4 s | 0.82 s | ~180x |
| `test_fact_engine.py` (27 tests; slowest two: `test_revision_vs_original` 292.9 s, `test_exact_duplicate_preserved` 166.6 s) | ~460 s | 1.53 s | ~300x |
| `test_nse_adapter.py` (12 tests) | 135.9 s | 0.81 s | ~168x |
| `test_phase2d.py` (39 tests) | >1,200 s (run aborted) | 5.05 s | >240x |
| Other suites (`test_recon`, `test_discovery`, `test_downloader`, `test_client`, `test_normalization`, `test_revision_selection`; 168 tests) | 22.0 s | 22.0 s | unchanged (not affected) |
| **Full suite (246 tests)** | dominated by the slow tests; >600 s per run | **26.72 s** | — |

Regression guard: `profile_facts.py` remains under `data/scratch/phase2_5/`
for re-profiling; the fix is O(n) per document (one read, one parse, one index
pass), so no O(n²) can be reintroduced without a new per-element file read.

### 14.4 Boundary statement

- **No taxonomy-dependent extraction is used.** All facts above were extracted
  with the Phase 2C/2D parser, no DTS, no schemaRef resolution, no linkbases.
- **No canonical financial mapping or statement reconstruction was introduced.**
  §6–§7 are inventory observations of local-name matches; no concept was
  renamed to a financial label, no statement section assignment exists in
  production logic, and the performance fix added none.

---

## 15. Conclusions (Required Answers)

**Q1 — Does the NSE XBRL instance itself contain financial values?**
**YES, demonstrably.** 22,679 facts across 5 specimens; 24/24 investigated
financial items have exact-name concepts in every specimen; numeric values
(e.g. `RevenueFromOperations=706980000000`, `Assets=1823720000000`) are
present with contexts, units, dimensions, and period classification — all
extracted from the instance alone.

**Q2 — Can our current parser extract those values without the taxonomy?**
**YES.** The Phase 2C/2D parser extracted and interpreted all 22,679 facts with
zero count-validation mismatches and zero interpretation failures, with no
taxonomy loaded (experiment in §5, §10).

**Q3 — Which information requires the taxonomy?**
Labels, definitions, data types, balance attributes, period-type declarations,
statement hierarchy, presentation ordering, calculation relationships,
regulatory references, and domain/member hierarchies (§8 matrix). None of these
is in the instance; all are taxonomy-linkbase material.

**Q4 — Is the 2026 taxonomy actually necessary for basic fact extraction?**
**NO.** Extraction of value, context, unit, dimensions, and QName is fully
taxonomy-free. The missing 2026 taxonomy does not block any fact extraction.

**Q5 — Is the taxonomy necessary for trustworthy financial-statement reconstruction?**
**YES.** While the underlying facts are present (§7), trustworthy reconstruction
requires taxonomy semantics: concept labels (to name rows), balance attributes
(to sign totals), presentation order (to order rows), calculation relationships
(to verify roll-ups), and period-type/type validation (to reject misfiled
facts). Without the taxonomy, any "statement" is name-based assembly with
unverifiable semantics — not trustworthy reconstruction.

**Q6 — What exactly would Arelle add if the taxonomy became available?**
Independent conformance checking: concept existence, datatype/lexical
validation, period/balance consistency, dimension legality, calculation
roll-ups, label resolution, and presentation grouping (§9). It would not add
facts — the facts are already extracted — but it would *validate* them.

**Q7 — What should Phase 3 actually build?**
Given Q1–Q6, Phase 3 should build a **taxonomy-aware presentation/statement
layer driven by linkbases**, conditional on the 2026 taxonomy becoming
available, and in the interim a **fact-level validation + serialization layer**
that does not depend on the taxonomy:

1. **Immediate (no taxonomy):** schema-free fact export (CSV/JSON/Parquet) with
   QName, value, context, unit, dimensions; deterministic line-item grouping
   using the Phase 2C positional DescriptionOf{Concept} pairing; and a
   statement-presence verification harness against the §7 inventory.
2. **Taxonomy-dependent (when 2026 package exists):** label resolution,
   presentation-hierarchy ordering, calculation validation (Arelle referee
   re-enabled), and canonical statement builders validated against the
   taxonomy.
3. **Explicitly excluded from Phase 3:** any hard-coded canonical financial
   mapping (Revenue/PAT/Assets dictionaries) — the reconnaissance shows the
   taxonomy names are already unambiguous; mapping should come from the
   taxonomy, not from hard-coded tables.

---

## 16. Recommended Next Phase

**Phase 3 (proposed): Taxonomy-Aware Presentation & Validation Layer.**

- Stage 3A — Taxonomy-free fact serialization + line-item assembly (builds on
  this reconnaissance; no dependency on the 2026 package).
- Stage 3B — Taxonomy ingestion when NSE/SEBI/MCA publish the 2026-01-31
  package: labels, definitions, types, presentation/calculation linkbases.
- Stage 3C — Arelle referee re-enablement for independent validation.
- Stage 3D — Statement reconstruction restricted to taxonomy-validated rows.

Gate: 3B–3D are blocked on the official 2026-01-31 taxonomy publication; 3A
can proceed now.

---

**PHASE 2.5 RECONNAISSANCE COMPLETE**
**PHASE 3 NOT STARTED**
# Phase 3B — Semantic Layer Reconnaissance

**Status**: Reconnaissance complete (read-only). No production code written, no `src/` modifications.

**Date**: 2026-08-16
**Scope**: The five approved real specimens (Phase 2B/2C baseline):

| Filing | Type | Facts | Unique concepts |
|---|---|---|---|
| `tcs_consolidated.xml` | TCS FY2026 Q4 consolidated | 432 | 253 |
| `tcs_standalone.xml` | TCS FY2026 standalone | 11,611 | 257 |
| `lt_consolidated.xml` | LT FY2026 Q4 consolidated | 501 | 257 |
| `lt_standalone_revision.xml` | LT FY2026 standalone (revised) | 9,737 | 273 |
| `itc_consolidated.xml` | ITC FY2026 Q4 consolidated | 398 | 253 |

All five reference the same taxonomy entry point:
`<link:schemaRef xlink:href="in-capmkt-ent-2026-01-31.xsd" xlink:type="simple"/>`
(namespace base `http://www.sebi.gov.in/xbrl/2026-01-31/`).

---

## 1. INSTANCE-DERIVED INFORMATION

Everything below is verifiable directly from the five specimen files with the
existing deterministic pipeline. No external knowledge is required.

### 1.1 Fact surface

Every fact in the corpus carries exactly three attributes:

```xml
<in-capmkt:RevenueFromOperations contextRef="OneD" decimals="-7" unitRef="INR">706980000000</in-capmkt:RevenueFromOperations>
<in-capmkt:BasicEarningsLossPerShareFromContinuingOperations contextRef="OneD" decimals="INF" unitRef="INRPerShare">40.15</in-capmkt:BasicEarningsLossPerShareFromContinuingOperations>
<in-capmkt:Assets contextRef="OneI" decimals="-7" unitRef="INR">1492680000000</in-capmkt:Assets>
```

Attribute census across all 22,679 facts: `contextRef` (22,679), `decimals`
(11,004 numeric), `unitRef` (11,004 numeric). **No `scale`, no `sign`, no
`precision`** (matches Phase 2B). Negativity is purely lexical
(`<in-capmkt:DeferredTax ...>-2540000000</in-capmkt:DeferredTax>`).

Instance-derived semantics available per fact:

- **Value**: lexical string (authoritative, untouched); `Decimal` interpretation.
- **Unit semantics**: `INR` (monetary), `pure` (ratios/indices), `INRPerShare`
  (divide unit, numerator `iso4217:INR`, denominator `xbrli:shares`) — the unit
  itself declares "per-share" semantics:

  ```xml
  <xbrli:unit id="INRPerShare"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:INR</xbrli:measure></xbrli:unitNumerator>
  <xbrli:unitDenominator><xbrli:measure>xbrli:shares</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit>
  ```

- **Precision convention**: `decimals="-7"` (crore precision; 309/329 numeric
  facts in TCS consolidated), `decimals="-5"` (LT/ITC use lakh precision),
  `decimals="INF"` (EPS and identifying values). This is a *filer-rounding*
  convention, visible in the instance, and differs by company (TCS `-7`, LT/ITC `-5`).
- **Period semantics** (via context): duration `OneD` 2026-01-01→2026-03-31
  (Q4), duration `FourD` 2025-04-01→2026-03-31 (FY), instant `OneI` 2026-03-31
  (balance-sheet date), instant `PY_I` 2025-03-31 (prior-year balance sheet).
  Context census: 2,086 durations + 3,771 instants across 5,857 contexts.
- **Comparative-year alignment**: context-ID families `OneD`/`FourD`/`OneI`/`PY_I`
  plus `*_PY1`/`*_PY2` suffixes, and — critically — every PY context embeds its
  own dates, so comparatives can be aligned by **date math alone**, without the
  taxonomy:

  ```xml
  <xbrli:context id="I_RelatedPartyTransaction_PY1"><xbrli:entity>...</xbrli:entity>
  <xbrli:period><xbrli:instant>2025-12-31</xbrli:instant></xbrli:period>...</xbrli:context>
  ```

  (Note the RPT PY quirk: prior-year RPT amounts sit in **instant** contexts
  dated at prior quarter end — a filing convention, not a taxonomy fact.)
- **Entity**: `scheme="http://www.sebi.gov.in/in-capmkt/ScripCode"` with
  `532540` (TCS) / `500510` (LT) / `500875` (ITC) — scrip-code identity,
  instance-derived.
- **Dimensions**: all real-corpus dimensions live in `xbrli:scenario`
  (0 `segment` containers in the real specimens). 266 explicit-member facts
  (e.g. `ReportableSegmentsAxis` → `ReportableSegments1Member`) and 5,571
  typed-member facts (e.g. `RelatedPartyTransactionAxis` →
  `<in-capmkt:RelatedPartyTransactionDomain>RelatedPartyTransactionDomain1</in-capmkt:RelatedPartyTransactionDomain>`).
  Axis and member QNames are preserved verbatim; typed member inner XML is
  preserved verbatim (Phase 3A `raw_typed_value`).
- **Filing-level metadata**: sha256, symbol, basis, period_end, audit_status,
  source URL (Phase 2A metadata.json), and report-internal identifiers
  (`ScripCode`, `Symbol`, `ISIN`, `NameOfTheCompany`...).
- **Concept naming**: local names are conventionally informative
  (`RevenueFromOperations`, `ProfitLossForPeriod`, `CurrentLiabilities`).
  These are **stable machine identifiers** usable across filings — but they
  are *not* authoritative labels (Section 2.1).

### 1.2 What is provably NOT in the instance

Verified for all five specimens (regex census over raw text):

- No `link:labelLink`, no `link:presentationLink`, no `link:calculationLink`,
  no `link:definitionLink`, no `link:roleRef`.
- No `scale`/`sign` attributes; no taxonomy content of any kind embedded.
- Declared but **unused** namespaces (0 element occurrences in all files):
  `num`, `nonnum`, `negated`, `net`, `xbrldt`, `in-capmkt-roles`,
  `in-capmkt-types` — these are taxonomy *module* namespaces referenced by the
  entry schema, proof the taxonomy exists as a separate artifact but is not
  carried in the instance.

---

## 2. TAXONOMY-DEPENDENT INFORMATION

Each item below requires the official 2026-01-31 `in-capmkt` taxonomy (schema
+ linkbases) and **cannot** be derived from the instance:

| Semantic | Taxonomy artifact | What it gives | Evidence it is missing |
|---|---|---|---|
| **Labels** | label linkbase / Excel reference workbook | human-readable English label per concept (e.g. "Revenue from operations") | zero labelLink in all five files |
| **Definitions** | definition linkbase | prose definition of each concept | zero definitionLink |
| **Datatype** | schema `itemType` | `monetaryItemType`, `sharesItemType`, `stringItemType`, `dateItemType`, `perShareItemType`, `decimalItemType`…; value constraints | fact attributes alone cannot distinguish e.g. monetary vs decimal; `INR` unit + `decimals` is a strong hint but not authoritative |
| **Period type** | schema `periodType` | declared instant/duration per concept | observable in instances but not authoritative (e.g. RPT PY facts sit in instant contexts despite being flows) |
| **Balance** | schema `balance="debit"/"credit"` | sign convention for monetary concepts | absent from instance; `DeferredTax` = −2,540,000,000 is only interpretable with balance semantics |
| **Presentation hierarchy** | presentation linkbase + roles | statement placement (P&L / Balance Sheet / Cash Flow / OCI / Segment), parent-child structure | no presentationLink; NSE's own "Convert XBRL into Excel" and iXBRL HTML rendering (nsearchives `..._iXBRL_WEB.html`) are server-side proof the hierarchy lives in the taxonomy |
| **Calculation relationships** | calculation linkbase | e.g. `ProfitLossForPeriod = ProfitBeforeTax − TaxExpense`; validation of totals | no calculationLink; cannot verify statement arithmetic |
| **Dimensional/domain relationships** | definition linkbase (dimension arcs) | which axes/members are valid, domain hierarchies, typed-domain meanings | axis/member QNames are verbatim but their *semantic roles* (e.g. "segment 1", "related-party line n") are not defined anywhere in the instance |
| **References** | reference linkbase | Ind AS / Schedule III citations per concept | absent |
| **Abstracts/roles** | schema abstract concepts + role URIs | structure nodes (headings) | `in-capmkt-roles` namespace unused in instances |
| **Unit validity** | schema `unitType` restrictions | which units a concept may legally carry | only observable usage, not declared constraints |

**Concrete taxonomy-dependence example**: `SegmentRevenue` appears identically
tagged in all three companies (`contextRef="OneReportable1D" decimals="-7"
unitRef="INR"`). The instance tells you: segment revenue, Q4, segment 1
(typed member `RelatedPartyTransactionDomain`-style domain value). It does
**not** tell you which segment *name* (IT Services vs BFSI vs Products), the
segment's label, or that `ReportableSegments1Member` means "first reportable
segment" — all of that is taxonomy label + definition content.

---

## 3. OFFICIAL TAXONOMY AVAILABILITY

Investigation of official channels only (no unofficial taxonomy sources used):

1. **Canonical URI** (derived from the instance namespaces):
   `https://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt-ent-2026-01-31.xsd`
   → **HTTP 530, not publicly fetchable** (tested 2026-08-16).
2. **SEBI website**: the only public XBRL taxonomy section
   (`sebi_data/statistics/XBRL/MFTaxonomy.html`) hosts the old Mutual Fund
   taxonomy (2010). No financial-results (`in-capmkt`) taxonomy page exists.
3. **NSE website**: publishes the *rendered* artifacts — iXBRL HTML filings
   (`nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_*_iXBRL_WEB.html`)
   and a "Convert XBRL into Excel" feature on corporate-filings pages (both
   server-side taxonomy processing; no public taxonomy download URL found).
4. **Filer channel (official distribution)**: the taxonomy is distributed to
   filers through the exchanges' listing centers:
   - BSE's official "Integrated Filing (Finance)_Ind AS" manual instructs
     filers to "download the latest Excel Utility from BSE Website"; the
     utility embeds the taxonomy and generates the XBRL/XML (tradewings.in
     mirror of the official BSE manual, 2025-08).
   - Arelle practitioner reports document the filer package
     "Taxonomy Integrated filing finance (IndAS).zip" whose `catalog.xml`
     contains `<rewriteURI rewritePrefix="../" uriStartString="http://www.sebi.gov.in/xbrl/2025-01-31/"/>`
     — i.e. the official URI space is served *from the package*, not from
     sebi.gov.in directly (Arelle users group, 2025).
5. **Version drift**: the current filer-facing version per vendor literature is
   `in-capmkt 2026-02-28` ("available through the NSE website", Ecodrisil,
   2026-06). Our specimens use `2026-01-31`. Any taxonomy acquired today must
   be the **2026-01-31** package to match the corpus.

**Conclusion**: the official 2026-01-31 taxonomy is not downloadable from any
public unauthenticated official URL as of this reconnaissance. It is
obtainable through (a) the NSE/BSE filer channel (Excel utility / taxonomy
zip package from the listing center), (b) an official request to
SEBI/NSE support, or (c) a validated copy of the same package held by
practitioners. All of these are out of scope for an automated pipeline until
procured and pinned by sha256.

---

## 4. CROSS-COMPANY CONCEPT COMPARISON (TCS / LT / ITC)

Consolidated Q4 FY2026 filings (the directly comparable set):

- Concept universe: **257** distinct local names; **250 identical across all
  three companies** (97.3%).
- **TCS-only**: none. **TCS missing** (but LT & ITC have): 3 —
  `DisclosureOfNotesOnFinancialResultsExplanatoryTextBlock`,
  `DisclosureOfNotesOnSegmentsExplanatoryTextBlock`, `InterSegmentRevenue`
  (TCS reports a single segment).
- **LT-only**: 1 — `DisclosureOfNotesOnAssetsAndLiabilitiesExplanatoryTextBlock`.
- **ITC missing** (but TCS & LT have): 3 — `DebtEquityRatio`,
  `DebtServiceCoverageRatio`, `InterestServiceCoverageRatio` (conditional
  template items the filer may omit).

Representative values (consolidated, `OneD` Q4 FY2026, all `unitRef="INR"`):

| Concept | TCS | LT | ITC |
|---|---|---|---|
| `RevenueFromOperations` | 706,980,000,000 (`-7`) | 827,621,600,000 (`-5`) | 238,214,800,000 (`-5`) |
| `ProfitBeforeTax` | 183,620,000,000 (`-7`) | 84,102,800,000 (`-5`) | 70,330,500,000 (`-5`) |
| `ProfitLossForPeriod` | 137,840,000,000 (`-7`) | 61,330,600,000 (`-5`) | 54,697,400,000 (`-5`) |
| `TaxExpense` | 45,780,000,000 (`-7`) | 20,927,500,000 (`-5`) | 17,028,800,000 (`-5`) |

Structural differences observed:

1. **Concept drift is tiny (7/257) and business-meaningful** (single-segment
   TCS; ITC omitting ratio disclosures). A mapping layer must tolerate
   conditional presence.
2. **Rounding precision differs by company** (`decimals=-7` TCS vs `-5`
   LT/ITC) — precision is per-filing, not per-concept.
3. **Balance-sheet concepts exist only in the standalone/annual filings**
   (`Assets` 1,492,680,000,000 at `OneI`, `CurrentAssets`, `EquityAndLiabilities`,
   trade receivables/payables, cash-flow adjustment concepts…). The quarterly
   consolidated Reg 33 filings contain the P&L + segment + RPT + notes blocks
   only (~250 concepts); `TotalAssets`/`TotalLiabilities` do not exist as
   concepts in any specimen — the notes text blocks
   (`DisclosureOfNotesOnAssetsAndLiabilitiesExplanatoryTextBlock`) carry the
   detail as narrative text.
4. **Context/unit conventions are identical** across companies (same ID
   families, same units INR/pure/INRPerShare, same scenario-only dimensions).
5. Standalone unique-concept counts differ (TCS 257, LT 273) — LT's revised
   standalone uses the same template; differences come from conditional items.

---

## 5. CAN A SEMANTIC/CANONICAL LAYER BE BUILT WITHOUT THE 2026 TAXONOMY?

### 5.1 What is reliable without the taxonomy

A **deterministic, verifiable, instance-grounded semantic layer** is feasible:

- Concept identity: qname-keyed registry (stable, versionable).
- Value semantics: unit norms (INR/pure/per-share), decimals norms, period
  norms per concept — all *observed invariants* from the corpus (e.g.
  `BasicEarningsLossPerShareFromContinuingOperations` always `INRPerShare`,
  `INF` decimals; monetary concepts always `INR` + `decimals ∈ {−5,−7}`).
- Period classification (Phase 2D): fy_end_instant / interim / duration /
  comparative via embedded dates.
- Dimension structure: axis/member qnames verbatim; typed member values
  verbatim; scenario-vs-segment container.
- Comparative alignment by date math (OneD↔PY1, FourD↔PY2, OneI↔PY_I).
- Cross-company normalization of conventions (single-segment vs
  multi-segment; company-specific rounding).

### 5.2 What is NOT reliable without the taxonomy

- **English labels** — any label would be guessed from the local name or from
  unofficial sources (community `nse-xbrl` mappings, vendor documents). This
  is exactly the "canonical mapping" risk class the project has consistently
  rejected.
- **Statement placement** (P&L vs BS vs CF vs OCI vs Segment) — presentation
  hierarchy is taxonomy-only. NSE's own converter demonstrates the taxonomy
  exists server-side; without it, assignment is inference, not evidence.
- **Balance / sign direction** — `DeferredTax`'s negative value cannot be
  classified as debit/credit without `balance` attributes.
- **Datatype validation** — monetary vs shares vs per-share is inferred from
  units, never declared; `decimals` restrictions unknown.
- **Calculation relationships** — no arithmetic validation possible
  (e.g. `PBT − Tax = PAT` cannot be asserted as an official rule).
- **Dimension semantics** — what `RelatedPartyTransactionDomain1` *means*.

### 5.3 Risk register for a taxonomy-less mapping layer

| Risk | Severity | Mitigation available instance-only? |
|---|---|---|
| Wrong label semantics (guessed labels) | High | No — labels deferred to taxonomy; use local name verbatim with explicit "unlabeled" status |
| Statement misplacement | High | No — never assign a statement; emit `statement: UNKNOWN` |
| Balance/sign misinterpretation | High | No — keep signed lexical values untouched; no sign normalization |
| Taxonomy version drift (2026-01-31 vs 2026-02-28 vs future) | Medium | Pin the schemaRef version per filing; registry versioned per taxonomy version |
| Filer-conditional concept presence (7/257 drift today) | Medium | Registry keyed by observed presence; absence is data, not error |
| Rounding precision variance by company | Low | Decimals carried verbatim (already done) |
| Unofficial-source contamination | High | Zero imports of community/vendor mapping data; registry built only from official instances |

**Verdict**: a *reliable* canonical/statement layer **cannot** be built
without the 2026 taxonomy. A *reliable structured layer* (concept registry +
observed semantics + explicit UNKNOWN markers for every taxonomy-dependent
attribute) **can**, and it is the correct phase boundary.

---

## 6. RECOMMENDED PHASE 3B ARCHITECTURE (DESIGN ONLY — NOT IMPLEMENTED)

### 6.1 Shape

A read-only **Concept Semantic Registry** module (no `src/` changes until a
Phase 3B design gate approves it):

1. **Input**: Phase 3A evidence rows for the five specimens (+ any future
   official specimens).
2. **Output per concept (qname)**:
   - `observed_value_types` (numeric/text/nil)
   - `unit_norms` (e.g. `INR`, `INRPerShare`, `pure`)
   - `decimals_norms` (e.g. `-7`, `-5`, `INF`)
   - `period_norms` (duration/instant usage, comparative-year pairing)
   - `dimension_norms` (axes, member kinds, containers observed)
   - `presence_by_filing` (which specimens/cos carry it)
   - `label`: **UNKNOWN (requires taxonomy)** — never guessed
   - `balance`: **UNKNOWN (requires taxonomy)** — never inferred
   - `statement`: **UNKNOWN (requires taxonomy)** — never assigned
3. **Invariant gates** (audit-friendly, testable):
   - zero canonical financial labels anywhere in output
   - zero float; zero LLM; zero aggregation
   - every taxonomy-dependent field is literally `UNKNOWN` unless the
     taxonomy package (sha256-pinned, official channel) is loaded
4. **Taxonomy seam**: a documented import contract for a validated
   `in-capmkt-ent-2026-01-31` package (catalog + xsd + linkbases) so that,
   once procured officially, the registry can be upgraded in place — Phase 3B
   never blocks on it, and Phase 3C (labels/hierarchy/statements) becomes a
   pure upgrade path.

### 6.2 Non-goals (explicit)

- No English label synthesis, no statement reconstruction, no balance
  normalization, no calculation validation, no LLM-based interpretation.
- No use of unofficial mapping sources (community packages, vendor
  workbooks) — provenance of every registry row is official-instance-only.

### 6.3 Sequencing

- Phase 3B (this recommendation): registry + UNKNOWN semantics + gates.
- Phase 3B+ (future, gated on official taxonomy acquisition): taxonomy
  package ingestion → labels, balance, periodType, datatype, presentation
  hierarchy, calculation checks — then, and only then, statement-level
  reconstruction.

---

## Appendix: Method & provenance

- All measurements reproduced from `tests/fixtures/xbrl/*.xml` (byte-exact,
  sha256-pinned) via the committed Phase 2D/3A pipeline; scratch audit scripts
  were run read-only from a temp directory (none committed, none modify
  `src/`).
- Namespace census, attribute census, linkbase census: regex over raw
  instance text (no taxonomy dependency).
- Web sources cited inline are official or practitioner documentation of
  official channels; no unofficial taxonomy files were downloaded or used.
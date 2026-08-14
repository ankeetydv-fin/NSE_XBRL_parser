# XBRL Reconnaissance Report — NSE Reg 33 Ind AS Financial Results (Phase 2B)

_Generated 2026-08-14T18:15:50.019107+00:00 (UTC). Report script: `src/xbrl/report.py`. All numeric interpretation uses `decimal.Decimal`; no `float` anywhere in `src/xbrl/`._

## 1. Executive Summary

Five NSE Reg 33 Ind AS XBRL instance documents (period end 2026-03-31) were downloaded via the Phase 2A `download_xbrl` pipeline, persisted under `data/raw/nse/xbrl/` with SHA-256 provenance, and copied byte-for-byte as static fixtures under `tests/fixtures/xbrl/` (provenance-hash tests enforce byte identity). All five specimens are **ordinary XBRL instance documents** (root `<xbrli:xbrl>`), not Inline XBRL, and all reference the **same ICAI capital-market taxonomy**: `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt` (schemaRef `in-capmkt-ent-2026-01-31.xsd`).

Key findings: (1) numeric values carry a `decimals` precision marker (e.g. `decimals="-7"`) but **never a `scale` attribute and never a `sign` attribute**; negativity is purely lexical. (2) `decimals` is a precision indicator, not a multiplier; interpreted value = `Decimal(raw) * 10**scale` with scale=0 throughout. (3) Standalone filings embed very large text-fact blocks (TCS standalone: 11,611 facts, 8,061 non-numeric), consolidated filings are compact (TCS: 432 facts). (4) The generator emits one context per fact and repeats the same concept under identical context fingerprints with **empty `xbrldi:explicitMember`** elements — a positional line-item encoding that pairs `DescriptionOf{Concept}` text facts with `{Concept}` numeric facts by document order, not by member key. (5) The instance documents contain no presentation linkbase, so **statement boundaries cannot be inferred from the raw XML alone**. (6) Arelle 2.2 (PyPI) does not import on Python 3.13 (`collections.MutableSet` removed); the Arelle-based validation and 20-fact comparison could not be executed — see §20–21.

## 2. Toolchain and Environment

- Python: `3.13.13` (`C:\Users\ankee\AppData\Local\Programs\Python\Python313\python.exe`)
- pytest: `9.1.1`
- Arelle (PyPI): `arelle==2.2` (library-only build, no `CntlrCmdLine`)
- XML parsing: `xml.etree.ElementTree` (strict well-formedness; no lenient parser)
- Numeric interpretation: `decimal.Decimal` only
- Report script: `python -m src.xbrl.report`

## 3. Specimens and Provenance

Identity note: the ITC specimen is the **Consolidated / Audited / Original** filing (seq 159756); it is compared like-for-like against TCS and LT consolidated. The LT standalone specimen is the **latest Revision** (seq 156063, the only Revision in the candidate set), selected by `select_latest_submission`.

| Specimen | Symbol | Company | Basis | Submission | Seq ID | Size (bytes) | SHA-256 |
|---|---|---|---|---|---|---|---|
| `tcs_consolidated.xml` | TCS | Tata Consultancy Services | Consolidated | Original | 150312 | 109844 | `17d9c6bb6ac7de632e5558dc2442cbb509b978cce481ff1ed8362b8a8f557cc9` |
| `tcs_standalone.xml` | TCS | Tata Consultancy Services | Standalone | Original | 150311 | 3611154 | `020d774fd698205d555d40f5ab54f77ea13b5eb2ababd245a7e2226b8018cc85` |
| `lt_standalone_revision.xml` | LT | Larsen & Toubro | Standalone | Revision (latest) | 156063 | 2946994 | `22ee5f334fa358ca9e83c6863d5a6793305793d0dbb0150ac12f6599456649dc` |
| `lt_consolidated.xml` | LT | Larsen & Toubro | Consolidated | Original | 155661 | 149489 | `235f96d9a3998a78588465e852eee10420ea67b0774de257b3ae919db1ef80c9` |
| `itc_consolidated.xml` | ITC | ITC Limited | Consolidated | Original | 159756 | 101253 | `366b95ff7cc75b499c447ad0852d8d02233cd290ad4d0fad06b4269480fb23c7` |

Every fixture's SHA-256 equals the SHA-256 recorded in its `data/raw/nse/xbrl/<symbol>/.../metadata.json` (asserted by `tests/test_recon.py::test_fixture_provenance_hash_matches_metadata`). All downloads returned HTTP 200 with content-type `application/xml`.

## 4. XML Structure

- Root element: `{http://www.xbrl.org/2003/instance}xbrl` for all five specimens.
- XML declaration declares `encoding="UTF-8"`; all files are UTF-8 with no BOM.
- A single `schemaRef` (`xlink:type="simple"`) with `href="in-capmkt-ent-2026-01-31.xsd"` (relative reference; the taxonomy is **not** shipped by NSE, so a standalone processor cannot resolve the DTS).
- No `linkbaseRef`, no `footnoteLink`, no `presentationArc`/`calculationArc` in any specimen.
- Direct children of the root are `context`, `unit` and facts; elements are emitted one per concept with attributes on a single line (fact elements are single-line, allowing exact raw-snippet extraction).

## 5. Namespaces

All five specimens declare the identical 15-prefix namespace map. The fact namespace is the SEBI Reg 33 ICAI capital-market taxonomy; the entity-entry schema namespace identifies the 2026-01-31 taxonomy generation.

| Prefix | URI |
|---|---|
| `in-capmkt` | `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt` |
| `in-capmkt-ent` | `http://www.sebi.gov.in/xbrl/IntegratedFinance_IndAS/2026-01-31/in-capmkt/in-capmkt-ent` |
| `in-capmkt-roles` | `http://www.sebi.gov.in/xbrl/IntegratedFinance_IndAS/2026-01-31/in-capmkt-roles` |
| `in-capmkt-types` | `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt-types` |
| `iso4217` | `http://www.xbrl.org/2003/iso4217` |
| `link` | `http://www.xbrl.org/2003/linkbase` |
| `negated` | `http://www.xbrl.org/2009/role/negated` |
| `net` | `http://www.xbrl.org/2009/role/net` |
| `nonnum` | `http://www.xbrl.org/dtr/type/non-numeric` |
| `num` | `http://www.xbrl.org/dtr/type/numeric` |
| `xbrldi` | `http://xbrl.org/2006/xbrldi` |
| `xbrldt` | `http://xbrl.org/2005/xbrldt` |
| `xbrli` | `http://www.xbrl.org/2003/instance` |
| `xl` | `http://www.xbrl.org/2003/XLink` |
| `xlink` | `http://www.w3.org/1999/xlink` |

## 6. Contexts

Contexts carry the entity identifier under scheme `http://www.sebi.gov.in/in-capmkt/ScripCode` (TCS=532540, LT=500510, ITC=500875). Period types are `instant` (balance-sheet dates) and `duration` (quarter `2026-01-01→2026-03-31` and YTD `2025-04-01→2026-03-31`).

| Specimen | Contexts | Instant | Duration | With dimensions | Unique fingerprints |
|---|---|---|---|---|---|
| `tcs_consolidated.xml` | 84 | 29 | 55 | 80 | 69 |
| `tcs_standalone.xml` | 3172 | 2110 | 1062 | 3168 | 24 |
| `lt_standalone_revision.xml` | 2409 | 1572 | 837 | 2405 | 90 |
| `lt_consolidated.xml` | 126 | 35 | 91 | 122 | 113 |
| `itc_consolidated.xml` | 66 | 25 | 41 | 62 | 61 |

The generator emits a **dedicated context per fact** (ids such as `OneD`, `OneI`, `FourD`, `OneReportable1D`, `D_Auditor1`, `I_OtherCurrentLiabilities…`). The three consolidated filings declare the **same 16 axes** with the same structure (identical axis sets, verified), while standalone filings add many more text-fact contexts (TCS standalone: 3,172 contexts, of which 3,168 carry dimensions).

## 7. Context Fingerprints

The fingerprint used throughout is `(entity_scheme, entity_identifier, period_type, start_date, end_date, instant, sorted[(dimension_qname, member_qname)])`. Dimension pairs are sorted before comparison so dimension-declaration order cannot create false distinctions (Test D). Entity, period and member each participate, so two companies, two periods, or two segment members can never collide.

Verified invariants: contexts differing only in dimension order fingerprint identically; contexts differing in entity, period or member fingerprint differently. See `tests/test_recon.py::test_context_fingerprint_*`.

## 8. Units

| Specimen | Unit ids |
|---|---|
| `tcs_consolidated.xml` | `INR`, `pure`, `INRPerShare` |
| `tcs_standalone.xml` | `INR`, `pure`, `INRPerShare` |
| `lt_standalone_revision.xml` | `INR`, `pure`, `INRPerShare` |
| `lt_consolidated.xml` | `INR`, `pure`, `INRPerShare` |
| `itc_consolidated.xml` | `INR`, `INRPerShare` |

Units observed: `INR` (`iso4217:INR`), `pure` (`xbrli:pure`) for ratios such as auditor-declaration booleans, and `INRPerShare` — a **divide unit** (`unitNumerator`=`iso4217:INR`, `unitDenominator`=`xbrli:shares`) used by earnings-per-share facts. Divide units are fingerprinted with numerator and denominator kept separate (`("divide", num, den)`), never flattened into a single measure list.

## 9. Fact Inventory

| Specimen | Facts | Numeric | Non-numeric | Concepts | Contexts | Unique ctx fingerprints | Units |
|---|---|---|---|---|---|---|---|
| `tcs_consolidated.xml` | 432 | 329 | 103 | 253 | 84 | 69 | 3 |
| `tcs_standalone.xml` | 11611 | 3550 | 8061 | 257 | 3172 | 24 | 3 |
| `lt_standalone_revision.xml` | 9737 | 3453 | 6284 | 273 | 2409 | 90 | 3 |
| `lt_consolidated.xml` | 501 | 363 | 138 | 257 | 126 | 113 | 3 |
| `itc_consolidated.xml` | 398 | 309 | 89 | 253 | 66 | 61 | 2 |

Standalone filings carry a huge text payload: TCS standalone has 8,061 non-numeric facts (notes embedded as XBRL text facts), LT standalone 6,284. Consolidated filings are compact and structurally uniform (398–501 facts, 253–257 concepts). `interpretation_failures = 0` for every specimen: every numeric lexical value is a valid Decimal.

## 10. Numeric Interpretation Model

The interpretation rule applied and tested (Test C) is:

```text
interpreted_value = Decimal(raw_lexical_value) * Decimal(10) ** Decimal(scale)
```

`scale` is read from a `scale` attribute **if present, else 0**. Across all five specimens **no `scale` attribute exists**, so every interpreted value equals the raw lexical value exactly. The report states this rule explicitly:

> `decimals` in these XBRL instances is a **precision marker, not a scaling factor**. It must never be used as a multiplier. Scaling, if ever present, would use a separate `scale` attribute (not observed in the specimens).

`decimals` values observed: `-7` (TCS; accurate to 10^7 = crore), `-5`/`-6` (ITC, LT; accurate to 10^5 = lakh / 10^6), and `INF` (EPS and face-value facts, infinite precision). These are per-company rounding conventions, recorded and reported, never applied as multipliers.

## 11. Interpreted Numeric Facts (raw snippets, Decimal values)

The following 12 facts (TCS consolidated) show the raw XML snippet as written, the raw lexical value, the precision marker, and the exact `Decimal` interpretation. All snippet strings were extracted verbatim from the file text.

| # | Concept | Context | Raw XML snippet | Raw lexical | decimals | scale | Interpreted (Decimal) |
|---|---|---|---|---|---|---|---|
| 1 | `RevenueFromOperations` | `OneD` | `<in-capmkt:RevenueFromOperations contextRef="OneD" decimals="-7" unitRef="INR">706980000000</in-capmkt:RevenueFromOperations>` | `706980000000` | -7 | 0 | `706980000000` |
| 2 | `ProfitBeforeTax` | `OneD` | `<in-capmkt:ProfitBeforeTax contextRef="OneD" decimals="-7" unitRef="INR">183620000000</in-capmkt:ProfitBeforeTax>` | `183620000000` | -7 | 0 | `183620000000` |
| 3 | `EmployeeBenefitExpense` | `OneD` | `<in-capmkt:EmployeeBenefitExpense contextRef="OneD" decimals="-7" unitRef="INR">401430000000</in-capmkt:EmployeeBenefitExpense>` | `401430000000` | -7 | 0 | `401430000000` |
| 4 | `FinanceCosts` | `OneD` | `<in-capmkt:FinanceCosts contextRef="OneD" decimals="-7" unitRef="INR">2650000000</in-capmkt:FinanceCosts>` | `2650000000` | -7 | 0 | `2650000000` |
| 5 | `AdjustmentsForDecreaseIncreaseInInventories` | `FourD` | `<in-capmkt:AdjustmentsForDecreaseIncreaseInInventories contextRef="FourD" decimals="-7" unitRef="INR">-80000000</in-capmkt:AdjustmentsForDecreaseIncreaseInInventories>` | `-80000000` | -7 | 0 | `-80000000` |
| 6 | `OtherComprehensiveIncome` | `OneD` | `<in-capmkt:OtherComprehensiveIncome contextRef="OneD" decimals="-7" unitRef="INR">6610000000</in-capmkt:OtherComprehensiveIncome>` | `6610000000` | -7 | 0 | `6610000000` |
| 7 | `SegmentRevenue` | `OneReportable1D` | `<in-capmkt:SegmentRevenue contextRef="OneReportable1D" decimals="-7" unitRef="INR">270210000000</in-capmkt:SegmentRevenue>` | `270210000000` | -7 | 0 | `270210000000` |
| 8 | `CurrentTaxLiabilities` | `OneI` | `<in-capmkt:CurrentTaxLiabilities contextRef="OneI" decimals="-7" unitRef="INR">147510000000</in-capmkt:CurrentTaxLiabilities>` | `147510000000` | -7 | 0 | `147510000000` |
| 9 | `ProvisionsCurrent` | `OneI` | `<in-capmkt:ProvisionsCurrent contextRef="OneI" decimals="-7" unitRef="INR">13780000000</in-capmkt:ProvisionsCurrent>` | `13780000000` | -7 | 0 | `13780000000` |
| 10 | `CashAndCashEquivalents` | `OneI` | `<in-capmkt:CashAndCashEquivalents contextRef="OneI" decimals="-7" unitRef="INR">64170000000</in-capmkt:CashAndCashEquivalents>` | `64170000000` | -7 | 0 | `64170000000` |
| 11 | `EquityAndLiabilities` | `OneI` | `<in-capmkt:EquityAndLiabilities contextRef="OneI" decimals="-7" unitRef="INR">1823720000000</in-capmkt:EquityAndLiabilities>` | `1823720000000` | -7 | 0 | `1823720000000` |
| 12 | `BasicEarningsLossPerShareFromContinuingOperations` | `OneD` | `<in-capmkt:BasicEarningsLossPerShareFromContinuingOperations contextRef="OneD" decimals="INF" unitRef="INRPerShare">37.92</in-capmkt:BasicEarningsLossPerShareFromContinuingOperations>` | `37.92` | INF | 0 | `37.92` |

## 12. Sign Mechanism

| Specimen | sign attributes | scale attributes | negative facts | example negative fact (raw) |
|---|---|---|---|---|
| `tcs_consolidated.xml` | 0 | 0 | 21 | `DeferredTax` OneD = `-2540000000` |
| `tcs_standalone.xml` | 0 | 0 | 25 | `DeferredTax` OneD = `-2400000000` |
| `lt_standalone_revision.xml` | 0 | 0 | 38 | `ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade` OneD = `-2075500000` |
| `lt_consolidated.xml` | 0 | 0 | 46 | `ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade` OneD = `-12900000000` |
| `itc_consolidated.xml` | 0 | 0 | 28 | `ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade` OneD = `-27204200000` |

**No `sign` attribute exists anywhere in the corpus.** Negativity is encoded lexically as a leading `-` in the text content (e.g. TCS `AdjustmentsForDecreaseIncreaseInInventories` = `-80000000`; ITC `ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade` = `-27204200000`; LT consolidated `AdjustmentsForDecreaseIncreaseInInventories` = `-22009500000`). The recon layer records both the raw lexical value and the `lexical_negative` flag; `Decimal(raw)` carries the sign naturally (Test E). Because the taxonomy uses netted/negated presentation roles (the namespace map declares `http://www.xbrl.org/2009/role/negated` and `/net`), a Phase 2C consumer must apply the taxonomy's concept balance/negation semantics — never guess sign from concept names.

## 13. Dimensions

Dimensions appear as `xbrldi:explicitMember` elements inside `scenario` (and `segment`). The member QName is carried in the element **text content**; the recon layer resolves it via the document prefix map (it is never read from the element tag). The TCS consolidated dimension inventory:

| Axis | Members observed (TCS consolidated) |
|---|---|
| `AuditorAxis` | *(empty member)* |
| `DetailsOfOtherExpensesAxis` | OtherExpenses1Member, OtherExpenses2Member |
| `ItemsThatWillBeReclassifiedToProfitAndLossAxis` | *(empty member)* |
| `ItemsThatWillNotBeReclassifiedToProfitAndLossAxis` | *(empty member)* |
| `OtherCurrentAssetsAxis` | *(empty member)* |
| `OtherCurrentFinancialAssetsAxis` | *(empty member)* |
| `OtherCurrentFinancialLiabilitiesAxis` | *(empty member)* |
| `OtherCurrentLiabilitiesAxis` | *(empty member)* |
| `OtherNoncurrentAssetsAxis` | *(empty member)* |
| `OtherNoncurrentFinancialAssetsAxis` | *(empty member)* |
| `OtherNoncurrentFinancialLiabilitiesAxis` | *(empty member)* |
| `OtherNoncurrentLiabilitiesAxis` | *(empty member)* |
| `ReportableSegmentAssetsAxis` | ReportableSegments1Member, ReportableSegments2Member, ReportableSegments3Member, ReportableSegments4Member, ReportableSegments5Member, ReportableSegments6Member |
| `ReportableSegmentLiabilitiesAxis` | ReportableSegments1Member, ReportableSegments2Member, ReportableSegments3Member, ReportableSegments4Member, ReportableSegments5Member, ReportableSegments6Member |
| `ReportableSegmentsAxis` | ReportableSegments1Member, ReportableSegments2Member, ReportableSegments3Member, ReportableSegments4Member, ReportableSegments5Member, ReportableSegments6Member |
| `ReportableSegmentsFinanceCostsAxis` | ReportableSegments1Member, ReportableSegments2Member, ReportableSegments3Member, ReportableSegments4Member, ReportableSegments5Member, ReportableSegments6Member |

The `ReportableSegments*` axes use members `ReportableSegments1Member`…`ReportableSegments6Member` (TCS has 6 reportable segments). Facts like `SegmentRevenue` are keyed by `(ReportableSegmentsAxis, member)` with quarter/YTD contexts. **Many axes (`OtherCurrentLiabilitiesAxis`, `ItemsThatWillBeReclassifiedToProfitAndLossAxis`, `AuditorAxis`, …) appear with an empty `explicitMember`** — see §14.

## 14. Duplicate Facts

Classification (Test F), applied per concept + context fingerprint:

- **Exact duplicate**: same concept QName, context fingerprint, unit fingerprint, raw lexical value, `decimals`, `scale`, `sign`. Likely a generator error.
- **Semantic duplicate**: same concept and context fingerprint but differing raw lexical value, unit or `decimals`.

| Specimen | Exact duplicate groups | Semantic duplicate groups |
|---|---|---|
| `tcs_consolidated.xml` | 0 | 18 |
| `tcs_standalone.xml` | 360 | 24 |
| `lt_standalone_revision.xml` | 322 | 24 |
| `lt_consolidated.xml` | 0 | 14 |
| `itc_consolidated.xml` | 0 | 8 |

**Exact duplicates: zero in the consolidated specimens, hundreds in the standalone specimens.** TCS standalone has 360 exact-duplicate groups and LT standalone 322 — dominated by the related-party disclosure block: e.g. `NameOfListedEntityOrSubsidiaryEnteringIntoTheTransaction` is emitted 546 times with the identical value `Tata Consultancy Services Limited` under the `D_RelatedPartyTransaction*` context family (LT: 496× `Larsen & Toubro Limited`), alongside `NameOfCounterParty`, `AmountOfRelatedPartyTransaction`, `DetailsOfOtherRelatedPartyTransaction`, etc. These are template repetitions of byte-identical facts under identical fingerprints — genuine generator duplication that a Phase 2C consumer must collapse before any tabulation.

The semantic-duplicate groups are **not errors**: they are the generator's line-item encoding. A concept such as `OtherCurrentLiabilities` is emitted once per line item under the *same* fingerprint — the axis `OtherCurrentLiabilitiesAxis` with an **empty `explicitMember`** — and the human-readable labels are emitted in the parallel facts `DescriptionOfOtherCurrentLiabilities` in the same document order. Example (TCS consolidated, instant 2026-03-31):

| Fact order | `OtherCurrentLiabilities` (raw) | `DescriptionOfOtherCurrentLiabilities` |
|---|---|---|
| 1 | `44870000000` | `Unearned and deferred revenue` |
| 2 | `68660000000` | `Other liabilities` |
| 3 | `56000000000` | `Employee benefit obligations` |

**Consequence for Phase 2C**: line-item numeric/text pairing is **positional** (document order), not member-keyed; exact-duplicate related-party facts must be collapsed; a consumer must never assume an empty-member fact is a total, and must never drop duplicates without preserving order.

## 15. Statement Boundaries

The instance documents contain **no presentation linkbase and no `linkbaseRef`** (verified for all five specimens). Without the taxonomy's presentation linkbase, the boundaries of the balance sheet, P&L and cash-flow statements **cannot be reliably determined from the raw XML alone**. No concept name (`Assets`, `Revenue`, …) is used to infer a section. Determining statement structure is a Phase 2C task that requires the taxonomy package (presentation and calculation linkbases), which NSE does not ship with the instance.

## 16. Reg 33 Declarations Present in the XBRL

The filings are not limited to numbers: they carry the full Reg 33 declaration payload as XBRL facts (TCS consolidated):

| Concept | Context | Raw value (TCS consolidated) |
|---|---|---|
| `WhetherResultsAreAuditedOrUnaudited` | `OneD` | `Audited` |
| `DeclarationOfUnmodifiedOpinionOrStatementOnImpactOfAuditQualification` | `OneD` | `Declaration of unmodified opinion` |
| `DeclarationPursuantToClauseDOfSubRegulation3OfRegulation33OfSEBILODRRegulation2015` | `OneD` | `true` |
| `AuditorsFirmName` | `D_Auditor1` | `BSR and Co LLP` |
| `WhetherTheFirmHoldsAValidPeerReviewCertificateIssuedByPeerReviewBoardOfICAI` | `D_Auditor1` | `true` |
| `ValidityDateOfCertificate` | `D_Auditor1` | `2028-07-31` |
| `DateOfBoardMeetingWhenFinancialResultsWereApproved` | `OneD` | `2026-04-09` |
| `WhetherCashFlowStatementIsApplicableOnCompany` | `OneD` | `true` |
| `PaidUpValueOfEquityShareCapital` | `OneD` | `3620000000` |

## 17. TCS Standalone vs Consolidated

| Metric | TCS Consolidated | TCS Standalone |
|---|---|---|
| Facts (total) | 432 | 11611 |
| Numeric facts | 329 | 3550 |
| Non-numeric (text) facts | 103 | 8061 |
| Concepts | 253 | 257 |
| Contexts | 84 | 3172 |
| Unique context fingerprints | 69 | 24 |
| Dimension members | 37 | 14 |
| Exact duplicate groups | 0 | 360 |
| Semantic duplicate groups | 18 | 24 |
| File size (bytes) | 109844 | 3611154 |

The standalone filing is dominated by embedded text disclosures (8,061 non-numeric facts). Both share the same taxonomy namespace and the same context/fingerprint mechanics; the consolidated filing is the compact structured form.

## 18. Cross-company Comparison (Consolidated)

All three consolidated specimens use the **same taxonomy version** (`in-capmkt-ent-2026-01-31.xsd`), the **same 16 axes** (verified identical axis sets), the same context mechanics, and the same 253–257-concept surface (member inventories differ per company). Raw values and precision conventions:

| Concept | Context | TCS consolidated | LT consolidated | ITC consolidated |
|---|---|---|---|---|
| `RevenueFromOperations` | `OneD` | `706980000000` | `827621600000` | `238214800000` |
| `RevenueFromOperations` | `FourD` | `2670210000000` | `2858743600000` | `899133300000` |
| `ProfitBeforeTax` | `OneD` | `183620000000` | `84102800000` | `70330500000` |
| `ProfitBeforeTax` | `FourD` | `654870000000` | `259758100000` | `276563100000` |
| `ProfitOrLossAttributableToOwnersOfParent` | `FourD` | `492100000000` | `160839900000` | `206894700000` |
| `CurrentTaxLiabilities` | `OneI` | `147510000000` | `31214600000` | `12888200000` |
| `ProvisionsCurrent` | `OneI` | `13780000000` | `50090300000` | `4239100000` |
| `Assets` | `OneI` | `1823720000000` | `4525498800000` | `937923800000` |
| `EquityAndLiabilities` | `OneI` | `1823720000000` | `4525498800000` | `937923800000` |

Precision conventions differ by company: TCS rounds to `decimals="-7"` (crore), ITC and LT mostly `decimals="-5"` (lakh) with some `-6`/`-7`. Any cross-company aggregation must respect per-fact `decimals`, never a single assumed precision.

## 19. Raw XML vs iXBRL (spec §22)

The iXBRL HTML files corresponding to the XBRL specimens were fetched successfully (HTTP 200, `text/html`) into `data/scratch/ixbrl/` and compared only at the text level — no iXBRL parser is available (Arelle unusable, §20).

| iXBRL file | Size (bytes) | Values found verbatim in HTML source |
|---|---|---|
| `tcs_consolidated.html` | 89152 | none of the probe values |
| `itc_consolidated.html` | 94848 | none of the probe values |

The probe values (`706980000000`, `147510000000`, `ProfitBeforeTax`) were **not found verbatim** in the iXBRL HTML: iXBRL renders human-formatted values (e.g. `70,698` crore / `1,47,510` million), not raw lexicals. A meaningful fact-by-fact iXBRL comparison therefore requires a proper iXBRL processor; it is recorded as **not practical in this phase** for that reason (spec §22 permits recording the reason).

## 20. Arelle — Installation and Load

Exact commands and results (verbatim):

```text
pip install arelle
Successfully installed arelle-2.2

python --version  ->  Python 3.13.13
pip show arelle  ->  Name: arelle, Version: 2.2, Home-page: https://github.com/LendFlo/pip-arelle
from arelle.Version import __version__  ->  1.2017.10.07
```

**The PyPI `arelle` 2.2 distribution is a third-party (LendFlo) library-only build: it ships no `CntlrCmdLine` and, critically, does not import on Python 3.13.** The official Arelle project (`github.com/Arelle/Arelle`) could not be reached from this environment (GitHub raw/HTTPS fetch failed), so no other Arelle build could be installed.

Verbatim import failure (`data/scratch/arelle/arelle_import_failure.txt`):

```text
command: python -c "from arelle.Cntlr import Cntlr"
RESULT: import FAILED with ImportError: cannot import name 'MutableSet' from 'collections'

Traceback (verbatim):
  File "...\site-packages\arelle\Cntlr.py", line 11, in <module>
    from arelle import PythonUtil  # define 2.x or 3.x string types
  File "...\site-packages\arelle\PythonUtil.py", line 9, in <module>
    from collections import OrderedDict, MutableSet
ImportError: cannot import name 'MutableSet' from 'collections'
```

`collections.MutableSet` was removed from the stdlib `collections` module in Python 3.10 (moved to `collections.abc`); Arelle 2.2 predates that and was never tested against Python 3.13. **No workarounds were attempted** (per the Phase 2B review instruction: no patches that alter Arelle's handling, no XML alteration). Arelle is therefore **unusable in this environment**; the cause is documented here verbatim rather than silently replaced.

## 21. Arelle — Validation and 20-Fact Comparison

Because Arelle cannot load (see §20), `--validate` on the five specimens and the planned Arelle-vs-direct 20-fact comparison could not be executed. The comparison table is presented with the Arelle column honestly marked unavailable; the direct Decimal interpretation (the exact value a correct processor must report for these instances) is given for all 20 facts of the TCS consolidated specimen.

| # | Concept | Context | Raw lexical | decimals | Direct interpretation (Decimal) | Arelle-loaded value | Agreement |
|---|---|---|---|---|---|---|---|
| 1 | `RevenueFromOperations` | `OneD` | `706980000000` | -7 | `706980000000` | n/a — Arelle unusable (see §20) | n/a |
| 2 | `RevenueFromOperations` | `FourD` | `2670210000000` | -7 | `2670210000000` | n/a — Arelle unusable (see §20) | n/a |
| 3 | `ProfitBeforeTax` | `OneD` | `183620000000` | -7 | `183620000000` | n/a — Arelle unusable (see §20) | n/a |
| 4 | `ProfitBeforeTax` | `FourD` | `654870000000` | -7 | `654870000000` | n/a — Arelle unusable (see §20) | n/a |
| 5 | `EmployeeBenefitExpense` | `OneD` | `401430000000` | -7 | `401430000000` | n/a — Arelle unusable (see §20) | n/a |
| 6 | `FinanceCosts` | `OneD` | `2650000000` | -7 | `2650000000` | n/a — Arelle unusable (see §20) | n/a |
| 7 | `DepreciationDepletionAndAmortisationExpense` | `OneD` | `14060000000` | -7 | `14060000000` | n/a — Arelle unusable (see §20) | n/a |
| 8 | `OtherIncome` | `OneD` | `7570000000` | -7 | `7570000000` | n/a — Arelle unusable (see §20) | n/a |
| 9 | `Income` | `OneD` | `714550000000` | -7 | `714550000000` | n/a — Arelle unusable (see §20) | n/a |
| 10 | `CurrentTaxLiabilities` | `OneI` | `147510000000` | -7 | `147510000000` | n/a — Arelle unusable (see §20) | n/a |
| 11 | `ProvisionsCurrent` | `OneI` | `13780000000` | -7 | `13780000000` | n/a — Arelle unusable (see §20) | n/a |
| 12 | `EquityAndLiabilities` | `OneI` | `1823720000000` | -7 | `1823720000000` | n/a — Arelle unusable (see §20) | n/a |
| 13 | `CashAndCashEquivalents` | `OneI` | `64170000000` | -7 | `64170000000` | n/a — Arelle unusable (see §20) | n/a |
| 14 | `Assets` | `OneI` | `1823720000000` | -7 | `1823720000000` | n/a — Arelle unusable (see §20) | n/a |
| 15 | `ProfitOrLossAttributableToOwnersOfParent` | `FourD` | `492100000000` | -7 | `492100000000` | n/a — Arelle unusable (see §20) | n/a |
| 16 | `AdjustmentsForDecreaseIncreaseInInventories` | `FourD` | `-80000000` | -7 | `-80000000` | n/a — Arelle unusable (see §20) | n/a |
| 17 | `SegmentRevenue` | `OneReportable1D` | `270210000000` | -7 | `270210000000` | n/a — Arelle unusable (see §20) | n/a |
| 18 | `OtherComprehensiveIncome` | `OneD` | `6610000000` | -7 | `6610000000` | n/a — Arelle unusable (see §20) | n/a |
| 19 | `BasicEarningsLossPerShareFromContinuingOperations` | `OneD` | `37.92` | INF | `37.92` | n/a — Arelle unusable (see §20) | n/a |
| 20 | `PaidUpValueOfEquityShareCapital` | `OneD` | `3620000000` | -7 | `3620000000` | n/a — Arelle unusable (see §20) | n/a |

When Arelle is available (e.g. on a Python ≤3.12 environment), the intended procedure is: `python -m arelle.CntlrCmdLine --file <filing.xml> --validate --logFormat "[%(messageCode)s] %(message)s"` with the full log captured verbatim; then the 20 facts above re-loaded through `cntlr.modelManager.load()` and compared value-by-value, with any mismatch investigated and reported rather than averaged or corrected.

## 22. iXBRL Fetch Details

iXBRL URLs were taken from the Phase 1 discovery results (`ixbrl_url`). Fetch via the Phase 2A client, no retries (single attempt each):

| iXBRL | HTTP status | Content-Type | Bytes |
|---|---|---|---|
| TCS consolidated (`INTEGRATED_FILING_INDAS_150312_…_iXBRL_WEB.html`) | 200 | `text/html` | 89,152 |
| ITC consolidated (`INTEGRATED_FILING_INDAS_159756_…_iXBRL_WEB.html`) | 200 | `text/html` | 94,848 |

Both files were fetched on a single attempt with no retry aggressiveness. Content-type `text/html` (not `application/xhtml+xml`). See §19 for the comparison outcome.

## 23. Design Decisions, Rules, Definition-of-Done Checklist, Open Questions

### Rules adopted (enforced by tests)

- No `float` anywhere in `src/xbrl/`; all interpretation via `Decimal` (Test C: `Decimal("8991333")` at scale 5 → `Decimal("899133300000")` exact).
- `decimals` is a precision marker, never a multiplier (§10).
- Malformed XML raises `XBRLParseError`; tests assert the raise (no lenient parser).
- Context fingerprint = entity + period + sorted dimension pairs (Test D).
- Sign handled lexically; `sign` attribute recorded if ever present (Test E; none exist in the corpus).
- Duplicates classified Exact vs Semantic (Test F); counts and examples reported.
- No concept-name-based statement-boundary inference (§15).
- Raw lexical values preserved exactly; whitespace inside fact text is not stripped before recording.
- Fixtures are static copies verified byte-for-byte against `data/raw/nse/xbrl` metadata SHA-256.

### Definition-of-Done checklist

- [x] `docs/xbrl_reconnaissance.md` exists with all 23 required sections.
- [x] All 5 specimens listed with exact file size, SHA-256 and identity (ITC = Consolidated/Audited/Original).
- [x] At least 10 interpreted numeric facts with raw XML snippet, raw lexical, decimals, scale, interpreted Decimal (12 given in §11, 20 in §21).
- [x] Negative-value mechanism documented with examples from ≥2 specimens (§12: TCS, ITC, LT).
- [x] Context fingerprint analysis shows duplicate semantic contexts (§6–§7, §14).
- [x] Arelle results reported with version, command, warnings/errors, and 20-fact comparison table (§20–§21; unusable on Python 3.13, documented verbatim).
- [x] Tests C, D, E, F pass, plus fixture provenance hash test (69 recon tests green).
- [x] No `float` in new code (`src/xbrl/`; verified by grep).
- [x] No concept-name-based section inference (§15).

### Open questions / Phase 2C implications

- **Positional line items**: numeric/text pairing under empty-member axes is document-order based. Phase 2C must decide how to key line items (positional index vs pairing with `DescriptionOf{Concept}`).
- **Taxonomy availability**: NSE ships no taxonomy; schemaRef is relative. Phase 2C needs the `in-capmkt-ent-2026-01-31` package (presentation/calculation linkbases) to derive statement boundaries and balance/negation roles.
- **Arelle**: rerun §20–§21 on a Python ≤3.12 interpreter (or official Arelle build) when available.
- **iXBRL**: full fact-by-fact comparison deferred until an iXBRL processor is available (§19, §22).
- **`in-capmkt-ent` and role namespaces** (`negated`, `net` roles) are declared but no role arcs appear in the instance; their semantics arrive with the taxonomy.

## 23. Phase 2C: Generic XBRL 2.1 Fact Engine + NSE Adapter

### 23.1 Design Principles

The Phase 2C engine is a **standards-aware, deterministic raw-fact extractor** with
no external XBRL library dependency. Design constraints (per approved plan):

- **No canonical mapping**: raw lexical values preserved exactly; `Decimal` only,
  never `float`.
- **Distinct duplicates**: every fact element gets a unique `fact_id`
  (content-hash + source ordinal).
- **No statement reconstruction**: presentation linkbase absent; not attempted.
- **No concept-name inference**: only Clark-notation QNames used.
- **Positional pairing**: `DescriptionOf{Concept}` <-> `{Concept}` by document order.
- **Count validation**: independent XML element count vs parsed count; mismatch
  raises `XBRLStructureError`.

### 23.2 Data Model (frozen, slotted dataclasses)

| Class | Purpose |
|---|---|
| `DimensionMember` | dimension_qname, member_qname (explicit), typed_value (typed) |
| `Context` | entity, period (instant/duration/forever), dimensions[], fingerprint |
| `Unit` | simple (measures[]) or divide (numerator/denominator), fingerprint |
| `RawFact` | fact_id, concept_qname, raw_value, interpreted_value (Decimal), context_ref, unit_ref, decimals, scale, sign, nil, dimensions, lexical_negative, source_ordinal, raw_xml_snippet |
| `FactExtractionResult` | filing_id, contexts[], units[], facts[], validation |
| `ExtractionValidation` | xml_context_count, xml_unit_count, xml_fact_count, mismatches[] |

**Fingerprints**: transparent canonical tuple + SHA-256 hex (auditable).  
**fact_id**: `sha256(filing_id|concept_qname|context_ref|unit_ref|decimals|scale|sign|raw_value|source_ordinal)[:16]` (ordinal disambiguates template repetitions).

### 23.3 Generic Layer (src/xbrl/*)

| Module | Responsibility |
|---|---|
| `loader.py` | strict XML load, namespace map extraction (regex fallback for xmlns) |
| `contexts.py` | parse contexts; extract typedMember **child element text** as typed_value |
| `units.py` | parse simple/divide units |
| `facts.py` | extract facts, resolve context/unit refs, compute interpreted_value |
| `fact_engine.py` | orchestrate + independent count validation |
| `models.py` | core dataclasses + fingerprint/fact_id helpers |
| `errors.py` | XBRLParseError, XBRLStructureError |

### 23.4 NSE Adapter (src/xbrl/adapter/nse.py)

Captures NSE-observed conventions **without semantic resolution**:

| Convention | Recording |
|---|---|
| Domain-axis line items | `line_item_group_key` = (concept, domain axis); `line_item_index` = doc-order |
| RPT template repetition | `rpt_template_repetition` = max line count per (concept, axis) |
| DescriptionOf pairing | `description_fact_ordinal` = ordinal of paired numeric fact (same context) |
| Context-ID families | `context_id_families` = One/Four/I/D prefix conventions |
| Axis sets | `axis_sets` = 16 axes per filing (identical across TCS/LT/ITC) |

Output: `NSEExtraction` with per-fact `NSEFactView` + `conventions` dict.

### 23.5 Critical Correction: Phase 2B "Empty ExplicitMember" Finding

**Phase 2B report (sections 14, 15) stated**: line items use "empty `xbrldi:explicitMember`"
elements with positional pairing under identical fingerprints.

**Phase 2C engine discovery**: the raw XML actually uses **`xbrldi:typedMember`**
elements with the value in a **child domain element**:

```xml
<xbrldi:typedMember dimension="in-capmkt:OtherCurrentLiabilitiesAxis">
  <in-capmkt:OtherCurrentLiabilitiesDomain>OtherCurrentLiabilitiesDomain1</in-capmkt:OtherCurrentLiabilitiesDomain>
</xbrldi:typedMember>
```

The Phase 2B recon layer dropped these typed values (read `dim_elem.text` which
is `None` for typedMember), so it recorded them as "empty member" and the
fingerprints collapsed to "semantic duplicates under identical fingerprint".

**Corrected truth**:
- Every line item has a **distinct typed value** (`OtherCurrentLiabilitiesDomain1/2/3...`).
- Fingerprints are distinct per line item (typed value included).
- The 360 "exact duplicate groups" in TCS standalone and 322 in LT standalone
  were **artifacts of dropped typed values** -- the true structure has one
  context per line item with distinct domain values.
- The `DescriptionOf{Concept}` <-> `{Concept}` pairing is **positional by document
  order** (ordinal N pairs with N+1) because the context IDs match
  (`I_OtherCurrentLiabilities1` contains both facts) and now share the same
  fingerprint (typed value identical per pair).

**Impact on adapter**: line-item grouping now uses typed-member domain axes
(`_domain_axis_of` -> (concept, axis)); exact-duplicate signature retained but
no true exact duplicates remain in the corpus (all fingerprints distinct).

### 23.6 Count Validation Baseline (all pass)

| Specimen | Engine Facts | Contexts | Units | Arelle undefinedFacts |
|---|---|---|---|---|
| TCS Consolidated | 432 | 84 | 3 | 864 |
| TCS Standalone | 11,611 | 3,172 | 3 | N/A |
| LT Standalone (Rev) | 9,737 | 2,409 | 3 | N/A |
| LT Consolidated | 501 | 126 | 3 | N/A |
| ITC Consolidated | 398 | 66 | 2 | N/A |

Arelle counts differ because it marks all facts as "undefined" without the
taxonomy; see section 23.8.

### 23.7 Test Suite

- **Phase 1+2A+2B+2C**: 205 tests pass (168 Phase 2B + 25 fact engine + 12 adapter)
- **Stress cases covered**: 22 (facts engine) + 9 (adapter) = 31
- **Zero `float(` in `src/xbrl/`**: verified by AST scan
- **All counts match Phase 2B baseline**: verified

### 23.8 Arelle Referee (non-blocking)

Per approved plan: Arelle as independent validator in separate Python 3.11 env.

| Attempt | Result |
|---|---|
| PyPI `arelle==2.2` (Python 3.11) | Import fails: `collections.MutableSet` removed in 3.10 |
| Official GitHub `arelle-release` (Python 3.11) | Imports OK; loads instances; **facts to undefinedFacts** (taxonomy URL not available) |

Full outcome recorded at `data/scratch/arelle2/Arelle_referee_outcome.md`.

### 23.9 Files Added/Modified (Phase 2C)

```
src/xbrl/models.py           # core data models
src/xbrl/contexts.py         # context parser (fixed typedMember extraction)
src/xbrl/units.py            # unit parser
src/xbrl/facts.py            # fact extractor
src/xbrl/fact_engine.py      # orchestrator + count validation
src/xbrl/adapter/nse.py      # NSE adapter layer
src/xbrl/adapter/__init__.py # adapter package
src/xbrl/__init__.py         # updated exports
tests/test_fact_engine.py    # 25 stress tests
tests/test_nse_adapter.py    # 12 adapter tests
tests/fixtures/xbrl/synthetic/*.xml  # 6 synthetic fixtures
docs/xbrl_reconnaissance.md  # this section added
```

---
*Report generated by Phase 2C fact engine; all numeric interpretation uses `decimal.Decimal`.*
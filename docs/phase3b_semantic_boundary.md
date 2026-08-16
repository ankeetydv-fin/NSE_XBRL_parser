# Phase 3B — Semantic Boundary Report

**Status**: Documentation complete. No production code written; `src/` untouched.
**Date**: 2026-08-16
**Related docs**: `phase3b_reconnaissance.md` (investigation narrative), `phase3c_taxonomy_contract.md` (Phase 3C contract).

---

## 1. Scope and specimen inventory

Read-only analysis of the five approved real specimens (sha256-pinned, committed fixtures):

| Filing | Facts | Contexts | Units | Unique concepts (QName local names) |
|---|---|---|---|---|
| `tcs_consolidated.xml` | 432 | 84 | 3 | 253 |
| `tcs_standalone.xml` | 11,611 | 3,172 | 3 | 257 |
| `lt_consolidated.xml` | 501 | 126 | 3 | 257 |
| `lt_standalone_revision.xml` | 9,737 | 2,409 | 3 | 273 |
| `itc_consolidated.xml` | 398 | 66 | 2 | 253 |
| **Total** | **22,679** | **5,857** | **14** | union: 273 |

Namespace proof: **all 22,679 facts carry concept QNames in the single official
namespace** `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt` (verified per
specimen: 432/11,611/501/9,737/398). No filer-extension concepts exist in any
specimen. All five reference the entry schema
`in-capmkt-ent-2026-01-31.xsd` (namespace base `http://www.sebi.gov.in/xbrl/2026-01-31/`).

---

## 2. Cross-company concept differences (consolidated filings)

Three directly comparable consolidated Q4 FY2026 filings (TCS, LT, ITC):

- **250 of 257** concepts identical across all three companies.
- Union of all concepts across the three: **257**.

### All 7 differences (verified set arithmetic, `verify_common.py`)

| # | Concept | TCS | LT | ITC | Class |
|---|---|---|---|---|---|
| 1 | `DisclosureOfNotesOnFinancialResultsExplanatoryTextBlock` | absent | present | present | conditional notes block |
| 2 | `DisclosureOfNotesOnSegmentsExplanatoryTextBlock` | absent | present | present | conditional notes block |
| 3 | `InterSegmentRevenue` | absent | present | present | single-segment company |
| 4 | `DisclosureOfNotesOnAssetsAndLiabilitiesExplanatoryTextBlock` | present | present | absent | conditional notes block |
| 5 | `DebtEquityRatio` | present | present | absent | conditional ratio disclosure |
| 6 | `DebtServiceCoverageRatio` | present | present | absent | conditional ratio disclosure |
| 7 | `InterestServiceCoverageRatio` | present | present | absent | conditional ratio disclosure |

- **TCS-only**: none. **LT-only**: item 4. **ITC-only**: none.
- TCS missing 3 (items 1–3); ITC missing 3 (items 5–7); LT missing 0.

**Classification (evidence-based, not authoritative)**:
- Items 1–3 are consistent with TCS's observed single-segment reporting
  (`DescriptionOfSingleSegment` in standalone; no `ReportableSegmentsAxis`
  usage in consolidated). **OBSERVED** fact; the *cause* is classified
  **UNKNOWN** (the SEBI template rule that decides inclusion is external to
  the instance — see §7).
- Items 4–7 are presence/absence of conditional disclosure blocks
  (`ExplanatoryTextBlock`, ratio disclosures). **OBSERVED** per filing;
  applicability rule **UNKNOWN** (external template logic).

---

## 3. Consolidated vs standalone QName inventories

Per-company comparison of unique concept QName sets (instance-derived, `inventory_qname.py`).

### TCS: consolidated 253 / standalone 257

**Consolidated-only (19)** — segment reporting + ownership attribution:

`ComprehensiveIncomeForThePeriodAttributableToOwnersOfParent`,
`ComprehensiveIncomeForThePeriodAttributableToOwnersOfParentNonControllingInterests`,
`DescriptionOfReportableSegment`, `InterestServiceCoverageRatio`,
`NetSegmentAssets`, `NetSegmentLiabilities`, `NonControllingInterest`,
`OtherUnallocableExpenditureNetOffUnAllocableIncome`,
`ProfitOrLossAttributableToNonControllingInterests`,
`ProfitOrLossAttributableToOwnersOfParent`, `SegmentAssets`,
`SegmentFinanceCosts`, `SegmentLiabilities`, `SegmentProfitBeforeTax`,
`SegmentProfitLossBeforeTaxAndFinanceCosts`, `SegmentRevenue`,
`SegmentRevenueFromOperations`, `UnAllocableAssets`, `UnAllocableLiabilities`

**Standalone-only (23)** — RPT detail block + governance/declaration block:

`AmountOfRelatedPartyTransaction`, `AmountOfRelatedPartyTransactionDuringTheReportingPeriod`,
`DescriptionOfSingleSegment`, `DetailsOfOtherRelatedPartyTransaction`,
`LatestDateOnWhichRelatedPartyTransactionsPolicyIsUpdated`, `NameOfCounterParty`,
`NameOfListedEntityOrSubsidiaryEnteringIntoTheTransaction`,
`NoteForNonApplicabilityOfTheDisclosureForTheDefaultOnLoansAndDebtSecuritiesToTheEntity`,
`PANOfCounterParty`, `PANOfListedEntityOrSubsidiaryEnteringIntoTheTransaction`,
`RelationshipOfTheCounterpartyWithTheListedEntityOrItsSubsidiary`,
`RemarksOnApprovalByAuditCommittee`, `TypeOfRelatedPartyTransaction`,
`ValueOfTheRelatedPartyTransactionAsApprovedByTheAuditCommittee`,
`WeDeclareThatTheAcceptanceOfFixedDepositsByTheBanksOrNonBankingFinanceCompanyAreAtTheTermsUniformlyApplicableOrOfferedToAllShareholdersOrPublic`,
`WeDeclareThatTheScheduledCommercialBankAsPerRBICircularRBIDBR20151619Dated03March2016HasAllowedAdditionalInterestOfOnePerCentPerAnnumOverAndAboveTheRateOfInterestMentionedInTheScheduleOfInterestRatesOnSavings`,
`WebsiteLinkForUpdatedRelatedPartyTransactionsPolicyOfTheCompany`,
`WhetherStatementOnDeviationOrVariationForProceedsOfPublicIssueOrRightIssueOrPreferentialIssueOrQIPEtcIsApplicableToTheCompanyForTheCurrentQuarter`,
`WhetherTheCompanyHasAnyRelatedParty`,
`WhetherTheCompanyHasEnteredIntoAnyRelatedPartyTransactionDuringThePeriod`,
`WhetherTheCompanyIsAHighValueDebtListedEntityAccordingTo1AOfRegulation15`,
`WhetherTheDisclosureForTheDefaultOnLoansAndDebtSecuritiesIsApplicableToTheEntity`,
`WhetherTheUpdatedRelatedPartyTransactionsPolicyHasBeenUploadedOnTheWebsiteOfTheCompanyInComplianceWithRegulation23`

### LT: consolidated 257 / standalone 273

**Consolidated-only (12)** — ownership attribution + balance-sheet line items:

`ComprehensiveIncomeForThePeriodAttributableToOwnersOfParent`,
`ComprehensiveIncomeForThePeriodAttributableToOwnersOfParentNonControllingInterests`,
`NonControllingInterest`, `ProfitOrLossAttributableToNonControllingInterests`,
`ProfitOrLossAttributableToOwnersOfParent`, `CurrentTaxAssets`,
`DeferredGovernmentGrantsCurrent`, `RegulatoryDeferralAccountCreditBalancesAndRelatedDeferredTaxLiability`,
`TotalOutstandingDuesOfCreditorsOtherThanMicroEnterpriseAndSmallEnterpriseNoncurrent`,
`TotalOutstandingDuesOfMicroEnterpriseAndSmallEnterpriseNoncurrent`,
`TradePayablesNoncurrent`, `TradeReceivablesNoncurrent`

**Standalone-only (28)** — RPT detail block (13, as TCS) + loans/ICD/advances
block (6) + governance/declaration block (9):

Loans block: `IfTheCompanyIsAHighValueDebtListedEntityAccordingTo1AOfRegulation15ThenWhetherComplyingWithProvisoToSubReguation9OfRegulation23`,
`InterestRateOfLoansOrInterCorporateDepositsOrAdvancesOrInvestments`,
`NatureOfTheLoansOrInterCorporateDepositsOrAdvancesOrInvestments`,
`PurposeForWhichTheFundsWillBeUtilisedByTheUltimateRecipientOfFundsForEndusage`,
`TenureOfLoansOrInterCorporateDepositsOrAdvancesOrInvestments`,
`TypeOfLoansOrInterCorporateDepositsOrAdvancesOrInvestmentsSecuredOrUnsecured`

(plus the 13 RPT concepts listed for TCS, `DescriptionOfSingleSegment`, and
the 8 governance/declaration concepts: 5 `Whether*`, 1 `NoteForNonApplicability*`,
2 `WeDeclareThat*`).

### Classification

- **Segment block** appears only in consolidated (both companies); **RPT
  detail block** appears only in standalone (both companies); **loans/ICD
  block** only in LT standalone (LT is a high-value debt listed entity;
  TCS reports `WhetherTheCompanyIsAHighValueDebtListedEntity...` with
  N/A-style answers — see §7).
- Balance-sheet granularity (`TradePayablesNoncurrent`,
  `TotalOutstandingDuesOfMicroEnterpriseAndSmallEnterpriseNoncurrent`, …)
  exists only in LT's consolidated quarterly filing; the quarterly
  consolidated filings of TCS/ITC do **not** carry `TotalAssets`,
  `TotalLiabilities`, or non-current receivable/payable line items.
- **ITC cannot be classified**: no standalone ITC specimen exists in the
  corpus. Its consolidated-vs-standalone inventory is **UNKNOWN** (corpus gap).

---

## 4. Instance-derivable vs taxonomy-dependent

### 4.1 INSTANCE-DERIVABLE (deterministic, no external knowledge)

| Information | Evidence |
|---|---|
| Fact value (lexical, byte-exact) + `decimals` | 22,679 facts, e.g. `<in-capmkt:RevenueFromOperations contextRef="OneD" decimals="-7" unitRef="INR">706980000000</...>` |
| Unit semantics (measure, divide structure) | `INR`, `pure`, `INRPerShare` = divide(INR, shares) |
| Period semantics (dates, duration/instant, year alignment) | `OneD` 2026-01-01→03-31, `FourD` 2025-04-01→2026-03-31, `OneI` 2026-03-31, `PY_I` 2025-03-31, `_PY1/_PY2` suffixes, PY dates embedded |
| Entity | `scheme="http://www.sebi.gov.in/in-capmkt/ScripCode"`: TCS `532540`, LT `500510`, ITC `500875` |
| Dimensions | all in `scenario` (0 `segment` in real corpus); 266 explicit-member, 5,571 typed-member facts; axis/member QNames verbatim; typed XML verbatim |
| Concept identity & presence | QName sets per filing (§2, §3); all facts in official namespace |
| Precision convention (per filing) | `decimals=-7` (TCS), `-5` (LT, ITC), `INF` (EPS/identifiers) |
| Filing conventions | context-ID families, RPT PY-instant quirk, lexical negativity (e.g. `DeferredTax` = `-2540000000`) |
| Provenance | sha256, filing metadata, source URL, snippet indexes (Phase 2D/3A) |
| Absence | concept absent from a filing (e.g. `InterSegmentRevenue` in TCS) |

### 4.2 TAXONOMY-DEPENDENT (requires official taxonomy; absent from all five instances)

| Information | Required artifact | Observed absence |
|---|---|---|
| English labels | label linkbase | 0 `link:labelLink` in all files |
| Definitions | definition linkbase | 0 `link:definitionLink` |
| Datatype (itemType) | schema | no type info in instance |
| Declared period type | schema `periodType` | not authoritative from usage |
| Balance (debit/credit) | schema `balance` | absent; `DeferredTax` sign unclassifiable |
| Presentation hierarchy / statement placement | presentation linkbase + roles | 0 `link:presentationLink`; `in-capmkt-roles` namespace unused (0 element occurrences) |
| Calculation relationships | calculation linkbase | 0 `link:calculationLink` |
| Dimension/domain semantics | definition linkbase | `RelatedPartyTransactionDomain1` meaning undefined in instance |
| References (Ind AS, Sch. III) | reference linkbase | absent |
| Abstract concepts / role URIs | schema abstracts + roles | unused in instances |
| Unit validity constraints | schema unitType restrictions | only observed usage, not declared constraints |

Also declared-but-unused namespaces (0 element occurrences in all five files)
prove the taxonomy is a separate artifact: `num`, `nonnum`, `negated`, `net`,
`xbrldt`, `in-capmkt-roles`, `in-capmkt-types`.

---

## 5. Taxonomy availability investigation

Probes executed **2026-08-16** (UTC timestamps, `curl -s -o NUL -w '%{http_code}'`,
browser UA):

| # | URL | Status | Timestamp (UTC) |
|---|---|---|---|
| 1 | `https://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt-ent-2026-01-31.xsd` | **530** | 2026-08-16T15:46:22Z |
| 2 | `https://www.sebi.gov.in/sebi_data/statistics/XBRL/MFTaxonomy.html` | 200 | 2026-08-16T15:46:23Z |
| 3 | `https://www.sebi.gov.in/` | 200 | 2026-08-16T15:46:24Z |
| 4 | `https://www.sebi.gov.in/financial-reporting/xbrl.html` | 404 | 2026-08-16T15:46:24Z |
| 5 | `https://www.nseindia.com/companies-listing/corporate-filings-announcements` | 200 | 2026-08-16T15:46:24Z |
| 6 | `https://nsearchives.nseindia.com/corporate/ixbrl/INTEGRATED_FILING_TCS_29052026_145543_15022025_iXBRL_WEB.html` | 404 | 2026-08-16T15:46:25Z |

(URL 1 was also probed earlier in the session via the webfetch tool with the
same 530 result; URL 2's content shows only the 2010 Mutual Fund taxonomy;
URLs 5–6 are the known NSE corporate-filings / iXBRL HTML entry points —
the 404 on 6 is the guessed sample URL, real iXBRL URLs exist with
non-guessable identifiers.)

**530 analysis**: 530 is the Cloudflare "origin unreachable" response.
sebi.gov.in is served behind Cloudflare; the canonical taxonomy URI space
(`/xbrl/<version>/…`) is **not publicly served**. Findings across official
channels:

- SEBI's only public XBRL page: MF taxonomy 2010 (URL 2). No `in-capmkt`
  taxonomy page.
- NSE website: serves rendered artifacts only — iXBRL HTML filings
  (`nsearchives.nseindia.com/corporate/ixbrl/…_iXBRL_WEB.html`) and a
  server-side "Convert XBRL into Excel" feature on corporate-filings pages.
  No static taxonomy download.
- Filer channel (official distribution): the taxonomy is distributed through
  the exchanges' listing centers — BSE's official "Integrated Filing
  (Finance)_Ind AS" Excel utility (embeds the taxonomy; official manual
  mirrored at tradewings.in, 2025-08) and the filer package
  "Taxonomy Integrated filing finance (IndAS).zip" whose `catalog.xml`
  contains `<rewriteURI rewritePrefix="../" uriStartString="http://www.sebi.gov.in/xbrl/2025-01-31/"/>`
  (Arelle practitioner reports, 2025) — i.e. the official URI space is served
  *from the package*, not from sebi.gov.in.
- Version drift: current filer-facing version is `in-capmkt 2026-02-28`
  (per vendor literature, 2026-06); our specimens pin `2026-01-31`.

**Conclusion**: not downloadable from any public official URL as of
2026-08-16. Obtainable only via filer-channel packages (exchange listing
centers), an official request to SEBI/NSE, or a sha256-pinned copy of the
same package from practitioners. Phase 3C is therefore gated on acquisition
+ verification (see `phase3c_taxonomy_contract.md`).

---

## 6. Semantic-state model: OBSERVED / ABSENT / UNKNOWN / NOT_APPLICABLE

Every attribute of a concept or fact carries exactly one state. States are
**derived, never guessed**; transitions are mechanical.

| State | Definition | Examples | Transition rule |
|---|---|---|---|
| **OBSERVED** | Directly read from ≥1 official specimen instance (provenance: filing + fact ID + snippet) | value, unit, decimals, period dates, dimension QNames, concept presence, precision convention | Only source: instance evidence (Phase 3A/2D pipeline). Survives taxonomy import unchanged. |
| **ABSENT** | Concept/attribute known to the corpus universe but not present in this specific filing (or attribute not present on this element) | `InterSegmentRevenue` in TCS consolidated; `decimals` on text facts | Absence is data: set membership per filing. New specimen may move it to OBSERVED. |
| **UNKNOWN** | Information exists in principle but is not derivable from the instance and has not been obtained from an approved source | English labels, balance, declared period type, datatype, statement placement, calculation relationships, dimension semantics, cause of conditional presence | Only source: taxonomy import (Phase 3C) — and only via the manifest-verified package (§7 of contract). Until then: verbatim `UNKNOWN`. |
| **NOT_APPLICABLE** | Attribute cannot meaningfully apply to this concept/fact class | `balance` on text-block concepts; per-share unit on instant balance-sheet facts; `decimals` semantics on `INF`/text; unit on nil facts | Determined by OBSERVED structure only (e.g. value class), never by taxonomy inference. |

**Boundary rule**: a field may be promoted UNKNOWN → OBSERVED-equivalent only
by the taxonomy import path with manifest provenance. A field may never be
demoted to OBSERVED by inference, by local-name reading, by LLM, or by any
unofficial mapping. Guessing is structurally impossible in this model
because UNKNOWN has no value slot, only a state slot.

---

## 7. Cross-check against existing architecture

| Layer | Commitment | Conformance |
|---|---|---|
| Phase 2C `RawFact`/`RawContext`/`RawUnit` (models.py) | byte-exact lexical values, verbatim QNames, attribute surface (contextRef/decimals/unitRef only) | §4.1 matches exactly; no `scale`/`sign` found (22,679/22,679) |
| Phase 2D resolver (ResolvedFact/ResolvedContext/ResolvedExtraction) | period classification, dimensions (scenario/segment), snippet provenance | census 5,857 contexts, 266 explicit + 5,571 typed members, all scenario |
| Phase 3A evidence (`FinancialFactEvidence`, `FilingMetadata`) | deterministic, one-to-one with instances, fingerprint-stable | fact counts 432/11,611/501/9,737/398 reproduced byte-identical in §1 |
| Phase 3B (this doc) | semantic states, boundary, inventory proof | no production code; scripts recorded in `data/scratch/phase3b/` (gitignored, `.gitignore:5`) |
| Phase 3C (contract only) | registry + manifest + import gates | defined in `phase3c_taxonomy_contract.md`; NOT implemented |

Investigation scripts (recorded separately from production code, read-only,
run from temp):
`data/scratch/phase3b/{recon_surface,recon_inventory,recon_standalone,recon_details,inventory_qname,verify_common}.py`.

**Open items / unresolved ambiguity**:
1. ITC has no standalone specimen — consolidated-vs-standalone inventory for
   ITC is unclassifiable (corpus gap; not an error).
2. The *cause* of conditional concept presence (single-segment, high-value
   debt entity, notes-block applicability) is UNKNOWN — the SEBI template
   rules are external; instance shows only OBSERVED presence/absence.
3. LT `lt_standalone_revision.xml` is a *revision* filing; whether its 273
   vs TCS 257 standalone concepts reflect template-version or
   company-specific differences is UNKNOWN without the taxonomy.
4. Taxonomy version drift (2026-01-31 vs 2026-02-28): no official
   changelog located; filers may pin either — registry must pin per filing
   (contract §3).
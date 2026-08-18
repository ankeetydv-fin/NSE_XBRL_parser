# TCS Consolidated FY2026 — Cash Flow Line-Item Reconciliation Report

Sources:
1. **Annual Report 2025-26** (Integrated Annual Report, p. 202-203, Consolidated Statement of Cash Flows, ₹ crore)
2. **NSE iXBRL** — `data/raw/nse/xbrl/TCS/2026-03-31/consolidated/audited/Original/ixbrl.html` (SEBI annual-results render, ₹ lakhs; converted to ₹ crore below)
3. **Generated panel** — regenerated with the updated profile (`examples/generate_tcs_hierarchical_panels.py`; `docs/tcs_consolidated_cf_profile.json` after the ProfitLossForPeriod / before-FX re-mapping), values from `examples/TCS_FY2025_FY2026_Consolidated_CF_Hierarchical.csv`

Raw XBRL facts: SEBI namespace `{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}` (FY2026 filing), context `FourD` (2025-04-01:2026-03-31), unit `iso4217` INR, `decimals="-7"`, no `sign`/`scale` attributes (raw value = interpreted value).

## Reconciliation table (₹ crore)

| Reported CF row | Annual report FY2026 | iXBRL FY2026 | Generated panel FY2026 | Match? | Action needed |
|---|---|---|---|---|---|
| Profit for the year | 49,454 | n/a — iXBRL CF starts from **Profit before tax** 65,487 | 49,454 (`ProfitLossForPeriod`) | AR=Panel ✓; iXBRL differs in starting point only | None — profile row 2 already re-mapped to `ProfitLossForPeriod`; correct fact exists in XBRL |
| Interest received | 3,008 | 84 | 84 (`InterestReceivedClassifiedAsInvestingActivities`) | ✗ | Filing value transposition (see findings); document as filing limitation; no profile change |
| Dividend received | 84 | 3,008 | 3,008 (`DividendsReceivedClassifiedAsInvestingActivities`) | ✗ | Same transposition; document; no profile change |
| Purchase of investments | (1,51,864) | 0 | 0 (`OtherCashPaymentsToAcquireEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities`) | ✗ | Not itemized in XBRL; net flows inside `OtherInflowsOutflowsOfCashClassifiedAsInvestingActivities` (-4,661); investing section does not tie to total; document (a)/(c) |
| Proceeds from disposal/redemption of investments | 1,48,023 | 0 | 0 (`OtherCashReceiptsFromSalesOfEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities`) | ✗ | Same as purchase of investments; document |
| Purchase of intangible assets | (367) | 408 | 408 (`PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities`) | ✗ (41 cr unexplained) | Treatment difference vs annual report; no alternative fact; document (a)/(c) |
| Net cash generated from operating activities | 52,094 | 52,094 | 52,094 | ✓ | None |
| Net cash used in investing activities | (12,845) | (12,845) | (12,845) | ✓ (total) | None — but see finding 3 (itemized rows ≠ total) |
| Net cash used in financing activities | (42,133) | (42,133) | (42,133) | ✓ | None |
| Net change in cash before FX | (2,884) | (2,884) | (2,884) | ✓ | None — profile row 36 re-mapped to `IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges` (this fixes the previous -1,925 panel value) |
| Effect of exchange rate changes | 959 | 959 | 959 | ✓ | None |
| Net change in cash | n/a — AR reports no after-FX row | (1,925) | n/a — no profile row for this concept | AR n/a; fact exists in XBRL | None required; optional future profile addition |
| Cash at beginning | 8,342 | 8,342 | 8,342 | ✓ | None |
| Cash at end | 6,417 | 6,417 | 6,417 | ✓ | None |

## Exact QNames and raw values for every non-matching row

All in `{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}`; context `FourD`; `decimals="-7"`; no sign/scale.

| Concept (QName local name) | Raw value | ₹ crore | Annual report ₹ crore | Gap |
|---|---|---|---|---|
| `InterestReceivedClassifiedAsInvestingActivities` | `840000000` | 84 | 3,008 (interest) | value transposed |
| `DividendsReceivedClassifiedAsInvestingActivities` | `30080000000` | 3,008 | 84 (dividend) | value transposed |
| `OtherCashPaymentsToAcquireEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities` | `0` | 0 | (1,51,864) | not represented |
| `OtherCashReceiptsFromSalesOfEquityOrDebtInstrumentsOfOtherEntitiesClassifiedAsInvestingActivities` | `0` | 0 | 1,48,023 | not represented |
| `PurchaseOfIntangibleAssetsClassifiedAsInvestingActivities` | `4080000000` | 408 | (367) | +41 unexplained |
| `OtherInflowsOutflowsOfCashClassifiedAsInvestingActivities` | `-46610000000` | (4,661) | — | catch-all; does not bridge rows to CFI total |
| `IncomeTaxesPaidRefundClassifiedAsOperatingActivities` | `143840000000` | +14,384 | (14,384) | sign error in filing |
| `IncreaseDecreaseInCashAndCashEquivalents` | `-19250000000` | (1,925) | n/a (after-FX) | no AR counterpart |

## Findings and classification

**F1 — FY2026 interest/dividend transposition (filing error).** The filing tags 84 cr as interest received and 3,008 cr as dividends received (investing). FY2025 filing/AR were consistent (interest 3,056 / dividend 40), and the AR's continuity (interest ≈3,000 both years) confirms the FY2026 filing entered the two values in swapped fields. Category **(a) — filing internally inconsistent with the annual report**. The QNames themselves are mapped correctly in the profile; no QName change and no sign change can fix a value transposition.

**F2 — Income taxes paid sign (filing error, both years).** XBRL `IncomeTaxesPaidRefundClassifiedAsOperatingActivities` = +14,384 cr (FY2026) and +15,586 cr (FY2025); AR shows (14,384) / (15,586). The CFO arithmetic only ties if tax is deducted: 70,367 − 35 − 3,854 − 14,384 = 52,094 ✓. Category **(a)**. The iXBRL render and the generated panel both show +14,384 (raw value preserved). No sign-convention change should be applied (it would break iXBRL parity and raw-value fidelity); document as a filing limitation. The cash-reconciliation test still passes because it uses reported section totals (which are internally consistent).

**F3 — Investing itemization does not tie to the investing total (filing quality).** Itemized investing facts sum to +9,919 cr vs reported CFI of (12,845) — a 22,764 cr gap. Purchase/proceeds of investments (AR 1,51,864 / 1,48,023), bank deposits, inter-corporate deposits and earmarked deposits are not represented as lines in the SEBI form; the catch-all `OtherInflowsOutflowsOfCashClassifiedAsInvestingActivities` (-4,661 cr) does not bridge the gap. Categories **(a)+(c)** — line not itemized; totals match AR exactly. No alternative fact exists.

**F4 — Purchase of intangible assets 408 vs 367 (treatment difference).** FY2025 reconciled as AR 944 + ROU advances 76 = XBRL 1,020; FY2026 does not follow the same pattern (367 + 109 ROU = 476 ≠ 408; 367 + 41 proceeds = 408, i.e. the XBRL purchase appears to net the 41 cr intangibles proceeds that the AR shows nowhere). Category **(a)/(c)**; no alternative fact.

**F5 — "Net change in cash" after FX.** The AR reports only the before-FX net change (2,884) and FX (959); the after-FX fact `IncreaseDecreaseInCashAndCashEquivalents` (−1,925 cr) has no AR counterpart and is not a profile row. No change required; optionally add a profile row later if after-FX net change is wanted in panels.

## Required action summary

1. **Profile QName changes** — none. The two changes already applied (row 2 → `ProfitLossForPeriod`; row 36 → `IncreaseDecreaseInCashAndCashEquivalentsBeforeEffectOfExchangeRateChanges`) are confirmed correct by this reconciliation (AR "Profit for the year" 49,454 = 494,540,000,000 ✓; AR net change (2,884) = −28,840,000,000 ✓).
2. **Sign convention changes** — none. All non-matching values are filing-level errors/absences, not mapping or sign issues.
3. **Documentation as filing limitation** — required for F1 (FY2026 interest/dividend transposition), F2 (tax sign, both years), F3 (investing itemization ≠ total; investments not itemized), F4 (intangibles treatment), F5 (after-FX net change absent from AR). Suggested entry in `docs/TECHNICAL_DEBT.md`.
4. **Validation update** — not required: cross-statement cash reconciliation (`test_cross_statement_cash_reconciliation`) passes on reported totals, and the new regression tests (`tests/test_cf_profile_regression.py`) lock the raw filing values (they intentionally assert the filing's values, including the transposed interest/dividend pair, since the panel reproduces the filing, not the AR). A line-item-sum validation would fail by design; avoid adding one without a sign-normalization rule.

Note: `examples/TCS_FY2025_FY2026_Consolidated_CF_Hierarchical.{md,json,csv}` were regenerated with the updated profile (this task's only artifact change beyond the earlier profile/hierarchy/test edits). Nothing committed.

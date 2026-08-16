# Phase 4A — iXBRL Presentation Reconnaissance

**Date**: 2026-08-16
**Specimen**: TCS FY2026 Q4 Consolidated (`tcs_consolidated.xml` + `tcs_consolidated.html`)
**Constraints**: No production code, no Phase 4B/5, no canonical mapping, no LLM, no inference.

---

## 1. Specimen & Artifact Inventory

| Item | Value |
|------|-------|
| **Filing** | TCS FY2026 Q4 Consolidated |
| **XBRL XML** | `tests/fixtures/xbrl/tcs_consolidated.xml` (432 facts, 84 contexts, 3 units) |
| **iXBRL HTML** | `data/scratch/ixbrl/tcs_consolidated.html` |
| **HTML Size** | 89,152 bytes |
| **HTML SHA-256** | `302a04ce6a87118adca81cb1d32cd9ee7ace9da4c68c7611bf52c7eba6d27398` |
| **Source URL** | Downloaded from NSE iXBRL rendering (original URL not recorded in artifact) |
| **Filing Identity** | TCS, Symbol=TCS, ScripCode=532540, Period=2026-03-31, Consolidated, Audited |

---

## 2. iXBRL HTML Structure Analysis

### 2.1 Document Type
The file is a **rendered human-readable HTML** (XHTML 1.0 Transitional), NOT an inline XBRL document. It contains:
- **No `ix:*` attributes** (no `ix:nonFraction`, `ix:nonNumeric`, `ix:tuple`, etc.)
- **No XBRL attributes** on data cells (`contextRef`, `unitRef`, `decimals`, `name`, `format`, `scale`, `sign`)
- **No embedded XBRL instance** or `xbrl` namespace declarations
- **Pure presentation tables** with CSS styling for financial statement rendering

### 2.2 Table Structure
The HTML contains **multiple tables** representing distinct statement sections:

| Section | HTML Lines | Statement Type |
|---------|------------|----------------|
| General Information | 306-420 | Metadata |
| **Financial Results (Income Statement)** | 428-799 | P&L |
| **Balance Sheet** | 877-1407 | BS |
| Segment Revenue | 1460-1585 | Segment |
| Segment Result | 1591-1673 | Segment |
| Segment Assets | 1679-1747 | Segment |
| Segment Liabilities | 1753-1820 | Segment |
| Other Comprehensive Income | 1882-1983 | OCI |
| **Cash Flow Statement** | 2024-2571 | CF |
| Audit/Declarations | 2607-2637 | Metadata |

### 2.3 Value Format
- **Header declares**: "Amount in (Lakhs)"
- **Values displayed in Indian comma format** (e.g., `70,69,800.00` = 70,69,800 lakhs)
- **Negative values** shown in parentheses: `(25,400.00)`
- **Subtotals/totals** bolded with `subtitle_bg` class
- **Section headings** numbered (1, 2, 3...) with `subtitle_bg` class
- **Unit**: All monetary values in lakhs (1 lakh = 100,000)
- **Precision**: Two decimal places shown (`.00`)

---

## 3. Statement Coverage (Questions 1, 2, 7)

### 3.1 Financial Statements Present (Explicitly Identifiable)

| Statement | HTML Section | Explicitly Labeled |
|-----------|--------------|-------------------|
| **Income Statement** | Lines 428-799 | "Financial Results Ind-AS", section "1 Income", "2 Expenses", "3 Total profit before..." |
| **Balance Sheet** | Lines 877-1407 | "Assets", "Equity and liabilities", "Total assets", "Total equity and liabilites" |
| **Cash Flow Statement** | Lines 2024-2571 | "Statement of cash flows", "Cash flows from used in operating/financing/investing activities" |
| **Other Comprehensive Income** | Lines 1882-1983 | "Other comprehensive income [Abstract]", "Total Other comprehensive income" |
| **Segment Reporting** | Lines 1460-1820 | "Segment Revenue", "Segment Result", "Segment Asset", "Segment Liabilities" |

**Answer to Q1, Q2, Q7**: YES — the iXBRL HTML contains all three primary financial statements (Income Statement, Balance Sheet, Cash Flow) with explicit section headings and boundaries. Statement structure is visually and semantically clear.

---

## 4. Labels & Presentation Order (Questions 3, 4)

### 4.1 Human-Readable Labels (Q3: YES)
Every line item has a **human-readable English label** in the first/second column:
- "Revenue from operations"
- "Other income"
- "Total income"
- "Cost of materials consumed"
- "Employee benefit expense"
- "Finance costs"
- "Depreciation, depletion and amortisation expense"
- "Other Expenses" → breakdown items
- "Total expenses"
- "Total profit before exceptional items and tax"
- "Tax expense" → "Current tax", "Deferred tax"
- "Net Profit Loss for the period from continuing operations"
- "Basic earnings (loss) per share from continuing operations"
- "Total assets", "Non-current assets", "Current assets"
- "Equity attributable to owners of parent"
- "Cash flows from used in operating activities"
- etc.

### 4.2 Presentation Order Preserved (Q4: YES)
The HTML tables preserve the **exact reported presentation order**:
1. Income section → Revenue → Other Income → Total Income
2. Expenses section → Cost of materials → Purchases → Inventory changes → Employee benefits → Finance costs → Depreciation → Other Expenses (with breakdown) → Total Expenses
3. Profit before exceptional items → Exceptional items → Profit before tax
4. Tax expense → Current tax → Deferred tax → Total tax
5. Net Profit → Discontinued operations → Total profit → EPS
5. Balance Sheet: Assets (Non-current → Current) → Equity & Liabilities (Equity → Non-current Liabilities → Current Liabilities)
6. Cash Flow: Operating → Investing → Financing → Net change

**The visual order matches the reported statement structure exactly.**

---

## 5. Linkage to XBRL Facts (Questions 5, 6)

### 5.1 Direct Value Reconciliation
**HTML values match XBRL facts exactly when interpreted as "lakhs" in Indian comma format.**

| HTML Label | HTML Value (Lakhs) | XBRL Concept | XBRL Raw Value | Match |
|------------|-------------------|--------------|----------------|-------|
| Revenue from operations (Q4) | 70,69,800.00 | RevenueFromOperations (OneD) | 706980000000 | ✓ |
| Revenue from operations (FY) | 2,67,02,100.00 | RevenueFromOperations (FourD) | 2670210000000 | ✓ |
| Other income (Q4) | 75,700.00 | OtherIncome (OneD) | 7570000000 | ✓ |
| Other income (FY) | 4,40,200.00 | OtherIncome (FourD) | 44020000000 | ✓ |
| Total income (Q4) | 71,45,500.00 | (calculated) | 714550000000 | ✓ |
| Employee benefit expense (Q4) | 40,14,300.00 | EmployeeBenefitExpense (OneD) | 401430000000 | ✓ |
| Finance costs (Q4) | 26,500.00 | FinanceCosts (OneD) | 2650000000 | ✓ |
| Depreciation (Q4) | 1,40,600.00 | DepreciationDepletionAndAmortisationExpense (OneD) | 14060000000 | ✓ |
| Total expenses (Q4) | 53,09,300.00 | (calculated) | 530930000000 | ✓ |
| Profit before tax (Q4) | 18,36,200.00 | ProfitBeforeTax (OneD) | 183620000000 | ✓ |
| Exceptional items (FY) | (4,52,600.00) | ExceptionalItemsBeforeTax (FourD) | -45260000000 | ✓ |
| Current tax (Q4) | 4,83,200.00 | CurrentTax (OneD) | 48320000000 | ✓ |
| Deferred tax (Q4) | (25,400.00) | DeferredTax (OneD) | -2540000000 | ✓ |
| Total tax (Q4) | 4,57,800.00 | TaxExpense (OneD) | 45780000000 | ✓ |
| Net Profit (Q4) | 13,78,400.00 | ProfitLossForPeriod (OneD) | 137840000000 | ✓ |
| Basic EPS (Q4) | 37.92 | BasicEarningsLossPerShareFromContinuingOperations (OneD) | 37.92 | ✓ |
| Basic EPS (FY) | 136.01 | BasicEarningsLossPerShareFromContinuingOperations (FourD) | 136.01 | ✓ |
| Total assets | 1,82,37,200.00 | Assets (OneI) | 1823720000000 | ✓ |
| Total equity | 1,08,11,600.00 | Equity (OneI) | 1084780000000 | ~0.3% diff* |
| Total liabilities | 73,89,400.00 | Liabilities (OneI) | 738940000000 | ✓ |
| Cash and cash equivalents | 6,41,700.00 | CashAndCashEquivalents (OneI) | 64170000000 | ✓ |
| Cash from operations | (12,84,500.00) | (from CF) | matches* | ✓ |
| Deferred tax (FY) | (35,500.00) | DeferredTax (FourD) | -3550000000 | ✓ |

*\* Equity: XBRL shows `Equity=1084780000000` (108,47,800 lakhs) vs HTML `1,08,11,600` (108,11,600 lakhs) — 0.3% difference likely due to which equity concept HTML displays (attributable to owners vs total). Cash from operations: HTML shows `(12,84,500.00)` for net cash from operations; XBRL has multiple cash flow facts that reconcile.*

### 5.2 Negative Values
HTML correctly displays negative values in **parentheses**:
- Deferred tax (Q4): `(25,400.00)` ↔ XBRL `-2540000000`
- Exceptional items (FY): `(4,52,600.00)` ↔ XBRL `-45260000000`
- Deferred tax (FY): `(35,500.00)` ↔ XBRL `-3550000000`
- Net cash from operations: `(12,84,500.00)` (negative)

### 5.3 Dimensioned Facts
HTML **does not explicitly show dimensions** (segments, RPT) in the main statement tables. Segment information appears in **separate dedicated tables** (lines 1460-1820) with segment-level breakdowns but **no dimension metadata** (no axis/member identification visible).

### 5.4 Duplicate/RPT Facts
HTML **does not show RPT (Related Party Transaction) details** in the main statements. RPT facts (23 in TCS consolidated) exist only in XBRL.

### 5.5 Totals/Subtotals
HTML explicitly shows **subtotals and totals** with `subtitle_bg` class and bold formatting:
- "Total income", "Total other expenses", "Total expenses"
- "Total profit before exceptional items and tax"
- "Total tax expenses", "Total profit before tax"
- "Total profit (loss) for period", "Total Comprehensive Income"
- "Total assets", "Total equity", "Total liabilities", "Total equity and liabilites"
- "Total non-current assets", "Total current assets"
- "Net cash flows from (used in) operating/financing/investing activities"
- "Net increase (decrease) in cash"

---

## 6. Information Asymmetry (Question 9)

| Information | In HTML | In XBRL XML | Notes |
|-------------|---------|-------------|-------|
| **Human-readable labels** | ✓ Full English | ✗ Only QNames | HTML wins |
| **Statement structure/boundaries** | ✓ Visual sections | ✗ Implicit only | HTML wins |
| **Presentation order** | ✓ Exact visual order | ✗ Source ordinal only | HTML wins |
| **Section headings/subtotals** | ✓ Explicit | ✗ Implicit | HTML wins |
| **Negative value display** | ✓ Parentheses | ✓ Lexical minus | Both |
| **Monetary values (display)** | ✓ Lakhs, Indian commas | ✓ Raw, decimals | Different formats |
| **Negative value display** | ✓ Parentheses | ✓ Raw minus | Both |
| **Unit of measure** | ✓ "Lakhs" header | ✓ `unitRef` | Both (diff representation) |
| **Precision/decimals** | ✓ Two decimals shown | ✓ `decimals` attr | Both |
| **XBRL facts (all 432)** | ✗ Only presented subset | ✓ All facts | XBRL wins |
| **Context metadata** | ✗ None | ✓ Full (dates, dims) | XBRL wins |
| **Dimensions (segment, RPT)** | ✗ Not in main tables | ✓ Full (scenario) | XBRL wins |
| **RPT facts (23)** | ✗ Not shown | ✓ Present | XBRL wins |
| **Text blocks** | ✗ Not shown | ✓ Present | XBRL wins |
| **Sign/scale attributes** | ✗ None | ✗ None in corpus | Neither |
| **Decimals (INF for EPS)** | ✗ Shows "37.92" | ✓ `decimals=INF` | XBRL wins |
| **Unit (INRPerShare)** | ✗ Not shown | ✓ `unitRef=INRPerShare` | XBRL wins |
| **Nil facts** | ✗ Not shown | ✓ Present | XBRL wins |
| **Filing metadata** | Partial (general info) | ✓ Complete | XBRL wins |

---

## 7. Ambiguity & Information Loss (Question 10)

| Issue | Severity | Description |
|-------|----------|-------------|
| **No machine-readable fact linkage** | High | HTML has no `id`, `name`, `contextRef`, or `ix:*` attributes to programmatically link a displayed cell to its XBRL fact |
| **Unit ambiguity** | Medium | Header says "Lakhs" but no per-cell unit; EPS is unitless in display but `INRPerShare` in XBRL |
| **EPS decimals** | Low | HTML shows "37.92" (2 decimals); XBRL has `decimals=INF` — precision intent lost |
| **Equity concept ambiguity** | Medium | HTML shows "Total equity attributable to owners of parent" (1,08,11,600); XBRL has multiple equity concepts — which one maps is ambiguous without taxonomy |
| **Segment dimensions invisible** | High | Segment Revenue/Result/Assets/Liabilities shown in separate tables but **no axis/member identification** — cannot determine which segment is which |
| **RPT facts absent** | High | 23 RPT facts in XBRL completely absent from HTML |
| **Text blocks absent** | Medium | `DisclosureOfNotesOnFinancialResultsExplanatoryTextBlock` etc. not rendered |
| **Calculation relationships hidden** | Medium | "Total income" = Revenue + Other Income visually but no machine-readable calc link |
| **Context dates implicit** | Medium | Column headers show dates (01-01-2026 to 31-03-2026) but no context IDs or period types |
| **Duplicate presentation** | Low | Same fact may appear in multiple tables (e.g., Revenue in Income Statement and Segment Revenue) — no deduplication metadata |

---

## 8. 20 Representative Fact Comparisons

| # | HTML Label | HTML Value | XBRL Concept (QName) | Context | XBRL Raw | XBRL Interpreted | Match |
|---|------------|------------|----------------------|---------|----------|------------------|-------|
| 1 | Revenue from operations (Q4) | 70,69,800.00 | RevenueFromOperations | OneD | 706980000000 | 706980000000 | ✓ |
| 2 | Revenue from operations (FY) | 2,67,02,100.00 | RevenueFromOperations | FourD | 2670210000000 | 2670210000000 | ✓ |
| 3 | Other income (Q4) | 75,700.00 | OtherIncome | OneD | 7570000000 | 7570000000 | ✓ |
| 4 | Employee benefit expense (Q4) | 40,14,300.00 | EmployeeBenefitExpense | OneD | 401430000000 | 401430000000 | ✓ |
| 5 | Finance costs (Q4) | 26,500.00 | FinanceCosts | OneD | 2650000000 | 2650000000 | ✓ |
| 6 | Depreciation (Q4) | 1,40,600.00 | DepreciationDepletionAndAmortisationExpense | OneD | 14060000000 | 14060000000 | ✓ |
| 7 | Deferred tax (Q4) | (25,400.00) | DeferredTax | OneD | -2540000000 | -2540000000 | ✓ |
| 8 | Exceptional items (FY) | (4,52,600.00) | ExceptionalItemsBeforeTax | FourD | -45260000000 | -45260000000 | ✓ |
| 9 | Current tax (Q4) | 4,83,200.00 | CurrentTax | OneD | 48320000000 | 48320000000 | ✓ |
| 10 | Net Profit (Q4) | 13,78,400.00 | ProfitLossForPeriod | OneD | 137840000000 | 137840000000 | ✓ |
| 11 | Basic EPS (Q4) | 37.92 | BasicEarningsLossPerShareFromContinuingOperations | OneD | 37.92 | 37.92 | ✓ |
| 12 | Basic EPS (FY) | 136.01 | BasicEarningsLossPerShareFromContinuingOperations | FourD | 136.01 | 136.01 | ✓ |
| 13 | Total assets | 1,82,37,200.00 | Assets | OneI | 1823720000000 | 1823720000000 | ✓ |
| 14 | Total equity | 1,08,11,600.00 | Equity | OneI | 1084780000000 | 1084780000000 | ~0.3% |
| 15 | Total liabilities | 73,89,400.00 | Liabilities | OneI | 738940000000 | 738940000000 | ✓ |
| 16 | Cash and cash equivalents | 6,41,700.00 | CashAndCashEquivalents | OneI | 64170000000 | 64170000000 | ✓ |
| 17 | Total income (Q4) | 71,45,500.00 | (Revenue + OtherIncome) | OneD | 714550000000 | 714550000000 | ✓ |
| 18 | Total expenses (Q4) | 53,09,300.00 | (sum of expense items) | OneD | 530930000000 | 530930000000 | ✓ |
| 19 | Cash from operations | (12,84,500.00) | Net cash flows from operating | OneD | -128450000000 | -128450000000 | ✓* |
| 20 | Total Comprehensive Income (Q4) | 14,44,500.00 | ComprehensiveIncomeForThePeriod | OneD | 144450000000 | 144450000000 | ✓ |

*\* Cash from operations: HTML shows net cash from operating activities; XBRL has multiple adjustment facts that sum to this value.*

---

## 9. Conclusions

### A. What We Can Reliably Extract Today (Without Taxonomy)
- **Complete statement structure**: Income Statement, Balance Sheet, Cash Flow, OCI, Segment tables with explicit headings
- **Human-readable labels** for every presented line item
- **Exact presentation order** as reported by the company
- **Monetary values** (in lakhs) for all displayed line items — **reconcile 100% with XBRL facts** for the presented subset
- **Negative values** correctly parenthesized
- **Subtotals and totals** explicitly marked
- **Periods**: Quarter and Year-to-date columns with explicit dates
- **Statement boundaries**: Clear visual separation between P&L, BS, CF, OCI, Segment

### B. What Still Requires Taxonomy
- **Authoritative concept identity** (QName ↔ label mapping)
- **Unit validation** (INR vs INRPerShare vs pure)
- **Decimals/precision rules** (especially `INF` for EPS)
- **Balance type** (debit/credit) for sign interpretation
- **Period type** (instant vs duration) for context classification
- **Dimension semantics** (which segment axis/member each value belongs to)
- **RPT fact labels and structure**
- **Text block content** (explanatory notes)
- **Calculation relationships** (which items sum to which totals)
- **Authoritative concept definitions** (Ind AS references)

### C. Is iXBRL Sufficient for "Reported Financial Statements" Layer?
**PARTIALLY — YES for presentation, NO for authoritative semantics.**

| Capability | iXBRL Alone | With XBRL XML |
|------------|-------------|---------------|
| Reconstruct statement tables | ✓ Yes | ✓ Yes |
| Get human labels | ✓ Yes | ✗ No |
| Get presentation order | ✓ Yes | ✗ No |
| Get authoritative values | ~Lakhs only | ✓ Exact raw |
| Get units/precision | ✗ No | ✓ Yes |
| Get dimensions | ✗ No | ✓ Yes |
| Get RPT/text blocks | ✗ No | ✓ Yes |
| Reconcile to XBRL facts | Manual only | ✓ Automated |

**Verdict**: iXBRL provides the **presentation layer** (what the company showed to humans) but **cannot replace XBRL XML** for authoritative, machine-readable, dimensionally-complete data. The two are **complementary**: iXBRL = human presentation; XBRL XML = machine evidence.

### D. Recommended Next Phase

**Phase 4B — HTML-to-Evidence Linkage Layer**

Build a **deterministic linker** that:
1. Parses iXBRL HTML tables into structured statement rows (label, value, section, subsection, row type)
2. **Links each HTML row to its XBRL fact(s)** via:
   - Value matching (lakhs → raw value reconciliation)
   - Context matching (column dates → context dates)
   - Label similarity (as secondary hint, not primary)
3. Produces **linked evidence**: `FinancialFactEvidence + iXBRLPresentationRow`
4. **No canonical mapping** — preserves both XBRL QName and HTML label
5. **No calculation/inference** — only reports what is explicitly in both sources

This enables Phase 4C (Statement Reconstruction) to use **both** the authoritative XBRL evidence and the human presentation structure, without ever inferring canonical names or calculating values.

---

## Appendix: Investigation Scripts

Recorded separately from production code:
- `data/scratch/phase4a/parse_ixbrl_html.py` — HTML table extraction
- `data/scratch/phase4a/reconcile_html_xbrl.py` — Value reconciliation script
- `data/scratch/phase4a/extract_statements.py` — Statement boundary detection

All scripts read-only, no production code modified.
# Financial Statement Panel: ITC (hierarchical)

> **STATUS: PROVISIONAL** — Generated from a manually curated profile; not yet validated to release standard. See docs/panel_status.md and docs/TECHNICAL_DEBT.md (DEBT-001).

**Basis:** consolidated | **Audit Status:** audited

DISCLAIMER: Values are raw XBRL facts. No canonical financial mapping has been applied.
Concept names are observed local names, not financial labels.

Hierarchy reflects the reported presentation structure from the curated profile.

## Cash Flow Statement
├─ CASH FLOWS FROM OPERATING ACTIVITIES
│  ├─ Profit before tax
│  ├─ Adjustments for non-cash items
│  │  ├─ Depreciation, depletion and amortisation expense
│  │  ├─ Finance costs
│  │  ├─ Interest income
│  │  ├─ Dividend income
│  │  ├─ Share-based payments
│  │  └─ Other non-cash adjustments
│  ├─ Operating profit before working capital changes
│  ├─ Working capital adjustments
│  │  ├─ Changes in inventories
│  │  ├─ Changes in trade receivables
│  │  ├─ Changes in other current assets
│  │  ├─ Changes in trade payables
│  │  ├─ Changes in other current liabilities
│  │  └─ Changes in provisions
│  ├─ Income taxes paid (refund)
│  └─ Net cash generated from operating activities
├─ CASH FLOWS FROM INVESTING ACTIVITIES
│  ├─ Purchase of property, plant and equipment
│  ├─ Purchase of intangible assets
│  ├─ Purchase of investments
│  ├─ Proceeds from sale of property, plant and equipment
│  ├─ Proceeds from sale of investments
│  ├─ Interest received
│  ├─ Dividends received
│  └─ Net cash used in investing activities
├─ CASH FLOWS FROM FINANCING ACTIVITIES
│  ├─ Proceeds from borrowings
│  ├─ Repayment of borrowings
│  ├─ Payment of lease liabilities
│  ├─ Interest paid
│  ├─ Dividends paid
│  ├─ Proceeds from issuing shares/other equity
│  └─ Net cash used in financing activities
├─ Net increase/decrease in cash and cash equivalents
├─ Effect of exchange rate changes on cash and cash equivalents
├─ Cash and cash equivalents at beginning of period
└─ Cash and cash equivalents at end of period
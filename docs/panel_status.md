# Panel Status

Status of the generated consolidated statement panels in `examples/`.

Status levels:

- **RELEASED** — generated output is validated; automated tests cover the
  panel structure, provenance, and cross-statement reconciliation.
- **PROVISIONAL** — generated output is usable for review but has not been
  validated to the release standard. See the notes column and
  [TECHNICAL_DEBT.md](TECHNICAL_DEBT.md) DEBT-001 for the open items.

| Company | Statement | Status | FY coverage | Notes |
|---|---|---|---|---|
| TCS | Profit and Loss | RELEASED | FY2025, FY2026 | Validated by `tests/test_statement_panels.py` and `tests/test_statement_assembly.py`. |
| TCS | Balance Sheet | RELEASED | FY2025, FY2026 | Same validation suite as P&L. |
| TCS | Cash Flow | RELEASED | FY2025, FY2026 | Same validation suite as P&L. |
| LT | Profit and Loss | PROVISIONAL | FY2026 (FY2025 = UNAVAILABLE) | FY2025 consolidated audited filing not found on NSE; column is emitted as UNAVAILABLE, not omitted. Reconciliation verified by LT-03. |
| LT | Balance Sheet | PROVISIONAL | FY2026 (FY2025 = UNAVAILABLE) | Same FY2025 gap as P&L. Assets = Equity + Liabilities verified by LT-03. |
| LT | Cash Flow | PROVISIONAL | FY2026 (FY2025 = UNAVAILABLE) | Same FY2025 gap as P&L. Cash reconciliation verified by LT-03. |
| ITC | Profit and Loss | PROVISIONAL | FY2025, FY2026 | Both years OBSERVED. FY2025 includes discontinued operations line items (hotels demerger); comparability requires review. Reconciliation verified by ITC-02. |
| ITC | Balance Sheet | PROVISIONAL | FY2025, FY2026 | Assets = Equity + Liabilities verified for both years by ITC-02. |
| ITC | Cash Flow | PROVISIONAL | FY2025, FY2026 | Cash reconciliation verified for both years by ITC-02. |

## Why LT and ITC are provisional

1. **Manually curated profiles.** The LT and ITC profiles in `docs/`
   (`lt_consolidated_*_profile.json`, `itc_consolidated_*_profile.json`) map
   HTML statement rows to XBRL concepts by hand. The mapping has not yet been
   independently audited against the source iXBRL documents.
2. **LT FY2025 gap.** No consolidated audited filing with period end
   `2025-03-31` was located on NSE for LT. Every LT panel therefore carries a
   FY2025 column with status `UNAVAILABLE` for all line items. This is
   intentional: the column is present, never omitted (see LT-02).
3. **One-time comparability events (ITC).** ITC's FY2025 P&L reports
   discontinued operations (hotels business). The line items are carried
   through verbatim from XBRL; their interpretation in a side-by-side panel
   needs reviewer sign-off.

## Release criteria (how provisional becomes released)

- DEBT-001 closure (see `docs/TECHNICAL_DEBT.md`).
- LT FY2025 data available on NSE (or an explicit decision that the column
  stays UNAVAILABLE).
- All of LT-01…LT-03, ITC-01…ITC-02, P-01 tests passing continuously.

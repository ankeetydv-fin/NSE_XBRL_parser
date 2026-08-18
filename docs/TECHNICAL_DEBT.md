# Technical Debt Register

Each entry records a known gap between the current implementation and the
release standard, its impact, and the acceptance criteria that close it.
Entries are numbered `DEBT-NNN` and referenced from
[panel_status.md](panel_status.md) and generated panel outputs.

| ID | Title | Severity | Status |
|---|---|---|---|
| DEBT-001 | LT/ITC panels are PROVISIONAL (manual profile validation + LT FY2025 gap) | High | OPEN |
| DEBT-CF-001 | TCS Consolidated Cash Flow filing limitations | Low | OPEN |

---

## DEBT-001 — LT/ITC panels are PROVISIONAL

**Severity:** High
**Status:** OPEN

### Description

The LT and ITC consolidated statement panels (`examples/LT_*.{json,csv,md}`,
`examples/ITC_*.{json,csv,md}`) are generated from **manually curated
presentation profiles** (`docs/lt_consolidated_*_profile.json`,
`docs/itc_consolidated_*_profile.json`) that map HTML statement rows to XBRL
concepts. Unlike TCS, this mapping has not been independently validated
against the source filings, so the panels are shipped as PROVISIONAL.

A second, data-side gap compounds this: **LT has no FY2025 consolidated
audited filing on NSE** (period end `2025-03-31`). The assembly layer
therefore emits every LT line item's FY2025 observation as `UNAVAILABLE`
(synthetic snapshot, see `examples/generate_all_panels.py` →
`build_snapshots`). The FY2025 column must be present and marked
`UNAVAILABLE`/`ABSENT` — it must never be silently omitted (plan §2: missing
values are `None` with status `ABSENT` or `UNAVAILABLE`, never dropped).

### Impact

- LT panels are single-year (FY2026) with an explicit FY2025 UNAVAILABLE
  column; trend analysis is not yet possible.
- ITC FY2025 contains discontinued-operations line items (hotels demerger);
  comparability across FY2025→FY2026 needs reviewer sign-off.
- A wrong row→concept mapping in a profile would silently produce wrong
  values with full provenance, which is the worst failure mode for this
  codebase (no calculations, no semantic inference).

### Guardrails already in place (do not regress)

- Profiles are NOT reverted or refactored until validation is complete.
- No new company profiles are added before DEBT-001 closure.
- Reconciliations are verified programmatically (see tests below) and must
  keep passing: LT-03 and ITC-02.

### Automated tests added with this entry

| Test | Coverage |
|---|---|
| LT-01 | LT panel files exist for P&L / Balance Sheet / Cash Flow and each has > 0 line items |
| LT-02 | LT FY2025 rows are present as ABSENT/UNAVAILABLE — never omitted (JSON, CSV, Markdown) |
| LT-03 | LT cross-statement reconciliation verified programmatically (Assets = Equity + Liabilities; P&L PBT = Cash Flow PBT; cash identity) |
| ITC-01 | ITC panels have both FY2025 and FY2026 OBSERVED observations where available |
| ITC-02 | ITC reconciliation verified (same checks as LT-03, both years) |
| P-01 | Deterministic output across runs (identical JSON/CSV bytes for repeated assembly) |

### Acceptance criteria (close the debt)

1. LT-01, LT-02, LT-03, ITC-01, ITC-02, P-01 all pass.
2. Every generated LT/ITC output carries the PROVISIONAL marker:
   - JSON: top-level `panel_status: "PROVISIONAL"` + `panel_status_reason`;
   - CSV: leading comment row `# PROVISIONAL ...`;
   - Markdown: banner under the panel title.
3. LT FY2025 column present in all LT outputs with `UNAVAILABLE` status for
   every line item (not omitted).
4. TCS outputs are unaffected (no PROVISIONAL marker).

### Remaining work to close

- [ ] Independently audit LT and ITC profile row→concept mappings against the
      source iXBRL documents (row-by-row label ↔ concept reconciliation).
- [ ] Decide LT FY2025: acquire filing from NSE archive when available, or
      formally accept the permanent UNAVAILABLE column.
- [ ] Review ITC FY2025 discontinued-operations comparability.
- [ ] Re-run the full pytest suite and update `docs/panel_status.md` to
      RELEASED for the validated panels.
- [ ] Update `docs/historical_coverage_report.md` for LT FY2025.

---

## DEBT-CF-001 — TCS Consolidated Cash Flow filing limitations

**Severity:** Low
**Status:** OPEN

- FY2026 XBRL interest/dividend values appear transposed relative to the annual report.
- Investment purchase/proceeds flows are not itemized in the XBRL investing section.
- Intangible asset purchase value differs from annual report (408 vs 367 crore).
- IncomeTaxesPaidRefund sign is positive in XBRL; annual report presentation differs.
These are source filing limitations. The generated CF panel faithfully reproduces the XBRL filing.
Do not override XBRL facts with annual report values.

---

<!--
Future entries append below, e.g. DEBT-002, DEBT-003 ...
-->

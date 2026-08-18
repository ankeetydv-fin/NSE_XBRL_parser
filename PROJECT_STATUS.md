# Project Status: NSE XBRL Parser

**Version:** 0.1.0
**Last Updated:** 2026-08-18
**Python Version:** >= 3.12

---

## Overview

The NSE XBRL Parser is a primary-source financial data extraction pipeline that:
1. Discovers NSE Integrated Filing – Financials metadata
2. Downloads XBRL instance documents with SHA-256 provenance
3. Extracts and resolves all XBRL facts with count validation
4. Builds auditable evidence layer (Phase 3A)
5. Assembles historical multi-year panels via presentation profiles
6. Validates financial statement reconciliations

**Scope:** Indian listed companies (NSE), Ind-AS consolidated & standalone filings.

---

## Pipeline Phases

| Phase | Module | Status | Description |
|-------|--------|--------|-------------|
| 1 | `src/nse/discovery.py` | ✅ Complete | NSE API discovery → `FilingResult` with metadata |
| 2A | `src/nse/downloader.py` | ✅ Complete | Streamed download with SHA-256 integrity |
| 2B | `src/xbrl/loader.py` | ✅ Complete | Strict XML parsing, snippet indexing |
| 2C | `src/xbrl/facts.py` | ✅ Complete | Raw fact extraction from XBRL |
| 2D | `src/xbrl/resolver.py` | ✅ Complete | Context/unit resolution, period classification |
| 3A | `src/xbrl/evidence.py` | ✅ Complete | FinancialFactEvidence with full provenance |
| 4 | `src/xbrl/historical.py` | ✅ Complete | Multi-year HistoricalPanel assembly |
| 5A | `src/xbrl/statement_assembly.py` | ✅ Complete | Profile-driven StatementPanel (P&L, BS, CF) |
| 5A | `src/xbrl/statement_hierarchy.py` | ✅ Complete | Hierarchical rendering with sidecar |
| 5B | `src/xbrl/validation.py` | ✅ Complete | BS balance, CF reconciliation, PBT consistency |
| 5C | `src/xbrl/package_panels.py` | ✅ Complete | Analyst workbook (Excel/CSV) for TCS |

---

## Test Results

**Total Tests:** 515
**All Passing:** ✅

| Test Suite | Count | Key Coverage |
|------------|-------|--------------|
| `test_cli.py` | 13 | CLI commands, help, errors |
| `test_client.py` | 8 | NSE client, pagination, retry |
| `test_discovery.py` | 16 | Filing discovery, revision selection |
| `test_downloader.py` | 11 | Download, integrity, mutation detection |
| `test_evidence.py` | 35 | Evidence generation, provenance, determinism |
| `test_fact_engine.py` | 33 | Fact extraction, count validation |
| `test_historical.py` | 30 | Snapshots, panel assembly, iXBRL linking |
| `test_ixbrl_presentation.py` | 28 | HTML table extraction, sections, totals |
| `test_local_store.py` | 7 | SQLite persistence, provenance |
| `test_lt_itc_hierarchy.py` | 12 | LT/ITC hierarchical panels |
| `test_lt_itc_panels.py` | 7 | LT/ITC panel generation |
| `test_normalization.py` | 24 | Date/number normalization |
| `test_nse_adapter.py` | 8 | NSE taxonomy conventions |
| `test_package_panels.py` | 10 | TCS workbook generation |
| `test_phase2d.py` | 34 | Context/unit resolution, period classification |
| `test_presentation_profile_refactor.py` | 7 | Profile merge, determinism |
| `test_recon.py` | 35 | Specimen validation, fact counts, fingerprints |
| `test_revision_selection.py` | 11 | Revision selection logic |
| `test_semantic_registry.py` | 12 | Taxonomy registry, state machine |
| `test_statement_assembly.py` | 28 | Panel assembly, cross-year alignment |
| `test_statement_hierarchy.py` | 10 | Hierarchical rendering |
| `test_statement_panels.py` | 10 | Panel quality, reconciliation |
| `test_validation.py` | 10 | BS, CF, PBT validation |

---

## Supported Companies (Consolidated, Audited)

| Company | Symbol | P&L | Balance Sheet | Cash Flow | Status |
|---------|--------|-----|---------------|-----------|--------|
| Tata Consultancy Services | TCS | ✅ | ✅ | ✅ | **Released** |
| Larsen & Toubro | LT | ✅ | ✅ | ✅ | **Provisional** |
| ITC Limited | ITC | ✅ | ✅ | ✅ | **Provisional** |

**Provisional Status:** LT and ITC panels generated from manually curated profiles pending validation. See `docs/TECHNICAL_DEBT.md` (DEBT-001).

---

## Data Coverage (FY2025, FY2026)

| Company | FY2025 | FY2026 | Notes |
|---------|--------|--------|-------|
| TCS | ✅ OBSERVED | ✅ OBSERVED | Both years downloaded & validated |
| LT | ✅ OBSERVED (standalone revision) | ✅ OBSERVED | Standalone FY2025 is revision filing |
| ITC | ✅ OBSERVED | ✅ OBSERVED | Both years downloaded |

**Data Directory Structure:**
```
data/raw/nse/xbrl/<SYMBOL>/<PERIOD_END>/<BASIS>/<AUDIT>/<SUBMISSION_TYPE>/
  ├── filing.xml          # Byte-identical XBRL instance
  └── metadata.json       # SHA-256, HTTP status, retrieval timestamp
```

---

## Output Artifacts

### JSON (Lossless, Deterministic)
- Keys sorted, `ensure_ascii=False`, Decimal as string
- Full provenance: SHA-256, filing_id, source_ordinal, evidence_id

### CSV (Tabular Projection)
- One row per line_item × year
- Nested structures JSON-encoded in cells
- Status column: OBSERVED / ABSENT / UNAVAILABLE

### Markdown (Human-Readable)
- Side-by-side year columns
- Display values with Indian number formatting
- Explicit disclaimer: "Values are raw XBRL facts. No canonical financial mapping applied."

### Excel Workbook (TCS Only)
- Horizontal pivot: Label + FY2025 + FY2026
- Monetary values in ₹ crore (÷10,000,000) with Indian digit grouping
- EPS separated into own section with "₹ per share" note
- Unit/scale only in header block
- Evidence CSV for audit trail

---

## Architectural Guarantees

| Guarantee | Implementation |
|-----------|----------------|
| **No float** | `Decimal` everywhere; static audit `test_store03_no_float_in_source_code.py` |
| **No canonical mapping** | XBRL local names only; never "Revenue", "Assets", "EBITDA" |
| **No calculations** | Reported totals used as-is; never computed from components |
| **Deterministic output** | Sorted keys, fixed timestamps, profile-order sorting |
| **Provenance chain** | NSE API → URL → SHA-256 → RawFact → Evidence → Panel |
| **Missing ≠ Zero** | ABSENT/UNAVAILABLE status, never 0 |
| **Fail loudly** | Count validation, unresolved context/unit, SHA-256 mismatch |

---

## CLI Commands

```bash
# Discover filing metadata
nse-xbrl discover --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# Download XBRL
nse-xbrl download --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# Assemble statement panels (P&L, BS, CF)
nse-xbrl assemble --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026

# Validate assembled panels
nse-xbrl validate --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026
```

---

## Profile System

**Base Profiles** (`profiles/`):
- `common_indas_pl.json` — 36 rows (P&L)
- `common_indas_bs.json` — Balance Sheet
- `common_indas_cf.json` — Cash Flow

**Company Overrides** (`overrides/`):
- `TCS.json` — Empty (matches base exactly)
- `LT.json` — Additions/modifications for LT
- `ITC.json` — Additions/modifications for ITC

**Merge Algorithm:** Deterministic; renumbers 1..N; guards against new duplicate `line_item_key`.

**Key Fields per Row:**
- `line_item_key` — Stable cross-year identifier (e.g., "RevenueFromOperations")
- `qname_map` — Taxonomy version → Clark-notation QName
- `context_class` — `full_financial_year`, `fy_end_instant`, `quarter`, etc.
- `dimension_filter` — Default `{"require_no_dimensions": true}`

---

## Validation Rules

| Check | Profile Key | Pass Criteria |
|-------|-------------|---------------|
| Balance Sheet | `Assets` = `EquityAndLiabilities` | Difference = 0 |
| Cash Flow | `CashBegin` + `Operating` + `Investing` + `Financing` + `FX` = `CashEnd` | Difference = 0 |
| PBT Consistency | P&L `ProfitBeforeTax` = CF `ProfitBeforeTax` | Difference = 0 |

**Missing Facts:** `passed=False`, `message="FACT_MISSING"` — never calculated.

---

## Technical Debt & Known Limitations

| ID | Area | Description |
|----|------|-------------|
| DEBT-001 | LT/ITC Profiles | Manually curated; pending validation against release standard |
| DEBT-002 | Standalone Panels | Not yet generated for any company |
| DEBT-003 | Quarterly Data | Only annual (`full_financial_year`) supported |
| DEBT-004 | Taxonomy Import | Mock only; real Ind-AS taxonomy not integrated |
| DEBT-005 | Multi-Company Workbook | Only TCS workbook implemented |

See `docs/TECHNICAL_DEBT.md` for full register.

---

## Future Integrations (Planned)

| Priority | Feature | Description |
|----------|---------|-------------|
| High | Real Taxonomy Import | Load Ind-AS entry point XSD; validate QNames |
| High | Standalone Panels | Extend to standalone basis for all companies |
| High | More Companies | Add RELIANCE, INFY, HDFCBANK profiles |
| Medium | Quarterly Panels | Support `quarter` and `year_to_date` context classes |
| Medium | Database Persistence | SQLite/PostgreSQL for panel storage & querying |
| Medium | API Service | FastAPI wrapper for panel retrieval |
| Low | Ratio Engine | Computed ratios on top of validated panels |
| Low | Web UI | Interactive panel browser with drill-down |

---

## Quick Start

```bash
# Install
pip install -e ".[dev]"

# Run tests
pytest -v

# Discover TCS FY2026 consolidated audited filing
nse-xbrl discover --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# Download & assemble panels for FY2025-2026
nse-xbrl assemble --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026

# Validate
nse-xbrl validate --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026

# Generate all example panels
python examples/generate_all_panels.py

# Generate TCS analyst workbook
python -m src.xbrl.package_panels output/
```

---

## License

MIT License — see `LICENSE` file.
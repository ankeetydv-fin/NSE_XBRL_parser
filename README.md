# NSE XBRL Parser

Primary-source NSE XBRL financial data extraction and statement panel assembly for Indian listed companies.

**Pipeline:** NSE API → XBRL Download → Fact Extraction → Evidence Layer → Historical Panels → Statement Panels → Validation

[![Python](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Tests](https://img.shields.io/badge/tests-515%20passing-green.svg)](tests/)
[![License](https://img.shields.io/badge/license-MIT-blue.svg)](LICENSE)

---

## What It Does

| Stage | Output |
|-------|--------|
| **Discovery** | NSE filing metadata (symbol, period, basis, audit, XBRL URL) |
| **Download** | Byte-identical XBRL XML + SHA-256 provenance |
| **Fact Engine** | All facts with count validation (contexts, units, facts) |
| **Evidence (Phase 3A)** | `FinancialFactEvidence` — complete audit trail, no semantic mapping |
| **Historical Panel** | Side-by-side multi-year XBRL facts (OBSERVED/ABSENT/UNAVAILABLE) |
| **Statement Panels** | P&L, Balance Sheet, Cash Flow via curated presentation profiles |
| **Hierarchy** | Tree view matching reported presentation structure |
| **Validation** | BS balance, CF reconciliation, PBT consistency checks |
| **Packaging** | Analyst workbooks (Excel/CSV) with ₹ crore formatting |

---

## Key Principles

- **Primary Source Only** — No derived calculations, no canonical labels ("Revenue", "EBITDA")
- **Decimal Only** — Zero float anywhere in the codebase
- **Deterministic** — Sorted keys, fixed timestamps, profile-order sorting
- **Provenance Chain** — NSE API → URL → SHA-256 → RawFact → Evidence → Panel
- **Missing ≠ Zero** — ABSENT/UNAVAILABLE status, never implicit 0
- **Fail Loudly** — Count validation, unresolved context/unit, SHA-256 mismatch raise errors

---

## Supported Companies

| Company | Symbol | P&L | Balance Sheet | Cash Flow | Status |
|---------|--------|-----|---------------|-----------|--------|
| Tata Consultancy Services | TCS | ✅ | ✅ | ✅ | **Released** |
| Larsen & Toubro | LT | ✅ | ✅ | ✅ | **Provisional** |
| ITC Limited | ITC | ✅ | ✅ | ✅ | **Provisional** |

*Provisional = manually curated profile, pending validation (see `docs/TECHNICAL_DEBT.md`)*

---

## Installation

```bash
git clone <repo>
cd XBRL_parser
pip install -e ".[dev]"   # includes pytest, openpyxl
```

---

## Quick Start

### CLI Commands

```bash
# 1. Discover filing metadata
nse-xbrl discover --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# 2. Download XBRL (with SHA-256 integrity)
nse-xbrl download --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# 3. Assemble statement panels (P&L, BS, CF) for FY2025-2026
nse-xbrl assemble --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026

# 4. Validate assembled panels
nse-xbrl validate --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026
```

### Generate Example Panels

```bash
# All companies (TCS, LT, ITC) — JSON, CSV, Markdown
python examples/generate_all_panels.py

# TCS analyst workbook (Excel + Evidence CSV)
python -m src.xbrl.package_panels output/
```

Outputs land in `examples/` and `output/`.

---

## Pipeline Algorithm

```
┌─────────────────────────────────────────────────────────────────────┐
│ 1. DISCOVERY (src/nse/discovery.py)                                │
│    NSE API → filter by symbol, period_end, basis, audit            │
│    → select latest revision (revised_date > broadcast_date)        │
│    → FilingResult with xbrl_url, ixbrl_url, metadata               │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 2. DOWNLOAD (src/nse/downloader.py)                                │
│    Stream to .part → SHA-256 → atomic rename                        │
│    Verify against previous metadata.json (mutation detection)      │
│    → filing.xml + metadata.json (SHA-256, HTTP status, timestamp)  │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 3. FACT ENGINE (src/xbrl/fact_engine.py)                           │
│    load_document() → strict XML parse + snippet indexes            │
│    parse_contexts() → period classification (fy_end_instant,       │
│       full_financial_year, quarter, ytd, previous_year, forever)   │
│    parse_units() → measures, divide (numerator/denominator)        │
│    extract_facts() → RawFact with interpreted_value (Decimal)      │
│    COUNT VALIDATION: parsed == XML element counts                  │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 4. RESOLUTION (src/xbrl/resolver.py)                               │
│    Resolve contextRef → ResolvedContext (with period_class)        │
│    Resolve unitRef → ResolvedUnit                                  │
│    Basis hint propagation (consolidated/standalone)                │
│    → ResolvedExtraction (contexts, units, facts all resolved)      │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 5. EVIDENCE LAYER (src/xbrl/evidence.py) — Phase 3A                │
│    ResolvedExtraction + FilingMetadata → FinancialFactEvidence     │
│    One row per fact, ordered by source_ordinal                     │
│    Preserves: raw_value, interpreted_value (Decimal), dimensions,  │
│       unit_measures, context_fingerprint, raw XML snippets         │
│    Full provenance: filing_id, xbrl_url, sha256, source_ordinal    │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 6. HISTORICAL PANEL (src/xbrl/historical.py)                       │
│    For each FY: build_year_snapshot() → HistoricalFilingSnapshot  │
│    Link iXBRL presentation rows → evidence (CONCEPT_AND_CONTEXT,   │
│       CONCEPT_AND_DIMENSIONS, CONCEPT_ONLY)                        │
│    build_historical_panel():                                       │
│       - Detect duplicate (concept×context×dims×unit) per snapshot  │
│       - Stable identity_id = SHA-256(canonical_tuple)              │
│       - Union identities across years → HistoricalLineItem         │
│       - Observations: OBSERVED / ABSENT / UNAVAILABLE              │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 7. STATEMENT ASSEMBLY (src/xbrl/statement_assembly.py)             │
│    load_company_profile(symbol, "pl"/"bs"/"cf")                    │
│    Profile: line_item_key + qname_map(version→QName) + context_class│
│    Filter evidence by period_class_filter + dimension_filter       │
│    Cross-year identity via line_item_key (not namespace QName)     │
│    → StatementPanel with line_items, sections, observations        │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 8. HIERARCHY (src/xbrl/statement_hierarchy.py)                     │
│    Sidecar JSON: key → parent_key, depth, section_type             │
│    Build tree from flat panel → HierarchicalStatementPanel         │
│    Render: Markdown (tree chars), JSON, CSV with depth/parent      │
└─────────────────────────────────────────────────────────────────────┘
                              │
                              ▼
┌─────────────────────────────────────────────────────────────────────┐
│ 9. VALIDATION (src/xbrl/validation.py)                             │
│    Balance Sheet: Assets = EquityAndLiabilities                    │
│    Cash Flow: Begin + Op + Inv + Fin + FX = End                    │
│    PBT: P&L ProfitBeforeTax = CF ProfitBeforeTax                   │
│    Only OBSERVED raw Decimal values; missing → FACT_MISSING        │
└─────────────────────────────────────────────────────────────────────┘
```

---

## Profile System

**Base Profiles** (`profiles/`): Common Ind-AS structures
- `common_indas_pl.json` — 36 rows (P&L sections, subtotals, totals)
- `common_indas_bs.json` — Balance Sheet
- `common_indas_cf.json` — Cash Flow Statement

**Company Overrides** (`overrides/`): Per-company differences
- `TCS.json` — Empty (matches base exactly)
- `LT.json` — Additions/modifications
- `ITC.json` — Additions/modifications

**Merge:** Deterministic; operations `removed`/`modified`/`added`; renumbers 1..N; guards new duplicate `line_item_key`.

**Key Row Fields:**
```json
{
  "order": 2,
  "label": "Revenue from operations",
  "statement_section": "Statement of Profit and Loss",
  "context_class": "full_financial_year",
  "line_item_key": "RevenueFromOperations",
  "qname_map": {
    "2026-01-31": "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}RevenueFromOperations",
    "2025-01-31": "{http://www.sebi.gov.in/xbrl/2025-01-31/in-capmkt}RevenueFromOperations"
  },
  "dimension_filter": {"require_no_dimensions": true}
}
```

---

## Output Formats

### JSON (Lossless)
```json
{
  "symbol": "TCS",
  "basis": "consolidated",
  "audit_status": "audited",
  "years": [2025, 2026],
  "line_items": [
    {
      "statement_section": "Statement of Profit and Loss",
      "label": "Revenue from operations",
      "source_concept_qname": "RevenueFromOperations",
      "identity_id": "sha256...",
      "observations": {
        "2025": {"status": "OBSERVED", "value": "182270000000", "raw_value": "182270000000", "display_value": "1,82,270.00"},
        "2026": {"status": "OBSERVED", "value": "211390000000", "raw_value": "211390000000", "display_value": "2,11,390.00"}
      }
    }
  ]
}
```

### CSV (Tabular)
One row per line_item × year. Nested structures JSON-encoded.

### Markdown (Human)
```
# Financial Statement Panel: TCS
**Basis:** Consolidated | **Audit Status:** Audited
**Unit:** INR — raw XBRL value, not lakhs/crores
**Scale:** 1 (no scaling applied)

DISCLAIMER: Values are raw XBRL facts. No canonical financial mapping applied.

## Statement of Profit and Loss
| Label | Concept | FY2025 | FY2025 Display | FY2026 | FY2026 Display |
|---|---|---|---|---|---|
| Revenue from operations | `RevenueFromOperations` | 182270000000 | 1,82,270.00 | 211390000000 | 2,11,390.00 |
```

### Excel Workbook (TCS)
- Horizontal pivot: Label | FY2025 | FY2026
- ₹ crore (÷10,000,000) with Indian grouping: `2,55,324`
- EPS in separate "Earnings per share (₹ per share)" section
- Evidence CSV with raw values + full provenance

---

## Running Tests

```bash
# All tests (515)
pytest -v

# Specific module
pytest tests/test_historical.py -v
pytest tests/test_statement_assembly.py -v
pytest tests/test_validation.py -v

# With coverage
pytest --cov=src --cov-report=term-missing
```

---

## Project Structure

```
XBRL_parser/
├── src/
│   ├── nse/                 # Phase 1-2A: NSE API client
│   │   ├── client.py        # HTTP client with retry/pagination
│   │   ├── discovery.py     # Filing discovery + revision selection
│   │   ├── downloader.py    # SHA-256 verified download
│   │   ├── normalization.py # Date/number parsing
│   │   └── revision.py      # Latest revision selection logic
│   │
│   └── xbrl/                # Phase 2B-5C: XBRL processing
│       ├── loader.py        # Strict XML parsing + snippet index
│       ├── facts.py         # RawFact extraction
│       ├── contexts.py      # Context parsing + period classification
│       ├── units.py         # Unit parsing (simple + divide)
│       ├── resolver.py      # Context/unit resolution
│       ├── fact_engine.py   # Orchestrator + count validation
│       ├── evidence.py      # Phase 3A: FinancialFactEvidence
│       ├── historical.py    # Phase 4: HistoricalPanel assembly
│       ├── statement_assembly.py  # Phase 5A: StatementPanel via profiles
│       ├── statement_hierarchy.py # Phase 5A: Hierarchical tree
│       ├── presentation_profile.py # Profile loading + merge
│       ├── validation.py    # Phase 5B: BS/CF/PBT checks
│       ├── package_panels.py # Phase 5C: TCS workbook
│       ├── display_format.py # Indian number formatting
│       ├── cli.py           # nse-xbrl command entry point
│       └── models.py        # Shared dataclasses
│
├── profiles/                # Base presentation profiles (JSON)
│   ├── common_indas_pl.json
│   ├── common_indas_bs.json
│   └── common_indas_cf.json
│
├── overrides/               # Company-specific overrides (JSON)
│   ├── TCS.json
│   ├── LT.json
│   └── ITC.json
│
├── examples/                # Generated panel outputs
│   ├── generate_all_panels.py
│   ├── *.json, *.csv, *.md
│
├── tests/                   # 515 tests
│   ├── test_*.py
│   └── fixtures/            # Real XBRL specimens
│
├── data/                    # Downloaded XBRL (gitignored)
│   └── raw/nse/xbrl/
│
└── docs/                    # Technical debt, panel status
```

---

## Future Integrations

| Priority | Feature |
|----------|---------|
| **High** | Real Ind-AS taxonomy import (XSD entry point) |
| **High** | Standalone basis panels for all companies |
| **High** | More companies (RELIANCE, INFY, HDFCBANK, etc.) |
| **Medium** | Quarterly / YTD panels (`quarter`, `year_to_date`) |
| **Medium** | Database persistence (SQLite/PostgreSQL) |
| **Medium** | FastAPI service for panel retrieval |
| **Low** | Ratio engine on validated panels |
| **Low** | Web UI with drill-down |

---

## License

MIT — see [LICENSE](LICENSE).
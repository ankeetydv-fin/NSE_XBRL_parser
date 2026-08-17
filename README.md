# NSE XBRL Parser

[![tests](https://github.com/ankeetydv-fin/NSE_XBRL_parser/actions/workflows/tests.yml/badge.svg)](https://github.com/ankeetydv-fin/NSE_XBRL_parser/actions/workflows/tests.yml)

Deterministic, standards-aware XBRL 2.1 fact extractor for NSE Reg 33 Ind AS financial results. Pure Python 3.12+ stdlib + `requests` — **no external XBRL library**. Licensed under the [MIT License](LICENSE).

## Status

| Phase | Description | Tests |
|-------|-------------|-------|
| **1** | NSE API discovery, revision selection, streaming download with SHA-256 provenance | 99 passing |
| **2A** | Read-only XML inspection, namespace extraction, canonical fingerprints | 69 passing |
| **2B** | Corpus reconnaissance (5 real specimens, documented) | — |
| **2C** | Generic XBRL 2.1 fact engine + NSE adapter (domain axes, RPT templates, DescriptionOf pairing) | 39 passing |
| **2D** | Period classification, dimension semantics, basis propagation, resolver layer | 39 passing |
| **2.5** | Snippet-index optimization (design doc: 180x speedup claimed for TCS standalone) | — |
| **3A** | Auditable evidence layer (`FinancialFactEvidence` with JSON/CSV/report output) | 37 passing |
| **Semantic Registry** | Concept registry built from evidence (experimental) | 22 passing |

**Total: 305 tests passing** (as of 2026-08-16)

## Installation

```bash
# Requires Python 3.12+
python -m venv .venv && .venv/Scripts/activate   # Windows; on POSIX: source .venv/bin/activate
pip install -e ".[dev]"
```

This installs the package `nse-xbrl-parser` (src layout) in editable mode
with the `nse-xbrl` console script (see [CLI](#cli)). Runtime dependencies:
`requests`, `python-dateutil`. Dev dependencies: `pytest`.

```bash
# Alternatively, plain requirements (no console script)
pip install -r requirements.txt
# requests>=2.31.0, pytest>=7.4.0
```

**No XBRL library required.** Pure stdlib: `xml.etree.ElementTree`, `decimal`, `dataclasses`, `pathlib`, `hashlib`, `json`, `csv`, `datetime`, `urllib`, `zoneinfo`.

## Quick Start

```python
# Extract facts from a local XBRL file
from src.xbrl import extract_document, adapt_nse

result = extract_document('tests/fixtures/xbrl/tcs_consolidated.xml')
print(f'{len(result.facts)} facts, {len(result.contexts)} contexts, {len(result.units)} units')
# Output: 432 facts, 84 contexts, 3 units

# NSE-specific adapter (domain axes, RPT templates, DescriptionOf pairing)
nse = adapt_nse(result)
print(f'Domain axes: {nse.conventions["domain_axes"]}')

# Phase 3A: Evidence layer (lossless, auditable)
from src.xbrl.evidence import build_evidence, FilingMetadata
from src.xbrl.resolver import extract_and_resolve
from datetime import date

resolved = extract_and_resolve(
    'tests/fixtures/xbrl/tcs_consolidated.xml',
    reporting_period_end=date(2026, 3, 31),
    basis='consolidated'
)

metadata = FilingMetadata(
    filing_id='tcs_consolidated',
    symbol='TCS',
    company_name='Tata Consultancy Services',
    period_end=date(2026, 3, 31),
    basis='consolidated',
    audit_status='audited',
    xbrl_url='https://nsearchives.nseindia.com/corporate/xbrl/.../filing.xml',
    source_xml_sha256=resolved.document_sha256,
    source_xml_path=str(resolved.path),
)

evidence = build_evidence(resolved, metadata)
print(f'Evidence rows: {len(evidence)}')  # 432

# Outputs
from src.xbrl.evidence import evidence_to_json, evidence_to_csv, write_evidence_report

json_output = evidence_to_json(evidence)
csv_output = evidence_to_csv(evidence)
report = write_evidence_report(evidence, limit=10)
```

## Architecture

### Phased Pipeline

```
┌─────────────────────────────────────────────────────────────────────┐
│ Phase 1: NSE Discovery & Download                                   │
│   src/nse/{client,discovery,downloader,revision,normalization,      │
│         models,errors}.py                                           │
│   → FilingResult, XBRLDownloadResult, metadata.json + filing.xml    │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 2A: XBRL Inspection (read-only)                               │
│   src/xbrl/{loader,recon,fingerprint}.py                            │
│   → ReconReport, ContextInfo, FactInfo, UnitInfo                    │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 2B: Corpus Reconnaissance (documented)                        │
│   docs/xbrl_reconnaissance.md                                       │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 2C: Generic Fact Engine + NSE Adapter                         │
│   src/xbrl/{models,contexts,units,facts,fact_engine,adapter/nse}.py │
│   → FactExtractionResult, NSEExtraction                             │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 2D: Context Semantics & Resolver                              │
│   src/xbrl/{contexts,resolver}.py                                   │
│   → ResolvedExtraction, ResolvedContext, ResolvedFact               │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 2.5: Snippet Index Optimization                               │
│   O(1) fact/context/unit snippet lookup; 180x speedup (design doc)  │
├─────────────────────────────────────────────────────────────────────┤
│ Phase 3A: Financial Fact Evidence Layer                             │
│   src/xbrl/evidence.py                                              │
│   → FinancialFactEvidence (JSON/CSV/report)                         │
├─────────────────────────────────────────────────────────────────────┤
│ Semantic Registry (experimental)                                    │
│   src/xbrl/semantic_registry.py                                     │
│   → Concept registry from evidence                                  │
└─────────────────────────────────────────────────────────────────────┘
```

### Design Principles

- **Zero `float()`** in `src/xbrl/` — all numeric interpretation via `Decimal` (enforced by `audit_static.py`)
- **No canonical financial mapping** — preserves raw XBRL concepts only
- **Fail-loud validation** — count mismatches raise `XBRLStructureError`; evidence generation raises `EvidenceGenerationError` on any provenance/structural inconsistency
- **Byte-exact provenance** — SHA-256 on every download and fixture; `.gitattributes` enforces `-text` (no line-ending conversion)
- **Deterministic output** — sorted keys, no randomness, `source_ordinal` ordering

## Project Structure

```
XBRL_parser/
├── src/
│   ├── nse/                    # Phase 1: NSE API pipeline
│   │   ├── client.py           # NSE Integrated Filing API client
│   │   ├── discovery.py        # Filing discovery & selection (with CLI)
│   │   ├── downloader.py       # Streaming download with SHA-256 (function only)
│   │   ├── revision.py         # Latest submission selection
│   │   ├── normalization.py    # Date/basis/audit normalization
│   │   ├── models.py           # FilingResult, XBRLDownloadResult
│   │   └── errors.py           # NSE-specific exceptions
│   │
│   └── xbrl/                   # Phases 2A–3A: XBRL processing
│       ├── loader.py           # Strict XML load + snippet indexes
│       ├── recon.py            # Read-only inspection (Phase 2A)
│       ├── fingerprint.py      # Canonical context/unit fingerprints
│       ├── models.py           # Frozen slotted dataclasses
│       ├── contexts.py         # Context parsing + period classification
│       ├── units.py            # Unit parsing + fingerprints
│       ├── facts.py            # Fact extraction
│       ├── fact_engine.py      # Orchestrator + count validation
│       ├── resolver.py         # Phase 2D resolution layer
│       ├── evidence.py         # Phase 3A evidence layer
│       ├── report.py           # Phase 2B report generator
│       ├── semantic_registry.py # Experimental concept registry
│       ├── adapter/
│       │   └── nse.py          # NSE-specific conventions
│       └── errors.py           # XBRL-specific exceptions
│
├── tests/
│   ├── fixtures/xbrl/
│   │   ├── *.xml               # 5 real specimens (TCS, LT, ITC)
│   │   └── synthetic/          # 19+ edge-case fixtures
│   ├── test_client.py              # 11 tests
│   ├── test_discovery.py           # 20 tests
│   ├── test_downloader.py          # 14 tests
│   ├── test_normalization.py       # 42 tests
│   ├── test_recon.py               # 69 tests
│   ├── test_revision_selection.py  # 12 tests
│   ├── test_fact_engine.py         # 27 tests (22 stress cases)
│   ├── test_nse_adapter.py         # 12 tests
│   ├── test_phase2d.py             # 39 tests
│   ├── test_evidence.py            # 37 tests (T01–T35 + 2 report tests)
│   ├── test_semantic_registry.py   # 22 tests
│   └── conftest.py
│
├── data/
│   ├── raw/nse/                # Byte-exact downloads + metadata
│   │   ├── xbrl/<symbol>/<period>/<basis>/<audit>/<submission>/
│   │   └── <symbol>/<period>/<timestamp>_p<page>.json
│   └── scratch/                # Ephemeral (gitignored)
│
├── docs/
│   ├── xbrl_reconnaissance.md  # Phase 2B corpus analysis (32 KB)
│   ├── phase2d_design.md
│   ├── phase2d_post_implementation_audit.md
│   ├── phase3a_design.md
│   ├── phase2_5_xbrl_information_reconnaissance.md
│   ├── phase3b_reconnaissance.md
│   ├── phase3b_semantic_boundary.md
│   ├── phase3c_taxonomy_contract.md
│   ├── phase3c_post_implementation_audit.md
│   └── arelle_taxonomy_recovery.md
│
├── audit_static.py             # Static checks: zero float, no canonical mapping, etc.
├── requirements.txt
├── pytest.ini
├── .gitignore
├── .gitattributes
└── PHASE2D_AUDIT_REPORT.md
```

## Corpus (Phase 2B)

Five NSE Reg 33 Ind AS XBRL instance documents (period end 2026-03-31), all referencing taxonomy `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt` (schemaRef: `in-capmkt-ent-2026-01-31.xsd`):

| Specimen | Facts | Contexts | Text Facts* | Basis | Submission |
|----------|-------|----------|-------------|-------|------------|
| TCS Consolidated | 432 | 84 | 10 | consolidated | Original |
| TCS Standalone | 11,611 | 3,172 | 8,061 | standalone | Original |
| LT Consolidated | 501 | 126 | — | consolidated | Original |
| LT Standalone | 9,737 | 2,409 | 6,284 | standalone | Revision (latest) |
| ITC Consolidated | 398 | 66 | — | consolidated | Original |

*Text fact counts from Phase 2B report (`docs/xbrl_reconnaissance.md`); "—" = not documented in report.

**Key corpus findings:**
- Zero `scale` / `sign` attributes; negativity is purely lexical
- `decimals` is precision marker (e.g. `-7`), never multiplier
- No presentation linkbase; statement boundaries not inferable
- Line-item encoding: `xbrldi:typedMember` with domain values (not empty explicitMember)

## CLI Tools (Module Entry Points)

```bash
# Discover NSE filing metadata
python -m src.nse.discovery \
  --symbol TCS \
  --period-end 2026-03-31 \
  --basis consolidated \
  --audit audited \
  [--issuer "Tata Consultancy Services"] \
  [--no-verify-urls] \
  [-v]

# Download XBRL with SHA-256 provenance
# No CLI entry point — use download_xbrl() function from src.nse.downloader
```

> **Note**: `discovery.py` has a CLI (`python -m src.nse.discovery`). `downloader.py` exposes only the `download_xbrl()` function — no `__main__` entry point. The unified `nse-xbrl` console script is installed via `pip install -e .` (see [CLI](#cli)).

## CLI (`nse-xbrl`)

Installed console script with four commands. All output is deterministic JSON
(sorted keys); errors print to stderr with a non-zero exit code.

```bash
# Discover NSE filing metadata
nse-xbrl discover --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# Discover + download the XBRL instance with SHA-256 provenance
nse-xbrl download --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited

# Assemble P&L / Balance Sheet / Cash Flow panels (multi-year)
nse-xbrl assemble --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026

# Assemble panels and run financial statement validation
nse-xbrl validate --symbol TCS --period-end 2026-03-31 --basis consolidated --audit audited --years 2025,2026
```

`validate` runs three checks (see `src/xbrl/validation.py`):

| Check | Rule |
|-------|------|
| `balance_sheet` | Total Assets == Total Equity + Liabilities (exact Decimal comparison) |
| `cash_flow` | CashBegin + Operating + Investing + Financing + FX == CashEnd |
| `pbt_consistency` | P&L ProfitBeforeTax == Cash Flow ProfitBeforeTax |

Missing facts never fail silently with zero: `passed=false`, `message="FACT_MISSING"`.
No float, no aggregation, no sign inference, no label matching.

## Core API Reference

### Fact Engine (`src.xbrl.fact_engine`)

```python
from src.xbrl import extract_document
from src.xbrl.models import FactExtractionResult

result: FactExtractionResult = extract_document(
    path: str | Path,
    filing_id: str | None = None,
    reporting_period_end: date | None = None,  # inferred from 31-Mar instants if omitted
    basis: str | None = None,                   # caller-supplied only; never inferred
) -> FactExtractionResult
```

**Returns `FactExtractionResult` with:**
- `filing_id`, `path`, `document_sha256`
- `contexts: tuple[Context, ...]` — with `period_class` (fy_end_instant, interim_instant, full_financial_year, quarter, year_to_date, previous_year_duration, other_duration, other_instant, forever, unknown)
- `units: tuple[Unit, ...]` — with canonical fingerprints
- `facts: tuple[RawFact, ...]` — exact lexical values, `Decimal` interpretation, dimension tuples
- `validation: ExtractionValidation` — independent XML count vs parsed count; mismatch → `XBRLStructureError`

### NSE Adapter (`src.xbrl.adapter.nse`)

```python
from src.xbrl import adapt_nse
from src.xbrl.adapter.nse import NSEExtraction, NSEFactView

nse: NSEExtraction = adapt_nse(result: FactExtractionResult)
```

**Adds NSE-specific conventions:**
- `nse.views: tuple[NSEFactView, ...]` — per-fact `line_item_group_key`, `line_item_index`, `description_fact_ordinal`
- `nse.conventions["domain_axes"]` — axes carrying typed-member domain values
- `nse.conventions["rpt_template_repetition"]` — max lines per (concept, domain axis)
- `nse.conventions["context_id_families"]` — One/Four/I/D prefix counts
- `nse.conventions["axis_sets"]` — 16 axes (identical across TCS/LT/ITC)

### Evidence Layer (`src.xbrl.evidence`)

```python
from src.xbrl.evidence import (
    build_evidence, FilingMetadata, FinancialFactEvidence,
    evidence_to_json, evidence_to_csv, write_evidence_report
)
from src.xbrl.resolver import extract_and_resolve

resolved = extract_and_resolve(path, reporting_period_end, basis)
metadata = FilingMetadata(...)  # from Phase 2A metadata.json
evidence: tuple[FinancialFactEvidence, ...] = build_evidence(resolved, metadata)

# Outputs (all deterministic)
json_str = evidence_to_json(evidence)      # Decimal as string, sorted keys
csv_str = evidence_to_csv(evidence)        # Nested dims as JSON cell, pipe-delimited units
report = write_evidence_report(evidence)   # Human-readable with disclaimer
```

**`FinancialFactEvidence` fields (immutable, frozen):**
- Identity: `evidence_id`, `fact_id`, `filing_id`, `source_ordinal`
- XBRL: `qname`, `namespace_uri`, `local_name`
- Value: `raw_value`, `interpreted_value` (Decimal/None), `decimals`, `scale`, `nil`, `value_type`
- Context: `context_ref`, `context_fingerprint`, `period_type`, `period_class`, `start_date`, `end_date`, `instant`, `entity_scheme`, `entity_identifier`
- Dimensions: `tuple[DimensionEvidence, ...]` — each with `dimension_qname`, `member_kind`, `member_qname`, `member_value`, `raw_typed_value`, `container`, `axis_qname`
- Unit: `unit_ref`, `unit_fingerprint`, `unit_measures`, `unit_numerator`, `unit_denominator`, `unit_is_divide`
- Provenance: `symbol`, `company_name`, `period_end`, `basis`, `audit_status`, `xbrl_url`, `source_xml_sha256`, `source_xml_path`
- Raw XML: `raw_fact_xml`, `raw_context_xml`, `raw_unit_xml`

### Semantic Registry (`src.xbrl.semantic_registry`) — Experimental

```python
from src.xbrl.semantic_registry import build_registry_from_evidence

registry = build_registry_from_evidence(evidence_rows)
# Registry maps concepts to semantic types, statement roles, etc.
```

## Outputs

| Output | Format | Description |
|--------|--------|-------------|
| `FactExtractionResult` | Python object | Core extraction with validation |
| `NSEExtraction` | Python object | NSE-adapted views + conventions |
| `FinancialFactEvidence` | Python object | Auditable evidence rows |
| JSON | String | Lossless, `Decimal` as string, sorted keys |
| CSV | String | Tabular projection; nested dims as JSON cell |
| Report | String | Human-readable with disclaimer |

**Example JSON snippet:**
```json
{
  "evidence_id": "a1b2c3d4e5f6g7h8",
  "fact_id": "a1b2c3d4e5f6g7h8",
  "qname": "{http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt}ProfitLossForPeriod",
  "raw_value": "137840000000",
  "interpreted_value": "137840000000",
  "decimals": "-7",
  "nil": false,
  "value_type": "numeric",
  "period_class": "full_financial_year",
  "dimensions": [],
  "unit_measures": ["iso4217:INR"]
}
```

**Report disclaimer (always included):**
> The displayed facts are XBRL facts, NOT canonical financial statement line items. No semantic mapping has been applied. Concept names are observed local names, not financial labels.

## Limitations

| Area | Status | Details |
|------|--------|---------|
| **License** | MIT | `LICENSE` file; see license notice below |
| **Packaging** | src layout | `pyproject.toml` (setuptools), `pip install -e .` |
| **Console scripts** | `nse-xbrl` | discover / download / assemble / validate (see [CLI](#cli)) |
| **CI/CD** | GitHub Actions | `.github/workflows/tests.yml` (unit tests offline; integration suite best-effort) |
| **Arelle validation** | Blocked | PyPI `arelle==2.2` fails on Python ≥3.10 (`collections.MutableSet`) |
| **Taxonomy resolution** | Not supported | NSE does not ship taxonomy; schemaRef is relative |
| **iXBRL parsing** | Not implemented | Fetched but not parsed (no iXBRL processor) |
| **Phase 3B (Semantic mapping)** | Planned | Blocked on 2026 taxonomy publication |
| **Phase 3C/3D (Statements)** | Planned | Requires Phase 3B |
| **Python version** | 3.12+ | Uses `zoneinfo` (3.9+), `dataclasses.slots` (3.10+) — tested on 3.12/3.13 |

## Testing

```bash
# Run all tests (requires src on PYTHONPATH via tests/conftest.py)
python -m pytest -q

# Phase-specific
python -m pytest tests/test_client.py -v              # 11 tests
python -m pytest tests/test_discovery.py -v           # 20 tests
python -m pytest tests/test_downloader.py -v          # 14 tests
python -m pytest tests/test_normalization.py -v       # 42 tests
python -m pytest tests/test_recon.py -v               # 69 tests
python -m pytest tests/test_revision_selection.py -v  # 12 tests
python -m pytest tests/test_fact_engine.py -v         # 27 tests (22 stress cases)
python -m pytest tests/test_nse_adapter.py -v         # 12 tests
python -m pytest tests/test_phase2d.py -v             # 39 tests
python -m pytest tests/test_evidence.py -v            # 37 tests (T01–T35 + 2 report tests)
python -m pytest tests/test_semantic_registry.py -v   # 22 tests
python -m pytest tests/test_validation.py -v           # V01–V07 (statement validation layer)
python -m pytest tests/test_cli.py -v                  # nse-xbrl CLI (offline, mocked)

# Static audit (zero float, no canonical mapping, validation-layer checks, etc.)
python audit_static.py
```

**Fixtures:**
- 5 real specimens in `tests/fixtures/xbrl/` (byte-exact copies from `data/raw/nse/xbrl/`)
- 19+ synthetic fixtures in `tests/fixtures/xbrl/synthetic/` (nil, forever, typedMember, prefix aliasing, malformed, duplicate context IDs, dimension ordering, etc.)

## Current Status (2026-08-16)

- ✅ **305 tests passing** (0 failures, 0 skipped)
- ✅ Phase 1–2D implementation complete
- ✅ Phase 2.5 optimization complete (snippet indexes; speedup from design doc)
- ✅ Phase 3A evidence layer complete (JSON/CSV/report, fail-loud)
- ✅ Semantic Registry experimental module (22 tests)
- 📋 Phase 3B/3C/3D: Design only (not implemented)
- 📋 Packaging, licensing, CI/CD: Not yet addressed

## Repository Hygiene

- `.gitignore`: excludes `data/scratch/`, `__pycache__/`, `.pytest_cache/`, `*.part`
- `.gitattributes`: `* -text` (byte-exact SHA-256 preservation for XML fixtures)
- No secrets committed; API tokens only in runtime environments

## License

MIT License. See [LICENSE](LICENSE) for the full text.

---

*No external XBRL library. No LLM. No canonical financial mapping. Pure Python stdlib + `requests`.*
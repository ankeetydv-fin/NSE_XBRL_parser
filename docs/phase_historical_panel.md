# Phase Historical Panel: Multi-Year Financial Statement Assembly

## Overview

This document describes the **Historical Panel** assembly layer for NSE XBRL primary-source financial data. The Historical Panel builds a side-by-side multi-year panel of XBRL-reported financial facts for a given company (symbol, basis, audit_status) across multiple Indian financial years (April → March; e.g., FY2026 = 2025-04-01 → 2026-03-31).

Every cell in the panel is traceable to:
```
NSE filing → XBRL URL → downloaded XML → SHA-256
→ RawFact → FinancialFactEvidence
```

## Architectural Boundaries (Hard Constraints)

Per the project plan §2, this layer enforces:

- **No canonical mapping** — "Revenue", "PAT", "EBITDA", etc. are never used as mapping keys or values
- **No statement reconstruction** — No P&L, Balance Sheet, or Cash Flow reconstruction from raw XBRL alone
- **No calculations or ratios** — No derived metrics
- **No LLM or semantic inference** — Pure structural processing only
- **No taxonomy required** — Works with raw XBRL facts only
- **Missing ≠ Zero** — Missing values are `None` with status `ABSENT` or `UNAVAILABLE`, never `0`
- **Decimal only** — Zero `float` anywhere in this module; all numeric values use `Decimal`

## Core Data Models

### HistoricalLineItemIdentity
Stable structural identity for one line item across financial years. The `identity_id` SHA-256 is derived from a canonical tuple that excludes mutable metadata (label, filing_id, source_ordinal, raw context_id).

**Canonical tuple** (plan §5.1):
```
(statement_section or "", concept_qname, namespace_uri, local_name,
 sorted_dimensions, unit_measure or "", context_signature)
```

Two facts from different filings that represent the same concept × context × dimensions × unit will share the same `identity_id`.

### Observation
One cell in the historical panel (plan §5.2).

| Field | Type | Description |
|-------|------|-------------|
| `identity_id` | str | Links to HistoricalLineItemIdentity |
| `financial_year` | int | Indian FY end year |
| `filing_id` | Optional[str] | NSE filing identifier |
| `value` | Optional[Decimal] | Interpreted value (only when status=OBSERVED) |
| `raw_value` | Optional[str] | Raw lexical value from XBRL |
| `status` | ObservationStatus | OBSERVED / ABSENT / UNAVAILABLE |
| `unit` | Optional[str] | Unit measure |
| `source_ordinal` | Optional[int] | Document position |
| `evidence_id` | Optional[str] | Evidence row ID |
| `xbrl_sha256` | Optional[str] | SHA-256 of source XML |
| `period_class` | Optional[str] | Period classification |
| `dimensions` | Optional[tuple] | Dimension tuples |

**Status semantics:**
- `OBSERVED` — Fact exists; `value` is a `Decimal` (may be zero)
- `ABSENT` — Identity known from another year but no matching fact found for this year
- `UNAVAILABLE` — No XBRL available for this year (download failed, or no XBRL URL present)

### PresentationLink
Link between one iXBRL presentation item and one evidence fact (plan §7).

| Field | Type | Description |
|-------|------|-------------|
| `presentation_item_order` | int | PresentationLineItem.order |
| `evidence_id` | str | Linked FinancialFactEvidence evidence_id |
| `match_type` | MatchType | CONCEPT_AND_CONTEXT / CONCEPT_AND_DIMENSIONS / CONCEPT_ONLY |
| `confidence` | MatchConfidence | HIGH / LOW |
| `value_match` | Optional[bool] | True = displayed value reconciles; False = mismatch; None = not checked |

### HistoricalFilingSnapshot
One financial year's complete data (plan §5.3).

### HistoricalLineItem
One row in the historical panel (plan §5.4).

### HistoricalPanel
Final side-by-side multi-year panel (plan §5.4).

## Key Algorithms

### 1. Identity Derivation (derive_identity_from_evidence)
Creates a stable `HistoricalLineItemIdentity` from a `FinancialFactEvidence` row. Uses `_ev_base_key` to compute a deterministic key from:
- concept_qname, namespace_uri, local_name
- sorted dimensions (dimension_qname, member_kind, member_qname, member_value, container)
- unit measure (from `_first_unit_measure`)
- context signature (from `_derive_context_signature`)

When duplicates exist within a filing (e.g., RPT template repetitions), `include_ordinal=True` adds `source_ordinal` to the hash to keep duplicates distinct.

### 2. Presentation ↔ Evidence Linking (link_presentation_to_evidence)
Matches iXBRL presentation rows to XBRL evidence facts:

**Priority:**
1. `concept_ref` exactly equals `evidence.qname` (primary key)
   - a. Also `context_ref` matches → CONCEPT_AND_CONTEXT, HIGH
   - b. Also `unit_ref` matches → CONCEPT_AND_DIMENSIONS, HIGH
   - c. Concept only (single candidate) → CONCEPT_ONLY, LOW
2. For NSE pure-HTML filings (`concept_ref is None`): no reliable link possible without concept identity. Value-only matching is NOT performed.

A value-match sanity check is always attempted when possible but never blocks the link.

### 3. Panel Assembly (build_historical_panel)
Assembles `HistoricalPanel` from per-year snapshots (plan §8):

1. **Compute global duplicate keys** — Which (concept × context × dims × unit) combinations are duplicated in ANY snapshot (those need `source_ordinal` in the identity hash for disambiguation)
2. **Build section/label maps** — From the latest OBSERVED snapshot's presentation links, keyed by structural base-key (not evidence_id, which changes each year)
3. **Derive identities consistently** — For every evidence fact in every OBSERVED snapshot, using consistent `include_ordinal` and `statement_section` across all years
4. **Fill observations** — For each identity × year, create an `Observation`
5. **Deterministic sort** — Section → source_ordinal → qname → context_signature

### 4. Serialisation
- **panel_to_json** — Lossless JSON; `value` fields are strings (`str(Decimal)`); no JSON numbers; keys sorted; deterministic across runs
- **panel_to_csv** — Deterministic tabular projection; one row per (line_item × financial_year); nested structures JSON-encoded in cells
- **panel_to_report** — Human-readable side-by-side text panel

## Test Suite (H01–H30)

| ID | Test | Expected |
|----|------|----------|
| H01 | Single-year snapshot for TCS FY2026 consolidated | Evidence count > 0, no loss |
| H02 | Five-year panel for TCS FY2022–FY2026 | All years present or UNAVAILABLE |
| H03 | Union of identities includes missing-year None | `status = ABSENT` |
| H04 | Observed zero vs absent | `value=0, status=OBSERVED` vs `value=None, status=ABSENT` |
| H05 | Presentation row linked to correct evidence | Match by concept+context |
| H06 | Presentation row without match | Not linked, no error |
| H07 | Duplicate RPT facts remain distinct | Separate rows in panel |
| H08 | Missing XBRL year | `UNAVAILABLE` for all cells |
| H09 | No QName label inference | Static audit: no string matching `Revenue` etc. |
| H10 | Decimal only | No float in new code |
| H11 | Deterministic output | Same input → same JSON/CSV |
| H12 | Provenance chain | Evidence ID → SHA256 → filing |
| H13 | iXBRL extraction returns expected sections for TCS | >0 sections |
| H14 | iXBRL concept_ref present for TCS | Some rows have concept_ref |
| H15 | Cross-year concept difference remains separate | Two identities |
| H16 | HistoricalLineItemIdentity excludes label | Label change doesn't alter ID |
| H17 | Unit mismatch prevents link | Not linked |
| H18 | Context mismatch prevents link | Not linked |
| H19 | Value mismatch does not break link | Link with warning |
| H20 | Performance: TCS standalone extraction < 5s | Pass |
| H21 | JSON output lossless | Nested dimensions preserved |
| H22 | CSV projection deterministic | Nested JSON string in cell |
| H23 | No statement classification from labels | Static audit |
| H24 | Full existing suite passes | No regression |
| H25 | Historical panel for LT FY2026 standalone revision | Revision selected |
| H26 | iXBRL parser runs on real TCS iXBRL HTML | >0 PresentationLineItem rows or documented warning |
| H27 | Cross-year duplicate disambiguation | No incorrect row alignment |
| H28 | JSON output byte-identical | Same input → same bytes |
| H29 | panel_to_csv includes status column | OBSERVED/ABSENT/UNAVAILABLE values |
| H30 | Static audit scans for prohibited terms | No canonical labels, no float |

## Usage Example

```python
from src.xbrl.historical import assemble_historical_panel

# Build a 5-year panel for TCS consolidated audited
result = assemble_historical_panel(
    symbol="TCS",
    basis="consolidated",
    audit_status="audited",
    financial_years=[2022, 2023, 2024, 2025, 2026],
    data_dir="data",
    verify_urls=False,
)

panel = result.panel
warnings = result.warnings

# Export to JSON
json_output = panel_to_json(panel)

# Export to CSV
csv_output = panel_to_csv(panel)

# Human-readable report
report = panel_to_report(panel)
```

## iXBRL Integration

The panel integrates iXBRL presentation data when available:
1. Downloads iXBRL HTML from filing's `ixbrl_url`
2. Extracts presentation rows via `extract_presentation()`
3. Links presentation rows to evidence facts via `link_presentation_to_evidence()`
4. Uses latest year's presentation for section/label metadata

**Note:** NSE iXBRL files (observed corpus: TCS, LT, ITC FY2026) are rendered XHTML 1.0 Transitional containing NO ix:* attributes and NO contextRef/unitRef on data cells. Structure is recovered from visual HTML layout (headings, table CSS classes, column order). The parser handles both pure-HTML and inline-XBRL formats.

## Provenance Chain

Every cell maintains full provenance:
```
Observation.evidence_id → FinancialFactEvidence.evidence_id
    → FinancialFactEvidence.source_xml_sha256 (SHA-256 of source XML)
    → HistoricalFilingSnapshot.xbrl_sha256 (same hash)
    → FilingMetadata.xbrl_url (source URL)
    → NSE filing (seq_id, period_end, basis, audit_status)
```

## Determinism Guarantees

- **Identity IDs**: SHA-256 of canonical tuple → identical across runs
- **JSON output**: `json.dumps(..., sort_keys=True, ensure_ascii=False)` → byte-identical
- **CSV output**: Deterministic column order, JSON-encoded nested structures
- **Panel row order**: Sorted by (section, first source_ordinal, concept_qname, context_signature)

## Performance

- TCS standalone (11,611 facts) extraction: < 5 seconds
- Memory efficient: streams evidence, builds indices in memory
- Caching: ResolvedExtractions cached per fixture in tests

## Known Limitations

1. **No inline XBRL in NSE corpus** — Current NSE iXBRL files are pure HTML; `concept_ref`, `context_ref`, `unit_ref` are always `None`. Linking relies on future filings adopting inline XBRL attributes.
2. **No semantic alignment** — Cross-year concept identity is purely structural (qname + context + dimensions + unit). Label changes don't affect identity.
3. **Duplicates preserved** — RPT template repetitions create many identical-looking rows; distinguished by `source_ordinal`.
4. **No statement classification** — The panel uses XBRL local names or iXBRL labels; no P&L/BS/CF classification is applied.
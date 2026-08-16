# NSE XBRL Parser

Deterministic, standards-aware XBRL 2.1 fact extractor for NSE Reg 33 Ind AS
financial results. No external XBRL library; pure Python 3.13 + stdlib.

## Phases

### Phase 1: Discovery & Infrastructure
- `download_xbrl` integrity layer: revision selection, SHA-256 provenance,
  byte-exact fixture materialization
- Tests: 99 passing

### Phase 2A: XBRL Discovery
- `recon.py` / `inspect.py` / `report.py`: read-only inspection utilities
- Namespace map extraction (regex fallback for dropped `xmlns`)
- `fingerprint.py`: canonical context/unit fingerprints
- Fixtures: 5 real specimens (TCS, LT, ITC) + provenance tests

### Phase 2B: Reconnaissance (Completed)
**Corpus**: 5 NSE Reg 33 Ind AS XBRL instance documents (period end 2026-03-31)
- All reference same taxonomy: `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt`
- SchemaRef: `in-capmkt-ent-2026-01-31.xsd`
- Zero `scale` / `sign` attributes; negativity is purely lexical
- `decimals` is precision marker (e.g. `-7`), never multiplier
- No presentation linkbase; statement boundaries not inferable
- TCS standalone: 11,611 facts (8,061 text); TCS consolidated: 432 facts
- Line-item encoding: **typedMember with domain values** (see Phase 2C correction)
- Arelle 2.2 (PyPI) fails import on Python >= 3.10 (`collections.MutableSet`)

**Outputs**:
- `docs/xbrl_reconnaissance.md` (32 KB, 23 sections)
- `data/scratch/arelle/arelle_import_failure.txt` (verbatim error)
- 69 recon tests passing

### Phase 2C: Generic Fact Engine + NSE Adapter (Completed)

**Generic XBRL 2.1 layer** (`src/xbrl/*`):
- `models.py`: frozen slotted dataclasses (`DimensionMember`, `Context`, `Unit`,
  `RawFact`, `FactExtractionResult`, `ExtractionValidation`)
- `contexts.py`, `units.py`, `facts.py`, `fact_engine.py`: parse + validate
- `loader.py`: strict XML load with namespace map extraction
- **Count validation**: independent XML element count vs parsed count; mismatch
  raises `XBRLStructureError`
- Zero `float()` in `src/xbrl/`; all numeric `Decimal`

**NSE Adapter** (`src/xbrl/adapter/nse.py`):
- Domain-axis line items (typedMember domain values, not empty explicitMember)
- RPT template repetition (max lines per concept/axis)
- DescriptionOf{Concept} pairing via shared context + document order
- Context-ID families (One/Four/I/D prefixes)
- Axis sets (16 axes, identical across TCS/LT/ITC)

**Critical Correction to Phase 2B**:
The raw XML uses `xbrldi:typedMember` with child domain elements
(`OtherCurrentLiabilitiesDomain1/2/3...`), not empty explicitMember. Phase 2B's
recon layer dropped typed values → "semantic duplicates" and "360 exact dup
groups" were artifacts. True structure: one context per line item with distinct
typed value. Engine fixed; adapter updated.

**Tests**: 205 total (25 fact engine + 12 adapter + 168 prior) — all pass
- 22 stress cases for fact engine
- 9 adapter convention tests
- All 5 specimen counts match Phase 2B baseline

**Arelle Referee** (non-blocking, separate Python 3.11 env):
| Attempt | Result |
|---|---|
| PyPI `arelle==2.2` | Import fails (`collections.MutableSet` removed) |
| GitHub `arelle-release` 2.44.3.dev22 | Imports OK; facts to `undefinedFacts` (taxonomy URL unavailable) |

Full outcome: `data/scratch/arelle2/Arelle_referee_outcome.md`

### Phase 2D: Context Semantics (Completed)
- `contexts.py`: period semantics (`fy_end_instant`, `other_instant`,
  `interim_instant`, `fy_end_duration`, `other_duration`, `interim_duration`)
  driven by comparative-year handling, not hard-coded fiscal bounds
- `units.py`: canonical unit fingerprinting with measure normalization
- `facts.py`: `other_instant`/`other_duration` fields; explicit
  `dimensions` tuple per fact (axis, member, kind, container)
- Typed-member facts expose `raw_typed_value` verbatim XML (previously dropped)
- Resolved layer `resolver.py`: `ResolvedContext`/`ResolvedFact` with
  context/unit resolution and semantic classification
- Design: `docs/phase2d_design.md`; audit: `PHASE2D_AUDIT_REPORT.md`
- Tests: 246 passing

### Phase 2.5: Information Reconnaissance (Completed)
- Corpus-wide fact census: namespace, value-type, period, dimensions, units
- Verdict: no taxonomy-dependent extraction, no canonical mapping, no
  statement reconstruction required for pure evidence collection
- Performance: single-pass snippet-index load (O(1) fact/context/unit
  snippet lookup); TCS standalone resolution 147.4s → 0.82s
- Design: `docs/phase2_5_xbrl_information_reconnaissance.md`

### Phase 3A: Financial Fact Evidence Layer (Completed)
- `evidence.py`: `FinancialFactEvidence` rows (one per fact) with
  `evidence_id = fact_id`, verbatim raw XML snippets, dimension evidence
  (explicit + typed member inner XML), `FilingMetadata` provenance,
  deterministic JSON/CSV projections, and a human-readable evidence report
  that displays XBRL concepts only (never canonical financial labels)
- Fail-loud design: `EvidenceGenerationError` on any provenance or
  structural inconsistency; zero disk I/O during generation
- Constraints enforced by static audit + tests: no aggregation, no float,
  no LLM, no taxonomy/Arelle, no canonical mapping
- Design: `docs/phase3a_design.md`
- Tests: 283 passing

## Usage

```bash
# Run all tests
pytest -q

# Extract facts from an XBRL instance
python -c "
from src.xbrl import extract_document, adapt_nse
result = extract_document('tests/fixtures/xbrl/tcs_consolidated.xml')
print(f'{len(result.facts)} facts, {len(result.contexts)} contexts, {len(result.units)} units')
nse = adapt_nse(result)
print(f'Domain axes: {nse.conventions[\"domain_axes\"]}')
"
```

## Repository Hygiene

- `.gitignore`: excludes `data/scratch/` (Arelle artifacts, temp files)
- `.gitattributes`: `* -text` (byte-exact SHA-256 preservation for XML fixtures)
- No secrets committed; PyPI/venv tokens only in runtime environments
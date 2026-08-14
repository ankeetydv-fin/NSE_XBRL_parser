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
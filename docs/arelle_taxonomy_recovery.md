# Arelle Taxonomy Recovery Record — Phase 2C

**Date of investigation:** 2026-08-15
**Outcome:** **OUTCOME B**
**Conclusion:** Arelle fact-level comparison for the 2026 specimens = **NOT PERFORMED** (external validation limitation, not a parser defect).

This document records the full evidence trail of the official-source taxonomy investigation performed during Phase 2C. It is historical documentation. Arelle is **not** a production dependency, is **not** required for Phase 2D, and must **not** be removed from historical documentation. It remains a deferred independent referee.

---

## 1. Package Source URL

Primary package investigated (official NSE source):

```
https://nsearchives.nseindia.com/web/sites/default/files/inline-files/Taxonomy%20Integrated%20filing%20finance%20%28IndAS%29.zip
```

Additional official NSE archive URLs inspected (all read-only, no execution of contents):

```
https://nsearchives.nseindia.com//web/mediaattachment/2026-07/Taxonomy_Archives_20260731164437.zip
https://nsearchives.nseindia.com//web/mediaattachment/2026-07/Integrated_Filing_Finance_Ind_AS_20260706165729.zip
```

Source discovery page: `https://www.nseindia.com/static/companies-listing/xbrl-information`

## 2. Download Result

| Package URL | Result |
|-------------|--------|
| Primary inline-files ZIP (`Taxonomy Integrated filing finance (IndAS).zip`) | **Downloaded OK** — 232,782 bytes; ZIP integrity verified (`testzip()` returned None = OK) |
| `Taxonomy_Archives_20260731164437.zip` | **Downloaded OK** — 8.92 MB; outer ZIP integrity OK; contains nested `Taxonomy Archives/Integrated filing (Finance) - Ind As.zip` (110,866 bytes), also ZIP-valid |
| `Integrated_Filing_Finance_Ind_AS_20260706165729.zip` | **Downloaded OK** — 916,562 bytes; ZIP integrity OK; contents are a single Excel template (not a taxonomy) |

## 3. HTTP Status

| Package URL | HTTP status |
|-------------|-------------|
| Primary inline-files ZIP | **200** (re-verified 2026-08-15 with `HEAD`) |
| `Taxonomy_Archives_20260731164437.zip` | 200 (during investigation) |
| `Integrated_Filing_Finance_Ind_AS_20260706165729.zip` | 200 (during investigation) |

## 4. Content-Type

| Package URL | Content-Type |
|-------------|--------------|
| Primary inline-files ZIP | `application/zip` (re-verified 2026-08-15) |
| `Taxonomy_Archives_20260731164437.zip` | `application/zip` (zip archive) |
| `Integrated_Filing_Finance_Ind_AS_20260706165729.zip` | `application/zip` (zip archive) |

## 5. Content-Length

| Package URL | Content-Length header |
|-------------|----------------------|
| Primary inline-files ZIP | **232782** (re-verified 2026-08-15) |
| `Taxonomy_Archives_20260731164437.zip` | 9,348,494 (8.92 MB) |
| `Integrated_Filing_Finance_Ind_AS_20260706165729.zip` | 916,562 |

## 6. Actual Byte Size (on disk / download)

| Package URL | Actual bytes |
|-------------|--------------|
| Primary inline-files ZIP | **232,782** |
| `Taxonomy_Archives_20260731164437.zip` (outer) | 8.92 MB; nested `Integrated filing (Finance) - Ind As.zip` = 110,866 |
| `Integrated_Filing_Finance_Ind_AS_20260706165729.zip` | 916,562 (single `.xlsm`, 934,499 bytes) |

The Content-Length header (232782) exactly equals the actual byte size (232,782), confirming a complete download with no truncation.

## 7. SHA-256

Primary package (`Taxonomy Integrated filing finance (IndAS).zip`, 232,782 bytes):

```
d06512f59f06a6ca126a90f185884a5679c9c666c0ab1c9d38b32449004c0441
```

## 8. ZIP Integrity Result

| Package | Result |
|---------|--------|
| Primary inline-files ZIP | `zipfile.testzip()` returned `None` — **OK** |
| `Taxonomy_Archives_20260731164437.zip` (outer) | `None` — OK |
| Nested `Integrated filing (Finance) - Ind As.zip` | `None` — OK |
| `Integrated_Filing_Finance_Ind_AS_20260706165729.zip` | `None` — OK |

## 9. Package Contents

### 9.1 Primary package (232,782 bytes) — 12 members

```
IntegratedFinance_IndAS/in-capmkt-ent-2025-01-31.xsd
IntegratedFinance_IndAS/in-capmkt-roles-2025-01-31.xsd
IntegratedFinance_IndAS/core/in-capmkt.xsd
IntegratedFinance_IndAS/core/in-capmkt-types.xsd
META-INF/catalog.xml
META-INF/taxonomyPackage.xml
(+ 6 additional members; 12 total)
```

### 9.2 Archived package (nested ZIP)

Same taxonomy under the layout `Integrated filing (Finance) _Ind As_2025-01-31/...` — identical **2025-01-31** version.

### 9.3 `Integrated_Filing_Finance_Ind_AS_20260706165729.zip`

Single member: `Integrated Filing (Finance)_Ind AS.xlsm` (934,499 bytes) — an Excel filing **template**, not a taxonomy.

## 10. Taxonomy Version

**2025-01-31.**

`taxonomyPackage.xml` metadata (primary package):

| Field | Value |
|-------|-------|
| identifier | `http://www.sebi.gov.in/xbrl/2025-01-31` |
| name | Integrated Filing Finance Taxonomy |
| version | 1.0 |
| publicationDate | **2025-01-31** |
| publisher | SEBI |
| entryPoint | `http://www.sebi.gov.in/xbrl/2025-01-31/IntegratedFinance_IndAS/in-capmkt-ent-2025-01-31.xsd` |

The latest official "Ind AS" download (2026-07) is an **Excel template**, not a taxonomy.

## 11. SchemaRef Comparison

| Side | schemaRef / namespace | Version |
|------|----------------------|---------|
| **Specimens** | `in-capmkt-ent-2026-01-31.xsd`; namespaces `http://www.sebi.gov.in/xbrl/2026-01-31/...`; header comment `IFIndAs V2.0 (06-02-2026)` | **2026-01-31** |
| **Package** | `in-capmkt-ent-2025-01-31.xsd`; namespace `http://www.sebi.gov.in/xbrl/2025-01-31/...` | **2025-01-31** |

**Mismatch:** the specimens reference the **2026-01-31** taxonomy; the only official package found is **2025-01-31**.

## 12. Catalog / Rewrite Mapping

`META-INF/catalog.xml` (primary package):

```xml
<rewriteURI rewritePrefix="../" uriStartString="http://www.sebi.gov.in/xbrl/2025-01-31/"/>
```

The catalog rewrites only the **2025-01-31** namespace. There is **no** rule mapping the `http://www.sebi.gov.in/xbrl/2026-01-31/...` namespace used by the specimens, confirming the package cannot serve the 2026 specimens.

## 13. Official Sources Searched for the 2026 Taxonomy

Bounded, official-source-only search (no unofficial/mirror/scraped sources, no 2026 acquisition attempts after the result was determined):

1. NSE XBRL information page: `https://www.nseindia.com/static/companies-listing/xbrl-information`
2. NSE searchives `mediaattachment` archive URLs (2026-07 listing) — retrieved `Taxonomy_Archives_20260731164437.zip` and `Integrated_Filing_Finance_Ind_AS_20260706165729.zip`
3. Web search scoped to official NSE/SEBI/MCA domains for a 2026-01-31 `in-capmkt-ent` package

**Result:** No official 2026-01-31 package exists. Every official NSE taxonomy package found is the **2025-01-31** version; the 2026-07 "Integrated Filing (Finance) Ind AS" download is an Excel template, not a taxonomy.

## 14. Final Outcome B Conclusion

**OUTCOME B** — An official NSE/SEBI/MCA Integrated Filing IndAS taxonomy package was found, but its version is **2025-01-31**. The current NSE specimens reference **in-capmkt-ent-2026-01-31.xsd** (2026-01-31). Because the 2025 taxonomy must **not** be used to validate the 2026 specimens, **Arelle fact-level comparison for 2026 = NOT PERFORMED**.

This is an **external validation limitation** (taxonomy distribution gap by NSE/SEBI/MCA), **not** a production parser defect. Resolution requires NSE/SEBI/MCA to publish the official 2026-01-31 package.

## 15. Exact Arelle Environment

| Component | Value |
|-----------|-------|
| Python | 3.11.9 |
| Arelle (arelle-release) | 2.44.2 (pip show) |
| Site-packages | `C:\Users\ankee\AppData\Local\Programs\Python\Python311\Lib\site-packages` |
| lxml | 6.1.1 |
| pytest | 9.1.1 |

Historical context (Phase 2B/2C scratch):
- An earlier scratch record (`data/scratch/arelle2/Arelle_referee_outcome.md`) referenced arelle-release **2.44.3.dev22** (a git build). The installed distribution is **arelle-release 2.44.2**.
- `data/scratch/arelle/arelle_import_failure.txt` documents the earlier PyPI `arelle==2.2` (LendFlo fork) ImportError under Python 3.13 (`MutableSet` from `collections`). Historical only; the current Python 3.11.9 environment imports Arelle cleanly.

## 16. Exact Arelle Commands / Scripts

Referee runner script: `data/scratch/arelle2/arelle_referee.py`

Key Arelle invocation (what the referee would run):

```python
from arelle import Cntlr, Validate

cntlr = Cntlr.Cntlr(logFileName=False)
modelXbrl = cntlr.modelManager.load("file://" + str(path.resolve()).replace(os.sep, "/"))
Validate.validate(modelXbrl)
fact_count = len(modelXbrl.facts)
```

Planned fact-level validation command (not executed because the 2026 package is unavailable):

```bash
python -m arelle.CntlrCmdLine -f <instance.xml> --validate --internetConnectivity=online --packages <taxonomyPackage.zip>
```

`RuntimeOptions` at validation time: standard Arelle defaults (entrypointFile = specimen path, internetConnectivity = online, keepOpen = False) with `packages` set to the official taxonomy ZIP.

## 17. Raw Arelle Output / Reference to Saved Output

Prior Arelle execution evidence is preserved verbatim in:

- `data/scratch/arelle2/Arelle_referee_outcome.md` — referee attempt record (TCS consolidated example: 84 contexts loaded; facts classified into `undefinedFacts` because the external 2026 schemaRef could not be resolved without a local taxonomy; arelle-release 2.44.3.dev22 build).
- `data/scratch/arelle/arelle_import_failure.txt` — verbatim PyPI `arelle==2.2` import failure under Python 3.13.

For the 2026 specimens with an available 2026 taxonomy, the expected Arelle invocation would produce a validation log; no such log exists because no valid 2026 package is available (see Section 14).

---

## 18. Decision Status

| Item | Status |
|------|--------|
| Arelle is a production dependency | **NO** |
| Arelle required for Phase 2D | **NO** |
| Arelle removed from historical documentation | **NO** (remains documented) |
| Arelle role going forward | **Deferred independent referee** |
| 2026 taxonomy validation | **Deferred** until NSE/SEBI/MCA publish the 2026-01-31 package |
| 2025 package used to validate 2026 specimens | **NO** (prohibited) |
| Unofficial/mirror/scraped taxonomy installed | **NO** |
| Contents of taxonomy ZIP executed | **NO** (inspection only) |
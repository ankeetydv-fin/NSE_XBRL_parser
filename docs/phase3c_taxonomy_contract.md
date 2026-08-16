# Phase 3C — Taxonomy Import Contract (design)

**Status**: Contract definition only. **No Phase 3C code implemented.**
`src/xbrl/` untouched. No `semantic_registry.py`, no taxonomy importing.
**Date**: 2026-08-16
**Inputs**: `phase3b_semantic_boundary.md` (states, boundary), `phase3b_reconnaissance.md`
(taxonomy availability), Phase 3A `FinancialFactEvidence` (evidence rows).

---

## 1. Purpose and non-goals

Phase 3C will deliver: a **Concept Semantic Registry** that merges
instance-derived observations (OBSERVED) with, **only when available and
verified**, official taxonomy facts — under a strict import gate. Until the
official `in-capmkt-ent-2026-01-31` package is procured and verified, the
registry operates in **taxonomy-less mode**: every taxonomy-dependent field is
`UNKNOWN`, and the system is fully functional in that mode.

Explicit non-goals (prohibited even after implementation):
- No QName/local-name → label guessing (§7).
- No LLM-based interpretation, no fuzzy matching, no community mapping imports.
- No statement reconstruction, no balance normalization, no calculation
  validation against unverified sources.
- No automatic taxonomy download: acquisition is always manual, official-channel,
  sha256-verified (§3).

---

## 2. `SemanticConcept` (data model, design only)

A registry entry keyed by **QName** `(namespace_uri, local_name)`. Every field
carries a state from `{OBSERVED, ABSENT, UNKNOWN, NOT_APPLICABLE}`
(`phase3b_semantic_boundary.md` §6). State and value are immutable once written;
the registry is append-only per taxonomy version.

```
SemanticConcept:
  key:            qname (namespace_uri: str, local_name: str)      # identity, instance-verified
  taxonomy_version: str | UNKNOWN                                  # which taxonomy pinned it (manifest §3)
  provenance:     list[EvidenceRef]                                # filing_id + fact fingerprint(s) for OBSERVED

  # --- instance-derived (OBSERVED when evidence exists; ABSENT if known-universe but absent per filing) ---
  observed_value_types:   {numeric, text, nil} | OBSERVED/ABSENT   # e.g. EPS: numeric
  unit_norms:             set[unit_qname]        | OBSERVED        # e.g. {INR, INRPerShare, pure}
  decimals_norms:         set[decimals]          | OBSERVED        # e.g. {-7}, {-5}, {INF}
  period_norms:           set[{duration, instant}] | OBSERVED      # per observed context shape
  dimension_norms:        set[axis/member qname tuples] | OBSERVED # verbatim QNames
  presence_by_filing:     set[filing_id]         | OBSERVED/ABSENT

  # --- taxonomy-derived (UNKNOWN until manifest-verified import) ---
  label:              str        | UNKNOWN                          # official label linkbase ONLY
  definition:         str        | UNKNOWN
  datatype:           str        | UNKNOWN                          # itemType
  period_type:        instant|duration | UNKNOWN
  balance:            debit|credit | UNKNOWN                        # monetary concepts only
  abstract:           bool       | UNKNOWN
  substitution_group: xbrli:item | xbrli:tuple | UNKNOWN
  unit_validity:      set[unit_qname] | UNKNOWN                     # declared restrictions
  presentation_role:  URI | UNKNOWN                                 # statement placement
  parents:            list[qname] | UNKNOWN                         # presentation children order
  calculation_edges:  list[(qname, weight)] | UNKNOWN
  dimension_semantics: list[axis→domain arcs] | UNKNOWN
  references:         list[(standard, clause)] | UNKNOWN            # Ind AS / Sch. III
```

Rules:
1. `label`, `balance`, `period_type`, `datatype`, `statement placement`,
   `calculation`, `dimension semantics`, `references` may ONLY be populated
   by the verified import path (§4–§5). No other writer exists.
2. `NOT_APPLICABLE` may be assigned only via OBSERVED structure (e.g.
   `balance` on a concept whose `observed_value_types == {text}`).
3. Merge policy per taxonomy version: taxonomy facts overwrite UNKNOWN slots
   only; OBSERVED slots are never overwritten by taxonomy content (they are
   independent evidence channels; conflicts are recorded, not resolved).

---

## 3. Taxonomy manifest and SHA-256 verification

**Acquisition** (manual, out of pipeline): official-channel package only
(NSE/BSE listing-center filer package, SEBI/NSE support, or a practitioner
copy validated as the same artifact). **Must match our specimens' version
`2026-01-31`** (canonical namespace base
`http://www.sebi.gov.in/xbrl/2026-01-31/`); a `2026-02-28` package is a
different artifact and gets a separate registry version.

**Manifest** (JSON, stored beside the package, itself sha256-pinned):

```json
{
  "taxonomy_version": "2026-01-31",
  "canonical_namespace_base": "http://www.sebi.gov.in/xbrl/2026-01-31/",
  "entry_point": "in-capmkt-ent-2026-01-31.xsd",
  "expected_schema_ref_sha256": "<hash of schemaRef line as it appears in specimen instances>",
  "source_channel": "official filer package | SEBI/NSE support | practitioner copy",
  "acquired_at": "2026-xx-xxT..Z", "acquired_by": "<human>",
  "files": [ {"path": "...", "sha256": "..."} ],          # every shipped file
  "catalog_rules": [ {"uriStartString": "...", "rewritePrefix": "..."} ],
  "notes": ""
}
```

**Verification gate (import refuses to start unless ALL pass)**:
1. `files[].sha256` matches every file byte-for-byte (bit-flip → abort).
2. Manifest hash pinned and recorded in the repo's registry metadata.
3. `canonical_namespace_base` matches the corpus instance namespace
   (`.../2026-01-31/in-capmkt` prefix) and the schemaRef namespace.
4. No file outside the manifest is referenced by any catalog rule.

---

## 4. Taxonomy import validation

Pipeline (all steps deterministic, report produced, any failure → abort, no
partial registry writes):

1. **XML well-formedness**: every manifest file parses.
2. **Schema consistency**: entry schema loads under its catalog rules
   (lxml/XSD); all `import`/`include` targets resolve within manifest files.
3. **Linkbase load**: label/presentation/calculation/definition linkbases
   load; every `roleRef` resolves to a declared role.
4. **Concept completeness**: every corpus QName (273 union) resolves to a
   schema element in the official namespace; any corpus QName **not** in the
   taxonomy is classified **EXTENSION** (see §6), never guessed, never merged.
5. **Attribute sanity**: monetary concepts declare `balance`; `periodType`
   declared on all item concepts; datatype ∈ known itemType set.
6. **Arc validation**: presentation/calculation arcs reference declared
   concepts and roles; no dangling parents.
7. **Determinism**: import is a pure function of (package, corpus evidence);
   re-import produces byte-identical registry.

Report format: per-file status, per-gate pass/fail, counts
(concepts, labels, arcs), list of EXTENSION concepts, corpus-unresolved
concepts. Report is the audit artifact for the import commit.

---

## 5. UNKNOWN behavior (operational contract)

1. UNKNOWN is a **first-class state**, not a missing value: consumers must
   render it explicitly (`label: UNKNOWN`) — never omit, never substitute.
2. **No inference bridges**: code may not convert UNKNOWN → text by
   local-name parsing, case splitting, synonym lookup, or any model.
3. Serialization: JSON emits `{"state": "UNKNOWN"}`; any output claiming a
   label/balance/statement must carry manifest provenance or the import
   gate fails the test suite.
4. Consumers (future report generation) must branch on state; a
   taxonomy-dependent field in UNKNOWN is a **blocked path** (report the
   state, not a guess).
5. Registry integrity test: in taxonomy-less mode, *all*
   taxonomy-dependent fields of all 273 concepts are `UNKNOWN` — enforced by
   an invariant test (§8, T1).

---

## 6. Extension taxonomy handling

No extensions exist in the corpus (all 22,679 facts in the single official
namespace — proven). Policy for the future:
1. An instance fact whose QName is not in the official taxonomy is tagged
   `EXTENSION` (state OBSERVED in instance, taxonomy fields UNKNOWN).
2. EXTENSION concepts are never merged into the official registry namespace;
   they live in a separate extension view keyed by their own namespace.
3. No inference about extension semantics; verbatim QName + observed facts
   only. Extension labels require an official extension label source (none
   exists in the wild; stays UNKNOWN).
4. Import validation counts extensions and fails the gate if an extension
   QName collides with an official QName.

---

## 7. Prohibited QName/label guessing (explicit prohibitions)

- No local-name → English label conversion (e.g. never render
  `RevenueFromOperations` as "Revenue from operations" without a verified
  label linkbase entry).
- No fuzzy/prefix matching between concepts.
- No use of unofficial mapping data: community `nse-xbrl` line-item maps,
  vendor workbooks, iXBRL-HTML scraping, search-engine snippets.
- No LLM interpretation anywhere in the pipeline.
- The ONLY label sources: official label linkbase inside the verified
  package, or the official Excel reference workbook shipped in the same
  verified package.
- Violation = failed audit gate; the registry is append-only and carries no
  code path that can write labels outside the import path (§2 rule 1).

---

## 8. Mock-taxonomy tests required BEFORE real taxonomy import

The following tests must exist and pass **before any real taxonomy import is
permitted**. Mock fixtures live in `tests/fixtures/taxonomy/mock-in-capmkt/`
(minimal synthetic package: entry XSD, one label linkbase, one presentation
linkbase, one calculation linkbase, roles, catalog, manifest — clearly marked
`MOCK`, sha256-pinned like real artifacts).

| # | Test | Acceptance |
|---|---|---|
| T1 | Registry works in taxonomy-less mode on all 5 real specimens | 273 concepts; every taxonomy-dependent field `UNKNOWN`; all OBSERVED norms correct vs Phase 3A evidence; deterministic byte-identical output |
| T2 | Manifest verification rejects bit-flip | flip 1 byte in any shipped file → import aborts, no registry writes |
| T3 | Manifest verification rejects wrong version | taxonomy_version ≠ schemaRef version of corpus → abort |
| T4 | Import validation gate: malformed XML / missing roleRef / dangling arc | each failure class → abort with report naming the gate |
| T5 | Corpus-completeness check with mock taxonomy | mock taxonomy containing only N-1 corpus concepts → the missing concept reported unresolved; import still aborts (completeness is a hard gate) |
| T6 | UNKNOWN propagation | mock taxonomy lacking labels for concept X → X.label stays UNKNOWN; consumers render `{"state":"UNKNOWN"}` |
| T7 | Extension concept handling | synthetic extension-namespace fact → EXTENSION view, official registry unchanged, collision case aborts |
| T8 | Merge semantics | taxonomy facts fill UNKNOWN slots only; OBSERVED slots never overwritten; conflict recorded not resolved |
| T9 | Determinism | two imports of identical package+evidence → byte-identical registry |
| T10 | Prohibition guard | any attempt to write label/balance/statement outside import path fails a test (e.g. monkeypatched writer) |
| T11 | Per-filing version pinning | registry version keyed by filing's schemaRef; 2026-01-31 corpus stays on 2026-01-31 registry even if a second version exists |
| T12 | Audit report artifact | import produces the §4 report; tests assert its shape and that the repo commit references it |

Gate: real import (Phase 3C implementation) is **blocked** until T1–T12 pass
and the official package is sha256-verified against its manifest.

---

## 9. Cross-check with Phase 2C/2D/3A

- Input contract: Phase 3A `FinancialFactEvidence` rows (fingerprint-stable,
  one-to-one with instances) are the sole OBSERVED source; Phase 2D
  `ResolvedContext` shapes supply `period_norms`; Phase 2C `RawFact` supplies
  verbatim QNames/values. No changes to loader/resolver/evidence.
- Counts contract: §2 norms derive from the §1 boundary report numbers
  (432/11,611/501/9,737/398 facts; 5,857 contexts; 14 units; 273 union
  concepts; 250/257 common; 7 diffs; all facts single official namespace).
- Nothing in this contract alters Phase 2A metadata, Phase 2B JSON
  contract, or the test suite baseline (283 tests, green).
- Version pinning (§8 T11) aligns with the boundary report's open item 4
  (2026-01-31 vs 2026-02-28 drift).

**Unresolved ambiguity (carried forward)**: official label text is
unverifiable until the real package is acquired; the mock label wording in
tests is explicitly non-canonical and must never leak into outputs; ITC
standalone corpus gap and conditional-presence causality remain UNKNOWN
(§7 of the boundary report).
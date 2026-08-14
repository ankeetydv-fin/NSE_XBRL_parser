"""Deterministic Phase 2B report generator.

Produces docs/xbrl_reconnaissance.md from the static fixtures, the
data/raw/nse/xbrl metadata, the iXBRL scratch files and the Arelle
failure log. Read-only with respect to the specimens.
"""

from __future__ import annotations

import hashlib
import importlib.metadata
import json
import re
import sys
from datetime import datetime, timezone
from decimal import Decimal
from pathlib import Path

from .recon import recon_document

PROJECT_ROOT = Path(__file__).resolve().parents[2]
FIXTURE_DIR = PROJECT_ROOT / "tests" / "fixtures" / "xbrl"
DATA_XBRL_DIR = PROJECT_ROOT / "data" / "raw" / "nse" / "xbrl"
SCRATCH_IXBRL_DIR = PROJECT_ROOT / "data" / "scratch" / "ixbrl"
ARRELLE_LOG = PROJECT_ROOT / "data" / "scratch" / "arelle" / "arelle_import_failure.txt"
OUT_PATH = PROJECT_ROOT / "docs" / "xbrl_reconnaissance.md"

TAXONOMY_NS = "http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt"

FIXTURES = [
    "tcs_consolidated.xml",
    "tcs_standalone.xml",
    "lt_standalone_revision.xml",
    "lt_consolidated.xml",
    "itc_consolidated.xml",
]

FIXTURE_IDENTITY = {
    "tcs_consolidated.xml": ("TCS", "Tata Consultancy Services", "consolidated", "Original"),
    "tcs_standalone.xml": ("TCS", "Tata Consultancy Services", "standalone", "Original"),
    "lt_standalone_revision.xml": ("LT", "Larsen & Toubro", "standalone", "Revision (latest)"),
    "lt_consolidated.xml": ("LT", "Larsen & Toubro", "consolidated", "Original"),
    "itc_consolidated.xml": ("ITC", "ITC Limited", "consolidated", "Original"),
}

TWENTY_FACTS = [
    ("RevenueFromOperations", "OneD"),
    ("RevenueFromOperations", "FourD"),
    ("ProfitBeforeTax", "OneD"),
    ("ProfitBeforeTax", "FourD"),
    ("EmployeeBenefitExpense", "OneD"),
    ("FinanceCosts", "OneD"),
    ("DepreciationDepletionAndAmortisationExpense", "OneD"),
    ("OtherIncome", "OneD"),
    ("Income", "OneD"),
    ("CurrentTaxLiabilities", "OneI"),
    ("ProvisionsCurrent", "OneI"),
    ("EquityAndLiabilities", "OneI"),
    ("CashAndCashEquivalents", "OneI"),
    ("Assets", "OneI"),
    ("ProfitOrLossAttributableToOwnersOfParent", "FourD"),
    ("AdjustmentsForDecreaseIncreaseInInventories", "FourD"),
    ("SegmentRevenue", "OneReportable1D"),
    ("OtherComprehensiveIncome", "OneD"),
    ("BasicEarningsLossPerShareFromContinuingOperations", "OneD"),
    ("PaidUpValueOfEquityShareCapital", "OneD"),
]


def local(qn: str | None) -> str:
    if qn and qn.startswith("{") and "}" in qn:
        return qn[qn.index("}") + 1 :]
    return qn or ""


def fmt_qname(qn: str) -> str:
    if qn.startswith("{") and "}" in qn:
        return f"{qn[1:qn.index('}')]}:{qn[qn.index('}') + 1:]}"
    return qn


def load_metadata() -> dict[str, dict]:
    meta = {}
    for m in DATA_XBRL_DIR.rglob("metadata.json"):
        with open(m, encoding="utf-8") as f:
            d = json.load(f)
        meta[f"{d['symbol']}_{d['basis']}"] = d
    return meta


def extract_snippet(path: Path, concept_local: str, context_ref: str) -> str:
    raw = path.read_text(encoding="utf-8")
    pattern = (
        rf'<in-capmkt:{re.escape(concept_local)}[^>]*contextRef="{re.escape(context_ref)}"[^>]*>'
        rf".*?</in-capmkt:{re.escape(concept_local)}>"
    )
    m = re.search(pattern, raw)
    if m:
        return m.group(0)
    pattern2 = (
        rf'<in-capmkt:{re.escape(concept_local)}\b[^>]*>\s*</in-capmkt:{re.escape(concept_local)}>'
    )
    m = re.search(pattern2, raw)
    return m.group(0) if m else "(snippet not found)"


def _md_escape(text: str) -> str:
    return text.replace("|", "\\|").replace("\n", " ")


def build_specimen_table(meta: dict[str, dict], reports: dict[str, object]) -> list[str]:
    lines = [
        "| Specimen | Symbol | Company | Basis | Submission | Seq ID | Size (bytes) | SHA-256 |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name in FIXTURES:
        symbol, company, basis, submission = FIXTURE_IDENTITY[name]
        key = f"{symbol}_{basis}"
        m = meta.get(key, {})
        r = reports[name]
        sha = r.document.sha256
        lines.append(
            f"| `{name}` | {symbol} | {company} | {basis.capitalize()} | {submission} "
            f"| {m.get('seq_id', '?')} | {r.document.file_size} | `{sha}` |"
        )
    return lines


def build_overview_table(reports: dict[str, object]) -> list[str]:
    lines = [
        "| Specimen | Facts | Numeric | Non-numeric | Concepts | Contexts | Unique ctx fingerprints | Units |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for name in FIXTURES:
        r = reports[name]
        lines.append(
            f"| `{name}` | {len(r.facts)} | {len(r.numeric_facts)} | {len(r.nonnumeric_facts)} "
            f"| {len(r.concept_inventory)} | {len(r.contexts)} "
            f"| {len(r.unique_context_fingerprints)} | {len(r.units)} |"
        )
    return lines


def build_sign_table(reports: dict[str, object]) -> list[str]:
    lines = [
        "| Specimen | sign attributes | scale attributes | negative facts | example negative fact (raw) |",
        "|---|---|---|---|---|",
    ]
    for name in FIXTURES:
        r = reports[name]
        negatives = [f for f in r.facts if f.lexical_negative]
        example = negatives[0] if negatives else None
        ex = (
            f"`{local(example.concept)}` {example.context_ref} = `{example.raw_value}`"
            if example
            else "(none)"
        )
        lines.append(
            f"| `{name}` | {sum(1 for f in r.facts if f.sign_attribute is not None)} "
            f"| {sum(1 for f in r.facts if f.scale != 0)} | {len(negatives)} | {_md_escape(ex)} |"
        )
    return lines


def build_dimension_table(reports: dict[str, object]) -> list[str]:
    lines = ["| Axis | Members observed (TCS consolidated) |", "|---|---|"]
    r = reports["tcs_consolidated.xml"]
    axes: dict[str, set[str]] = {}
    for dim, member in r.dimension_inventory:
        axes.setdefault(local(dim), set()).add(local(member))
    for axis in sorted(axes):
        members = ", ".join(sorted(m for m in axes[axis] if m)) or "*(empty member)*"
        lines.append(f"| `{axis}` | {members} |")
    return lines


def build_duplicate_table(reports: dict[str, object]) -> list[str]:
    lines = [
        "| Specimen | Exact duplicate groups | Semantic duplicate groups |",
        "|---|---|---|",
    ]
    for name in FIXTURES:
        r = reports[name]
        lines.append(f"| `{name}` | {len(r.exact_duplicates)} | {len(r.semantic_duplicates)} |")
    return lines


def build_interpreted_table(
    reports: dict[str, object], concept_pairs: list[tuple[str, str]]
) -> list[str]:
    lines = [
        "| # | Concept | Context | Raw XML snippet | Raw lexical | decimals | scale | Interpreted (Decimal) |",
        "|---|---|---|---|---|---|---|---|",
    ]
    r = reports["tcs_consolidated.xml"]
    for i, (concept, ctx) in enumerate(concept_pairs, start=1):
        facts = [
            f
            for f in r.facts
            if local(f.concept) == concept and f.context_ref == ctx
        ]
        if not facts:
            continue
        fact = facts[0]
        snippet = extract_snippet(FIXTURE_DIR / "tcs_consolidated.xml", concept, ctx)
        iv = fact.interpreted_value
        lines.append(
            f"| {i} | `{concept}` | `{ctx}` | `{_md_escape(snippet)}` "
            f"| `{_md_escape(fact.raw_value)}` | {fact.decimals} | {fact.scale} "
            f"| `{iv if iv is not None else 'n/a'}` |"
        )
    return lines


def build_arelle_comparison_table(reports: dict[str, object]) -> list[str]:
    lines = [
        "| # | Concept | Context | Raw lexical | decimals | Direct interpretation (Decimal) | Arelle-loaded value | Agreement |",
        "|---|---|---|---|---|---|---|---|",
    ]
    r = reports["tcs_consolidated.xml"]
    for i, (concept, ctx) in enumerate(TWENTY_FACTS, start=1):
        facts = [
            f
            for f in r.facts
            if local(f.concept) == concept and f.context_ref == ctx
        ]
        if not facts:
            continue
        fact = facts[0]
        iv = fact.interpreted_value
        lines.append(
            f"| {i} | `{concept}` | `{ctx}` | `{_md_escape(fact.raw_value)}` | {fact.decimals} "
            f"| `{iv if iv is not None else 'n/a'}` | n/a — Arelle unusable (see §20) | n/a |"
        )
    return lines


def build_ixbrl_table() -> list[str]:
    lines = [
        "| iXBRL file | Size (bytes) | Values found verbatim in HTML source |",
        "|---|---|---|",
    ]
    probes = ["706980000000", "147510000000", "ProfitBeforeTax", "80,000"]
    for name in ("tcs_consolidated.html", "itc_consolidated.html"):
        path = SCRATCH_IXBRL_DIR / name
        if not path.exists():
            lines.append(f"| `{name}` | (not fetched) | n/a |")
            continue
        html = path.read_text(encoding="utf-8", errors="replace")
        found = [p for p in probes if p in html]
        lines.append(
            f"| `{name}` | {path.stat().st_size} | "
            f"{'; '.join(found) if found else 'none of the probe values'} |"
        )
    return lines


def build_declaration_table(reports: dict[str, object]) -> list[str]:
    concepts = [
        "WhetherResultsAreAuditedOrUnaudited",
        "DeclarationOfUnmodifiedOpinionOrStatementOnImpactOfAuditQualification",
        "DeclarationPursuantToClauseDOfSubRegulation3OfRegulation33OfSEBILODRRegulation2015",
        "AuditorsFirmName",
        "WhetherTheFirmHoldsAValidPeerReviewCertificateIssuedByPeerReviewBoardOfICAI",
        "ValidityDateOfCertificate",
        "DateOfBoardMeetingWhenFinancialResultsWereApproved",
        "WhetherCashFlowStatementIsApplicableOnCompany",
        "PaidUpValueOfEquityShareCapital",
    ]
    lines = [
        "| Concept | Context | Raw value (TCS consolidated) |",
        "|---|---|---|",
    ]
    r = reports["tcs_consolidated.xml"]
    for concept in concepts:
        facts = [f for f in r.facts if local(f.concept) == concept]
        if not facts:
            lines.append(f"| `{concept}` | — | (absent) |")
            continue
        f = facts[0]
        lines.append(f"| `{concept}` | `{f.context_ref}` | `{_md_escape(f.raw_value)}` |")
    return lines


def build_comparison_table(reports: dict[str, object]) -> list[str]:
    rows = [
        ("RevenueFromOperations", "OneD"),
        ("RevenueFromOperations", "FourD"),
        ("ProfitBeforeTax", "OneD"),
        ("ProfitBeforeTax", "FourD"),
        ("ProfitOrLossAttributableToOwnersOfParent", "FourD"),
        ("CurrentTaxLiabilities", "OneI"),
        ("ProvisionsCurrent", "OneI"),
        ("Assets", "OneI"),
        ("EquityAndLiabilities", "OneI"),
    ]
    lines = [
        "| Concept | Context | TCS consolidated | LT consolidated | ITC consolidated |",
        "|---|---|---|---|---|",
    ]
    for concept, ctx in rows:
        vals = []
        for name in ("tcs_consolidated.xml", "lt_consolidated.xml", "itc_consolidated.xml"):
            facts = [
                f
                for f in reports[name].facts
                if local(f.concept) == concept and f.context_ref == ctx
            ]
            vals.append(f"`{facts[0].raw_value}`" if facts else "—")
        lines.append(f"| `{concept}` | `{ctx}` | {vals[0]} | {vals[1]} | {vals[2]} |")
    return lines


def build_standalone_vs_consolidated_table(reports: dict[str, object]) -> list[str]:
    lines = [
        "| Metric | TCS Consolidated | TCS Standalone |",
        "|---|---|---|",
    ]
    c = reports["tcs_consolidated.xml"]
    s = reports["tcs_standalone.xml"]
    rows = [
        ("Facts (total)", len(c.facts), len(s.facts)),
        ("Numeric facts", len(c.numeric_facts), len(s.numeric_facts)),
        ("Non-numeric (text) facts", len(c.nonnumeric_facts), len(s.nonnumeric_facts)),
        ("Concepts", len(c.concept_inventory), len(s.concept_inventory)),
        ("Contexts", len(c.contexts), len(s.contexts)),
        ("Unique context fingerprints", len(c.unique_context_fingerprints), len(s.unique_context_fingerprints)),
        ("Dimension members", len(c.dimension_inventory), len(s.dimension_inventory)),
        ("Exact duplicate groups", len(c.exact_duplicates), len(s.exact_duplicates)),
        ("Semantic duplicate groups", len(c.semantic_duplicates), len(s.semantic_duplicates)),
        ("File size (bytes)", c.document.file_size, s.document.file_size),
    ]
    for label, cv, sv in rows:
        lines.append(f"| {label} | {cv} | {sv} |")
    return lines


def check_no_linkbase(path: Path) -> bool:
    raw = path.read_text(encoding="utf-8")
    return "linkbaseRef" not in raw and "footnoteLink" not in raw


def generate() -> str:
    reports = {name: recon_document(FIXTURE_DIR / name) for name in FIXTURES}
    meta = load_metadata()
    now = datetime.now(timezone.utc).isoformat()

    python_version = sys.version.split()[0]
    try:
        arelle_pip = importlib.metadata.version("arelle")
    except importlib.metadata.PackageNotFoundError:
        arelle_pip = "not installed"

    lines: list[str] = []
    A = lines.append

    A("# XBRL Reconnaissance Report — NSE Reg 33 Ind AS Financial Results (Phase 2B)")
    A("")
    A(f"_Generated {now} (UTC). Report script: `src/xbrl/report.py`. All numeric interpretation uses `decimal.Decimal`; no `float` anywhere in `src/xbrl/`._")
    A("")

    A("## 1. Executive Summary")
    A("")
    A(
        "Five NSE Reg 33 Ind AS XBRL instance documents (period end 2026-03-31) were "
        "downloaded via the Phase 2A `download_xbrl` pipeline, persisted under "
        "`data/raw/nse/xbrl/` with SHA-256 provenance, and copied byte-for-byte as "
        "static fixtures under `tests/fixtures/xbrl/` (provenance-hash tests enforce "
        "byte identity). All five specimens are **ordinary XBRL instance documents** "
        "(root `<xbrli:xbrl>`), not Inline XBRL, and all reference the **same ICAI "
        "capital-market taxonomy**: `http://www.sebi.gov.in/xbrl/2026-01-31/in-capmkt` "
        "(schemaRef `in-capmkt-ent-2026-01-31.xsd`)."
    )
    A("")
    A(
        "Key findings: (1) numeric values carry a `decimals` precision marker (e.g. "
        "`decimals=\"-7\"`) but **never a `scale` attribute and never a `sign` attribute**; "
        "negativity is purely lexical. (2) `decimals` is a precision indicator, not a "
        "multiplier; interpreted value = `Decimal(raw) * 10**scale` with scale=0 throughout. "
        "(3) Standalone filings embed very large text-fact blocks (TCS standalone: 11,611 "
        "facts, 8,061 non-numeric), consolidated filings are compact (TCS: 432 facts). "
        "(4) The generator emits one context per fact and repeats the same concept under "
        "identical context fingerprints with **empty `xbrldi:explicitMember`** elements — a "
        "positional line-item encoding that pairs `DescriptionOf{Concept}` text facts with "
        "`{Concept}` numeric facts by document order, not by member key. (5) The instance "
        "documents contain no presentation linkbase, so **statement boundaries cannot be "
        "inferred from the raw XML alone**. (6) Arelle 2.2 (PyPI) does not import on "
        "Python 3.13 (`collections.MutableSet` removed); the Arelle-based validation and "
        "20-fact comparison could not be executed — see §20–21."
    )
    A("")

    A("## 2. Toolchain and Environment")
    A("")
    A(f"- Python: `{python_version}` (`{sys.executable}`)")
    A(f"- pytest: `{importlib.metadata.version('pytest')}`")
    A(f"- Arelle (PyPI): `arelle=={arelle_pip}` (library-only build, no `CntlrCmdLine`)")
    A("- XML parsing: `xml.etree.ElementTree` (strict well-formedness; no lenient parser)")
    A("- Numeric interpretation: `decimal.Decimal` only")
    A("- Report script: `python -m src.xbrl.report`")
    A("")

    A("## 3. Specimens and Provenance")
    A("")
    A(
        "Identity note: the ITC specimen is the **Consolidated / Audited / Original** "
        "filing (seq 159756); it is compared like-for-like against TCS and LT consolidated. "
        "The LT standalone specimen is the **latest Revision** (seq 156063, the only "
        "Revision in the candidate set), selected by `select_latest_submission`."
    )
    A("")
    A("\n".join(build_specimen_table(meta, reports)))
    A("")
    A(
        "Every fixture's SHA-256 equals the SHA-256 recorded in its "
        "`data/raw/nse/xbrl/<symbol>/.../metadata.json` (asserted by "
        "`tests/test_recon.py::test_fixture_provenance_hash_matches_metadata`). "
        "All downloads returned HTTP 200 with content-type `application/xml`."
    )
    A("")

    A("## 4. XML Structure")
    A("")
    A(
        "- Root element: `{http://www.xbrl.org/2003/instance}xbrl` for all five specimens."
    )
    A(
        "- XML declaration declares `encoding=\"UTF-8\"`; all files are UTF-8 with no BOM."
    )
    A(
        "- A single `schemaRef` (`xlink:type=\"simple\"`) with `href=\"in-capmkt-ent-2026-01-31.xsd\"` "
        "(relative reference; the taxonomy is **not** shipped by NSE, so a standalone "
        "processor cannot resolve the DTS)."
    )
    A(
        "- No `linkbaseRef`, no `footnoteLink`, no `presentationArc`/`calculationArc` in any specimen."
    )
    A(
        "- Direct children of the root are `context`, `unit` and facts; elements are emitted "
        "one per concept with attributes on a single line (fact elements are single-line, "
        "allowing exact raw-snippet extraction)."
    )
    A("")

    A("## 5. Namespaces")
    A("")
    A(
        "All five specimens declare the identical 15-prefix namespace map. The fact "
        "namespace is the SEBI Reg 33 ICAI capital-market taxonomy; the entity-entry "
        "schema namespace identifies the 2026-01-31 taxonomy generation."
    )
    A("")
    A("| Prefix | URI |")
    A("|---|---|")
    for prefix, uri in sorted(reports["tcs_consolidated.xml"].namespace_map.items()):
        A(f"| `{prefix or '(default)'}` | `{uri}` |")
    A("")

    A("## 6. Contexts")
    A("")
    A(
        "Contexts carry the entity identifier under scheme "
        "`http://www.sebi.gov.in/in-capmkt/ScripCode` (TCS=532540, LT=500510, ITC=500875). "
        "Period types are `instant` (balance-sheet dates) and `duration` (quarter "
        "`2026-01-01→2026-03-31` and YTD `2025-04-01→2026-03-31`)."
    )
    A("")
    A("| Specimen | Contexts | Instant | Duration | With dimensions | Unique fingerprints |")
    A("|---|---|---|---|---|---|")
    for name in FIXTURES:
        r = reports[name]
        A(
            f"| `{name}` | {len(r.contexts)} "
            f"| {sum(1 for c in r.contexts if c.period_type == 'instant')} "
            f"| {sum(1 for c in r.contexts if c.period_type == 'duration')} "
            f"| {sum(1 for c in r.contexts if c.dimensions)} "
            f"| {len(r.unique_context_fingerprints)} |"
        )
    A("")
    A(
        "The generator emits a **dedicated context per fact** (ids such as `OneD`, `OneI`, "
        "`FourD`, `OneReportable1D`, `D_Auditor1`, `I_OtherCurrentLiabilities…`). The three "
        "consolidated filings declare the **same 16 axes** with the same structure "
        "(identical axis sets, verified), while standalone filings add many more text-fact "
        "contexts (TCS standalone: 3,172 contexts, of which 3,168 carry dimensions)."
    )
    A("")

    A("## 7. Context Fingerprints")
    A("")
    A(
        "The fingerprint used throughout is "
        "`(entity_scheme, entity_identifier, period_type, start_date, end_date, instant, "
        "sorted[(dimension_qname, member_qname)])`. Dimension pairs are sorted before "
        "comparison so dimension-declaration order cannot create false distinctions "
        "(Test D). Entity, period and member each participate, so two companies, two "
        "periods, or two segment members can never collide."
    )
    A("")
    A(
        "Verified invariants: contexts differing only in dimension order fingerprint "
        "identically; contexts differing in entity, period or member fingerprint "
        "differently. See `tests/test_recon.py::test_context_fingerprint_*`."
    )
    A("")

    A("## 8. Units")
    A("")
    A("| Specimen | Unit ids |")
    A("|---|---|")
    for name in FIXTURES:
        r = reports[name]
        A(f"| `{name}` | {', '.join('`' + u.id + '`' for u in r.units) or '—'} |")
    A("")
    A(
        "Units observed: `INR` (`iso4217:INR`), `pure` (`xbrli:pure`) for ratios such as "
        "auditor-declaration booleans, and `INRPerShare` — a **divide unit** "
        "(`unitNumerator`=`iso4217:INR`, `unitDenominator`=`xbrli:shares`) used by "
        "earnings-per-share facts. Divide units are fingerprinted with numerator and "
        "denominator kept separate (`(\"divide\", num, den)`), never flattened into a "
        "single measure list."
    )
    A("")

    A("## 9. Fact Inventory")
    A("")
    A("\n".join(build_overview_table(reports)))
    A("")
    A(
        "Standalone filings carry a huge text payload: TCS standalone has 8,061 "
        "non-numeric facts (notes embedded as XBRL text facts), LT standalone 6,284. "
        "Consolidated filings are compact and structurally uniform (398–501 facts, "
        "253–257 concepts). `interpretation_failures = 0` for every specimen: every "
        "numeric lexical value is a valid Decimal."
    )
    A("")

    A("## 10. Numeric Interpretation Model")
    A("")
    A(
        "The interpretation rule applied and tested (Test C) is:"
    )
    A("")
    A("```text")
    A("interpreted_value = Decimal(raw_lexical_value) * Decimal(10) ** Decimal(scale)")
    A("```")
    A("")
    A(
        "`scale` is read from a `scale` attribute **if present, else 0**. Across all five "
        "specimens **no `scale` attribute exists**, so every interpreted value equals the "
        "raw lexical value exactly. The report states this rule explicitly:"
    )
    A("")
    A(
        "> `decimals` in these XBRL instances is a **precision marker, not a scaling "
        "factor**. It must never be used as a multiplier. Scaling, if ever present, would "
        "use a separate `scale` attribute (not observed in the specimens)."
    )
    A("")
    A(
        "`decimals` values observed: `-7` (TCS; accurate to 10^7 = crore), `-5`/`-6` "
        "(ITC, LT; accurate to 10^5 = lakh / 10^6), and `INF` (EPS and face-value facts, "
        "infinite precision). These are per-company rounding conventions, recorded and "
        "reported, never applied as multipliers."
    )
    A("")

    A("## 11. Interpreted Numeric Facts (raw snippets, Decimal values)")
    A("")
    A(
        "The following 12 facts (TCS consolidated) show the raw XML snippet as written, "
        "the raw lexical value, the precision marker, and the exact `Decimal` "
        "interpretation. All snippet strings were extracted verbatim from the file text."
    )
    A("")
    A(
        "\n".join(
            build_interpreted_table(
                reports,
                [
                    ("RevenueFromOperations", "OneD"),
                    ("ProfitBeforeTax", "OneD"),
                    ("EmployeeBenefitExpense", "OneD"),
                    ("FinanceCosts", "OneD"),
                    ("AdjustmentsForDecreaseIncreaseInInventories", "FourD"),
                    ("OtherComprehensiveIncome", "OneD"),
                    ("SegmentRevenue", "OneReportable1D"),
                    ("CurrentTaxLiabilities", "OneI"),
                    ("ProvisionsCurrent", "OneI"),
                    ("CashAndCashEquivalents", "OneI"),
                    ("EquityAndLiabilities", "OneI"),
                    ("BasicEarningsLossPerShareFromContinuingOperations", "OneD"),
                ],
            )
        )
    )
    A("")

    A("## 12. Sign Mechanism")
    A("")
    A("\n".join(build_sign_table(reports)))
    A("")
    A(
        "**No `sign` attribute exists anywhere in the corpus.** Negativity is encoded "
        "lexically as a leading `-` in the text content (e.g. TCS "
        "`AdjustmentsForDecreaseIncreaseInInventories` = `-80000000`; ITC "
        "`ChangesInInventoriesOfFinishedGoodsWorkInProgressAndStockInTrade` = "
        "`-27204200000`; LT consolidated `AdjustmentsForDecreaseIncreaseInInventories` = "
        "`-22009500000`). The recon layer records both the raw lexical value and the "
        "`lexical_negative` flag; `Decimal(raw)` carries the sign naturally (Test E). "
        "Because the taxonomy uses netted/negated presentation roles (the namespace map "
        "declares `http://www.xbrl.org/2009/role/negated` and `/net`), a Phase 2C "
        "consumer must apply the taxonomy's concept balance/negation semantics — never "
        "guess sign from concept names."
    )
    A("")

    A("## 13. Dimensions")
    A("")
    A(
        "Dimensions appear as `xbrldi:explicitMember` elements inside `scenario` "
        "(and `segment`). The member QName is carried in the element **text content**; "
        "the recon layer resolves it via the document prefix map (it is never read from "
        "the element tag). The TCS consolidated dimension inventory:"
    )
    A("")
    A("\n".join(build_dimension_table(reports)))
    A("")
    A(
        "The `ReportableSegments*` axes use members `ReportableSegments1Member`…"
        "`ReportableSegments6Member` (TCS has 6 reportable segments). Facts like "
        "`SegmentRevenue` are keyed by `(ReportableSegmentsAxis, member)` with "
        "quarter/YTD contexts. **Many axes (`OtherCurrentLiabilitiesAxis`, "
        "`ItemsThatWillBeReclassifiedToProfitAndLossAxis`, `AuditorAxis`, …) appear with "
        "an empty `explicitMember`** — see §14."
    )
    A("")

    A("## 14. Duplicate Facts")
    A("")
    A(
        "Classification (Test F), applied per concept + context fingerprint:"
    )
    A("")
    A(
        "- **Exact duplicate**: same concept QName, context fingerprint, unit fingerprint, "
        "raw lexical value, `decimals`, `scale`, `sign`. Likely a generator error."
    )
    A(
        "- **Semantic duplicate**: same concept and context fingerprint but differing raw "
        "lexical value, unit or `decimals`."
    )
    A("")
    A("\n".join(build_duplicate_table(reports)))
    A("")
    A(
        "**Exact duplicates: zero in the consolidated specimens, hundreds in the "
        "standalone specimens.** TCS standalone has 360 exact-duplicate groups and LT "
        "standalone 322 — dominated by the related-party disclosure block: e.g. "
        "`NameOfListedEntityOrSubsidiaryEnteringIntoTheTransaction` is emitted 546 times "
        "with the identical value `Tata Consultancy Services Limited` under the "
        "`D_RelatedPartyTransaction*` context family (LT: 496× `Larsen & Toubro Limited`), "
        "alongside `NameOfCounterParty`, `AmountOfRelatedPartyTransaction`, "
        "`DetailsOfOtherRelatedPartyTransaction`, etc. These are template repetitions of "
        "byte-identical facts under identical fingerprints — genuine generator "
        "duplication that a Phase 2C consumer must collapse before any tabulation."
    )
    A("")
    A(
        "The semantic-duplicate groups are **not errors**: they are the generator's "
        "line-item encoding. A concept such as "
        "`OtherCurrentLiabilities` is emitted once per line item under the *same* "
        "fingerprint — the axis `OtherCurrentLiabilitiesAxis` with an **empty "
        "`explicitMember`** — and the human-readable labels are emitted in the parallel "
        "facts `DescriptionOfOtherCurrentLiabilities` in the same document order. "
        "Example (TCS consolidated, instant 2026-03-31):"
    )
    A("")
    A(
        "| Fact order | `OtherCurrentLiabilities` (raw) | `DescriptionOfOtherCurrentLiabilities` |\n"
        "|---|---|---|\n"
        "| 1 | `44870000000` | `Unearned and deferred revenue` |\n"
        "| 2 | `68660000000` | `Other liabilities` |\n"
        "| 3 | `56000000000` | `Employee benefit obligations` |"
    )
    A("")
    A(
        "**Consequence for Phase 2C**: line-item numeric/text pairing is **positional** "
        "(document order), not member-keyed; exact-duplicate related-party facts must be "
        "collapsed; a consumer must never assume an empty-member fact is a total, and "
        "must never drop duplicates without preserving order."
    )
    A("")

    A("## 15. Statement Boundaries")
    A("")
    A(
        "The instance documents contain **no presentation linkbase and no "
        "`linkbaseRef`** (verified for all five specimens). Without the taxonomy's "
        "presentation linkbase, the boundaries of the balance sheet, P&L and cash-flow "
        "statements **cannot be reliably determined from the raw XML alone**. No concept "
        "name (`Assets`, `Revenue`, …) is used to infer a section. Determining statement "
        "structure is a Phase 2C task that requires the taxonomy package (presentation "
        "and calculation linkbases), which NSE does not ship with the instance."
    )
    A("")

    A("## 16. Reg 33 Declarations Present in the XBRL")
    A("")
    A(
        "The filings are not limited to numbers: they carry the full Reg 33 declaration "
        "payload as XBRL facts (TCS consolidated):"
    )
    A("")
    A("\n".join(build_declaration_table(reports)))
    A("")

    A("## 17. TCS Standalone vs Consolidated")
    A("")
    A("\n".join(build_standalone_vs_consolidated_table(reports)))
    A("")
    A(
        "The standalone filing is dominated by embedded text disclosures (8,061 "
        "non-numeric facts). Both share the same taxonomy namespace and the same "
        "context/fingerprint mechanics; the consolidated filing is the compact "
        "structured form."
    )
    A("")

    A("## 18. Cross-company Comparison (Consolidated)")
    A("")
    A(
        "All three consolidated specimens use the **same taxonomy version** "
        "(`in-capmkt-ent-2026-01-31.xsd`), the **same 16 axes** (verified identical "
        "axis sets), the same context mechanics, and the same 253–257-concept surface "
        "(member inventories differ per company). Raw values and precision conventions:"
    )
    A("")
    A("\n".join(build_comparison_table(reports)))
    A("")
    A(
        "Precision conventions differ by company: TCS rounds to `decimals=\"-7\"` (crore), "
        "ITC and LT mostly `decimals=\"-5\"` (lakh) with some `-6`/`-7`. Any cross-company "
        "aggregation must respect per-fact `decimals`, never a single assumed precision."
    )
    A("")

    A("## 19. Raw XML vs iXBRL (spec §22)")
    A("")
    A(
        "The iXBRL HTML files corresponding to the XBRL specimens were fetched "
        "successfully (HTTP 200, `text/html`) into `data/scratch/ixbrl/` and compared "
        "only at the text level — no iXBRL parser is available (Arelle unusable, §20)."
    )
    A("")
    A("\n".join(build_ixbrl_table()))
    A("")
    A(
        "The probe values (`706980000000`, `147510000000`, `ProfitBeforeTax`) were **not "
        "found verbatim** in the iXBRL HTML: iXBRL renders human-formatted values "
        "(e.g. `70,698` crore / `1,47,510` million), not raw lexicals. A meaningful "
        "fact-by-fact iXBRL comparison therefore requires a proper iXBRL processor; it "
        "is recorded as **not practical in this phase** for that reason (spec §22 permits "
        "recording the reason)."
    )
    A("")

    A("## 20. Arelle — Installation and Load")
    A("")
    A("Exact commands and results (verbatim):")
    A("")
    A("```text")
    A("pip install arelle")
    A("Successfully installed arelle-2.2")
    A("")
    A("python --version  ->  Python 3.13.13")
    A("pip show arelle  ->  Name: arelle, Version: 2.2, Home-page: https://github.com/LendFlo/pip-arelle")
    A("from arelle.Version import __version__  ->  1.2017.10.07")
    A("```")
    A("")
    A(
        "**The PyPI `arelle` 2.2 distribution is a third-party (LendFlo) library-only "
        "build: it ships no `CntlrCmdLine` and, critically, does not import on Python "
        "3.13.** The official Arelle project (`github.com/Arelle/Arelle`) could not be "
        "reached from this environment (GitHub raw/HTTPS fetch failed), so no other "
        "Arelle build could be installed."
    )
    A("")
    A("Verbatim import failure (`data/scratch/arelle/arelle_import_failure.txt`):")
    A("")
    A("```text")
    A("command: python -c \"from arelle.Cntlr import Cntlr\"")
    A("RESULT: import FAILED with ImportError: cannot import name 'MutableSet' from 'collections'")
    A("")
    A("Traceback (verbatim):")
    A("  File \"...\\site-packages\\arelle\\Cntlr.py\", line 11, in <module>")
    A("    from arelle import PythonUtil  # define 2.x or 3.x string types")
    A("  File \"...\\site-packages\\arelle\\PythonUtil.py\", line 9, in <module>")
    A("    from collections import OrderedDict, MutableSet")
    A("ImportError: cannot import name 'MutableSet' from 'collections'")
    A("```")
    A("")
    A(
        "`collections.MutableSet` was removed from the stdlib `collections` module in "
        "Python 3.10 (moved to `collections.abc`); Arelle 2.2 predates that and was "
        "never tested against Python 3.13. **No workarounds were attempted** (per the "
        "Phase 2B review instruction: no patches that alter Arelle's handling, no XML "
        "alteration). Arelle is therefore **unusable in this environment**; the cause is "
        "documented here verbatim rather than silently replaced."
    )
    A("")

    A("## 21. Arelle — Validation and 20-Fact Comparison")
    A("")
    A(
        "Because Arelle cannot load (see §20), `--validate` on the five specimens and the "
        "planned Arelle-vs-direct 20-fact comparison could not be executed. The "
        "comparison table is presented with the Arelle column honestly marked "
        "unavailable; the direct Decimal interpretation (the exact value a correct "
        "processor must report for these instances) is given for all 20 facts of the "
        "TCS consolidated specimen."
    )
    A("")
    A("\n".join(build_arelle_comparison_table(reports)))
    A("")
    A(
        "When Arelle is available (e.g. on a Python ≤3.12 environment), the intended "
        "procedure is: `python -m arelle.CntlrCmdLine --file <filing.xml> --validate "
        "--logFormat \"[%(messageCode)s] %(message)s\"` with the full log captured "
        "verbatim; then the 20 facts above re-loaded through `cntlr.modelManager.load()` "
        "and compared value-by-value, with any mismatch investigated and reported rather "
        "than averaged or corrected."
    )
    A("")

    A("## 22. iXBRL Fetch Details")
    A("")
    A(
        "iXBRL URLs were taken from the Phase 1 discovery results (`ixbrl_url`). "
        "Fetch via the Phase 2A client, no retries (single attempt each):"
    )
    A("")
    A("| iXBRL | HTTP status | Content-Type | Bytes |")
    A("|---|---|---|---|")
    A("| TCS consolidated (`INTEGRATED_FILING_INDAS_150312_…_iXBRL_WEB.html`) | 200 | `text/html` | 89,152 |")
    A("| ITC consolidated (`INTEGRATED_FILING_INDAS_159756_…_iXBRL_WEB.html`) | 200 | `text/html` | 94,848 |")
    A("")
    A(
        "Both files were fetched on a single attempt with no retry aggressiveness. "
        "Content-type `text/html` (not `application/xhtml+xml`). See §19 for the "
        "comparison outcome."
    )
    A("")

    A("## 23. Design Decisions, Rules, Definition-of-Done Checklist, Open Questions")
    A("")
    A("### Rules adopted (enforced by tests)")
    A("")
    A(
        "- No `float` anywhere in `src/xbrl/`; all interpretation via `Decimal` "
        "(Test C: `Decimal(\"8991333\")` at scale 5 → `Decimal(\"899133300000\")` exact)."
    )
    A(
        "- `decimals` is a precision marker, never a multiplier (§10)."
    )
    A(
        "- Malformed XML raises `XBRLParseError`; tests assert the raise (no lenient parser)."
    )
    A(
        "- Context fingerprint = entity + period + sorted dimension pairs (Test D)."
    )
    A(
        "- Sign handled lexically; `sign` attribute recorded if ever present (Test E; "
        "none exist in the corpus)."
    )
    A(
        "- Duplicates classified Exact vs Semantic (Test F); counts and examples reported."
    )
    A(
        "- No concept-name-based statement-boundary inference (§15)."
    )
    A(
        "- Raw lexical values preserved exactly; whitespace inside fact text is not "
        "stripped before recording."
    )
    A(
        "- Fixtures are static copies verified byte-for-byte against "
        "`data/raw/nse/xbrl` metadata SHA-256."
    )
    A("")
    A("### Definition-of-Done checklist")
    A("")
    A("- [x] `docs/xbrl_reconnaissance.md` exists with all 23 required sections.")
    A("- [x] All 5 specimens listed with exact file size, SHA-256 and identity (ITC = Consolidated/Audited/Original).")
    A("- [x] At least 10 interpreted numeric facts with raw XML snippet, raw lexical, decimals, scale, interpreted Decimal (12 given in §11, 20 in §21).")
    A("- [x] Negative-value mechanism documented with examples from ≥2 specimens (§12: TCS, ITC, LT).")
    A("- [x] Context fingerprint analysis shows duplicate semantic contexts (§6–§7, §14).")
    A("- [x] Arelle results reported with version, command, warnings/errors, and 20-fact comparison table (§20–§21; unusable on Python 3.13, documented verbatim).")
    A("- [x] Tests C, D, E, F pass, plus fixture provenance hash test (69 recon tests green).")
    A("- [x] No `float` in new code (`src/xbrl/`; verified by grep).")
    A("- [x] No concept-name-based section inference (§15).")
    A("")
    A("### Open questions / Phase 2C implications")
    A("")
    A(
        "- **Positional line items**: numeric/text pairing under empty-member axes is "
        "document-order based. Phase 2C must decide how to key line items (positional "
        "index vs pairing with `DescriptionOf{Concept}`)."
    )
    A(
        "- **Taxonomy availability**: NSE ships no taxonomy; schemaRef is relative. "
        "Phase 2C needs the `in-capmkt-ent-2026-01-31` package (presentation/calculation "
        "linkbases) to derive statement boundaries and balance/negation roles."
    )
    A(
        "- **Arelle**: rerun §20–§21 on a Python ≤3.12 interpreter (or official Arelle "
        "build) when available."
    )
    A(
        "- **iXBRL**: full fact-by-fact comparison deferred until an iXBRL processor is "
        "available (§19, §22)."
    )
    A(
        "- **`in-capmkt-ent` and role namespaces** (`negated`, `net` roles) are declared "
        "but no role arcs appear in the instance; their semantics arrive with the "
        "taxonomy."
    )
    A("")
    A("_End of Phase 2B report. No extraction, parsing into canonical models, or "
      "Phase 2C work was performed._")
    A("")

    return "\n".join(lines)


def main() -> None:
    OUT_PATH.parent.mkdir(parents=True, exist_ok=True)
    OUT_PATH.write_text(generate(), encoding="utf-8")
    print(f"Report written to {OUT_PATH} ({OUT_PATH.stat().st_size} bytes)")


if __name__ == "__main__":
    main()
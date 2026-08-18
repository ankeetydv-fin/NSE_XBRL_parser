"""Shared pytest fixtures (test-performance optimization).

Session-scoped snapshot fixtures build each real filing snapshot exactly
once per session, mirroring the construction logic previously duplicated
in the per-module test helpers (the suite used to issue ~70
``build_year_snapshot`` calls; now ~6).

- ``<company>_snapshot_<year>``: one year's snapshot (TCS/LT/ITC,
  consolidated, audited, FY2025/FY2026), built from the project ``data``
  directory with ``verify_urls=False`` (same inputs the per-module helpers
  used).  A year with no discoverable filing yields the synthetic
  UNAVAILABLE snapshot exactly like the old helpers / examples script.
- ``<company>_snapshots``: ``(FY2025, FY2026)`` tuple.
- ``<company>_<stmt>_panel``: module-scoped flat statement panel assembled
  from the session snapshots and the committed docs profile
  (``docs/<company>_consolidated_<stmt>_profile.json``).
- ``tcs_cf_panel_merged``: TCS Cash Flow panel assembled from the merged
  base+override profile (the docs CF file is a deliberate customization;
  see tests/test_presentation_profile_refactor.py REF-01).
- ``tcs_build_cache``: installs a cached TCS snapshot builder into
  ``src.xbrl.historical`` / ``src.xbrl.package_panels`` so that
  ``LocalStore.store_all_tcs_panels`` and ``generate_tcs_workbook`` reuse
  the session snapshots instead of rebuilding them (used by
  test_local_store.py and test_package_panels.py).

Immutability: all fixtures yield immutable-by-convention objects.  Tests
that need a modified snapshot or panel (e.g. mocking presentation links)
must build their own copy via ``dataclasses.replace``; the shared objects
are never mutated in place.
"""

import functools
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "src"))

# =============================================================================
# Offline network guard
#
# The unit suite must run with ZERO live HTTP calls.  A session-scoped
# autouse fixture blocks every network entry point (``requests`` sessions,
# ``urllib`` and raw ``http.client`` connects) and raises immediately if a
# non-integration test tries to hit the network.  The blocker subclasses
# ``BaseException`` (not ``Exception``) so that broad ``except Exception``
# handlers in production code (e.g. ``NSEClient._seed_session``) cannot
# swallow the failure and silently degrade the test.
#
# Tests marked ``integration`` set ``_NETWORK_ALLOWED = True`` for their
# duration and may use live NSE as before.
# =============================================================================

import http.client
import requests
import urllib.request

_NETWORK_ALLOWED = False
_NETWORK_OWNER = "<session>"


class _OfflineNetworkError(BaseException):  # noqa: N818 - intentionally uncatchable by `except Exception`
    """Raised when a non-integration test attempts a live HTTP call."""


def _block_network_factory(original):
    """Build a per-target wrapper: raise when blocked, delegate when allowed."""

    def _wrapped(*args, **kwargs):
        if not _NETWORK_ALLOWED:
            raise _OfflineNetworkError(
                "Live network call attempted during a non-integration test "
                f"({_NETWORK_OWNER}). The offline suite must make zero HTTP "
                "calls: use cached fixtures (conftest offline client) or mark "
                "the test as 'integration'."
            )
        return original(*args, **kwargs)

    return _wrapped


@pytest.fixture(scope="session", autouse=True)
def _offline_guard_session():
    """Install the network blocker for the whole session."""
    global _NETWORK_ALLOWED
    targets = [
        (requests.sessions.Session, "request"),
        (urllib.request, "urlopen"),
        (http.client.HTTPConnection, "connect"),
    ]
    originals = {
        (mod, name): getattr(mod, name) for mod, name in targets if hasattr(mod, name)
    }
    for mod, name in targets:
        if hasattr(mod, name):
            setattr(mod, name, _block_network_factory(originals[(mod, name)]))
    _NETWORK_ALLOWED = False
    try:
        yield
    finally:
        for (mod, name), original in originals.items():
            setattr(mod, name, original)


@pytest.fixture(autouse=True)
def _offline_guard_per_test(request):
    """Only integration-marked tests may touch the network."""
    global _NETWORK_ALLOWED, _NETWORK_OWNER
    _NETWORK_OWNER = request.node.nodeid
    _NETWORK_ALLOWED = "integration" in request.keywords
    yield
    _NETWORK_OWNER = "<session>"
    _NETWORK_ALLOWED = False


# =============================================================================
# Offline NSE client (serves discovery/download/iXBRL from data/raw/nse cache)
# =============================================================================

class _OfflineCachedResponse:
    """Minimal ``requests.Response``-like object backed by local cache bytes."""

    def __init__(self, content: bytes, url: str = "", status_code: int = 200):
        self.content = content
        self.url = url
        self.status_code = status_code
        self.headers = {"Content-Type": "application/xml"}

    def iter_content(self, chunk_size: int = 64 * 1024):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i : i + chunk_size]

    def close(self):
        pass


class _OfflineNSEClient:
    """Offline stand-in for ``nse.client.NSEClient`` backed by ``data/raw/nse``.

    - ``fetch_all`` replays the cached NSE API JSON pages
      (``data/raw/nse/<SYM>/<period_end>/*.json``) recorded by earlier live
      runs, so ``find_filing`` selects the exact same filing offline.
    - ``download_file`` serves the cached ``filing.xml`` whose
      ``metadata.json`` ``source_url`` matches the requested URL, so
      ``download_xbrl`` reproduces the original byte-for-byte download.
    - ``cached_ixbrl`` resolves an iXBRL URL to the cached ``ixbrl.html``
      via the record's ``seq_Id`` (metadata.json records ``seq_id``).
    """

    def __init__(self, raw_root: Path):
        self.raw_root = Path(raw_root)
        self._xbrl_by_url: dict[str, Path] = {}
        self._ixbrl_by_url: dict[str, Path] = {}
        self._seq_to_dir: dict[str, Path] = {}
        self._index_cache()

    def _index_cache(self) -> None:
        xbrl_root = self.raw_root / "xbrl"
        if not xbrl_root.exists():
            return
        for meta_path in xbrl_root.rglob("metadata.json"):
            try:
                with open(meta_path, encoding="utf-8") as f:
                    meta = json.load(f)
            except (OSError, json.JSONDecodeError):
                continue
            source_url = meta.get("source_url")
            if source_url:
                self._xbrl_by_url[source_url] = meta_path.parent / "filing.xml"
            seq_id = meta.get("seq_id")
            if seq_id:
                self._seq_to_dir[str(seq_id)] = meta_path.parent

    def _seed_session(self) -> None:
        """No-op: the offline client never touches the network."""

    def fetch_all(self, symbol, period_end, issuer=None) -> tuple[list[dict], str]:
        records: list[dict] = []
        seen: set[str] = set()
        page_dir = self.raw_root / symbol.upper() / period_end.isoformat()
        if page_dir.exists():
            for page_path in sorted(page_dir.glob("*.json")):
                try:
                    with open(page_path, encoding="utf-8") as f:
                        data = json.load(f)
                except (OSError, json.JSONDecodeError):
                    continue
                for rec in data.get("data", []):
                    key = rec.get("seq_Id") or json.dumps(rec, sort_keys=True)
                    if key in seen:
                        continue
                    seen.add(key)
                    records.append(rec)
        self._index_records(records)
        return records, "offline://cached-nse-api"

    def _index_records(self, records: list[dict]) -> None:
        for rec in records:
            seq_id = rec.get("seq_Id")
            if not seq_id:
                continue
            cached_dir = self._seq_to_dir.get(str(seq_id))
            if cached_dir is None:
                continue
            xbrl_url = rec.get("xbrl")
            if xbrl_url:
                self._xbrl_by_url[xbrl_url] = cached_dir / "filing.xml"
            ixbrl_url = rec.get("ixbrl")
            ixbrl_file = cached_dir / "ixbrl.html"
            if ixbrl_url and ixbrl_url != "-" and ixbrl_file.exists():
                self._ixbrl_by_url[ixbrl_url] = ixbrl_file

    def head_probe(self, url, timeout=10) -> int:
        return 200

    def download_file(self, url, timeout=60) -> _OfflineCachedResponse:
        file_path = self._xbrl_by_url.get(url)
        if file_path is None or not file_path.exists():
            raise _OfflineNetworkError(
                f"Offline cache miss for XBRL URL {url!r} "
                "(no cached filing.xml under data/raw/nse/xbrl)"
            )
        return _OfflineCachedResponse(file_path.read_bytes(), url=url)

    def cached_ixbrl(self, url: str) -> Path:
        file_path = self._ixbrl_by_url.get(url)
        if file_path is None or not file_path.exists():
            raise _OfflineNetworkError(
                f"Offline cache miss for iXBRL URL {url!r} "
                "(no cached ixbrl.html under data/raw/nse/xbrl)"
            )
        return file_path


def _offline_download_ixbrl(
    client: _OfflineNSEClient,
    url: str,
    target_path: "str | Path",
    timeout: int = 60,
    user_agent: str = "NSE-XBRL-Parser/1.0 (iXBRL downloader)",
) -> Path:
    """Copy the cached iXBRL HTML instead of downloading it from NSE."""
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(client.cached_ixbrl(url).read_bytes())
    return target.resolve()

from src.xbrl.historical import (  # noqa: E402
    HistoricalFilingSnapshot,
    build_year_snapshot,
    fy_period_end,
)
from src.xbrl.presentation_profile import (  # noqa: E402
    load_company_profile,
    load_profile,
)
from src.xbrl.statement_assembly import (  # noqa: E402
    StatementPanel,
    assemble_statement_panel,
)

DATA_DIR = ROOT / "data"
FINANCIAL_YEARS = (2025, 2026)

STATEMENT_NAMES = {
    "pl": "Profit_and_Loss",
    "bs": "Balance_Sheet",
    "cf": "Cash_Flow_Statement",
}
PERIOD_FILTERS = {
    "pl": "full_financial_year",
    "bs": "fy_end_instant",
    "cf": None,
}


@functools.lru_cache(maxsize=None)
def _build_snapshot(
    symbol: str, financial_year: int
) -> tuple[HistoricalFilingSnapshot, tuple[str, ...]]:
    """Build one year's snapshot once per session, mirroring the old helpers.

    Discovery, XBRL download and iXBRL download are all served from the
    local ``data/raw/nse`` cache via :class:`_OfflineNSEClient`; no live
    HTTP is ever issued.
    """
    import src.xbrl.historical as historical_mod

    offline = _OfflineNSEClient(DATA_DIR / "raw" / "nse")
    original_download_ixbrl = historical_mod.download_ixbrl
    historical_mod.download_ixbrl = lambda url, target_path, timeout=60, user_agent="NSE-XBRL-Parser/1.0 (iXBRL downloader)": _offline_download_ixbrl(
        offline, url, target_path, timeout, user_agent
    )
    try:
        snapshot, warnings = build_year_snapshot(
            symbol, "consolidated", "audited", financial_year,
            data_dir=str(DATA_DIR), verify_urls=False, client=offline,
        )
    finally:
        historical_mod.download_ixbrl = original_download_ixbrl
    if snapshot is None:
        snapshot = HistoricalFilingSnapshot(
            financial_year=financial_year,
            period_end=fy_period_end(financial_year),
            filing_id=None,
            symbol=symbol,
            company_name=symbol,
            basis="consolidated",
            audit_status="audited",
            submission_type=None,
            xbrl_url=None,
            xbrl_sha256=None,
            evidence=(),
            presentation=None,
            presentation_links=(),
            status="UNAVAILABLE",
            warnings=tuple(warnings) or (f"FY{financial_year}: No filing located",),
        )
    return snapshot, tuple(warnings)


def _assemble_docs_panel(
    symbol: str, stmt: str, snapshots: tuple[HistoricalFilingSnapshot, ...]
) -> StatementPanel:
    """Assemble a flat statement panel from the committed docs profile."""
    profile = load_profile(
        ROOT / "docs" / f"{symbol.lower()}_consolidated_{stmt}_profile.json"
    )
    return assemble_statement_panel(
        list(snapshots),
        profile=profile,
        period_class_filter=PERIOD_FILTERS[stmt],
    )


# =============================================================================
# Session-scoped snapshots (built once per test session)
# =============================================================================

@pytest.fixture(scope="session")
def tcs_snapshot_2025():
    snapshot, _ = _build_snapshot("TCS", 2025)
    assert snapshot is not None
    return snapshot


@pytest.fixture(scope="session")
def tcs_snapshot_2026():
    snapshot, _ = _build_snapshot("TCS", 2026)
    assert snapshot is not None
    return snapshot


@pytest.fixture(scope="session")
def tcs_snapshots(tcs_snapshot_2025, tcs_snapshot_2026):
    return (tcs_snapshot_2025, tcs_snapshot_2026)


@pytest.fixture(scope="session")
def lt_snapshot_2025():
    return _build_snapshot("LT", 2025)[0]


@pytest.fixture(scope="session")
def lt_snapshot_2026():
    return _build_snapshot("LT", 2026)[0]


@pytest.fixture(scope="session")
def lt_snapshots(lt_snapshot_2025, lt_snapshot_2026):
    return (lt_snapshot_2025, lt_snapshot_2026)


@pytest.fixture(scope="session")
def itc_snapshot_2025():
    return _build_snapshot("ITC", 2025)[0]


@pytest.fixture(scope="session")
def itc_snapshot_2026():
    return _build_snapshot("ITC", 2026)[0]


@pytest.fixture(scope="session")
def itc_snapshots(itc_snapshot_2025, itc_snapshot_2026):
    return (itc_snapshot_2025, itc_snapshot_2026)


# =============================================================================
# Module-scoped flat panels (assembled once per module)
# =============================================================================

@pytest.fixture(scope="module")
def tcs_pl_panel(tcs_snapshots):
    return _assemble_docs_panel("TCS", "pl", tcs_snapshots)


@pytest.fixture(scope="module")
def tcs_bs_panel(tcs_snapshots):
    return _assemble_docs_panel("TCS", "bs", tcs_snapshots)


@pytest.fixture(scope="module")
def tcs_cf_panel(tcs_snapshots):
    return _assemble_docs_panel("TCS", "cf", tcs_snapshots)


@pytest.fixture(scope="module")
def tcs_cf_panel_merged(tcs_snapshots):
    """TCS Cash Flow from the merged base+override profile (refactor tests)."""
    profile = load_company_profile("TCS", "Cash_Flow_Statement")
    return assemble_statement_panel(
        list(tcs_snapshots), profile=profile, period_class_filter=None
    )


@pytest.fixture(scope="module")
def lt_pl_panel(lt_snapshots):
    return _assemble_docs_panel("LT", "pl", lt_snapshots)


@pytest.fixture(scope="module")
def lt_bs_panel(lt_snapshots):
    return _assemble_docs_panel("LT", "bs", lt_snapshots)


@pytest.fixture(scope="module")
def lt_cf_panel(lt_snapshots):
    return _assemble_docs_panel("LT", "cf", lt_snapshots)


@pytest.fixture(scope="module")
def itc_pl_panel(itc_snapshots):
    return _assemble_docs_panel("ITC", "pl", itc_snapshots)


@pytest.fixture(scope="module")
def itc_bs_panel(itc_snapshots):
    return _assemble_docs_panel("ITC", "bs", itc_snapshots)


@pytest.fixture(scope="module")
def itc_cf_panel(itc_snapshots):
    return _assemble_docs_panel("ITC", "cf", itc_snapshots)


# =============================================================================
# Cached builder for src functions that build their own TCS snapshots
# =============================================================================

@pytest.fixture(scope="module")
def tcs_build_cache(tcs_snapshot_2025, tcs_snapshot_2026):
    """Make store_all_tcs_panels / generate_tcs_workbook reuse session snapshots."""
    import src.xbrl.historical as historical_mod
    from src.xbrl import package_panels as package_mod

    warnings_2025 = _build_snapshot("TCS", 2025)[1]
    warnings_2026 = _build_snapshot("TCS", 2026)[1]

    def _cached(symbol, basis, audit_status, financial_year,
                data_dir="data", verify_urls=False, client=None):
        assert symbol.upper() == "TCS", f"cached builder only supports TCS, got {symbol}"
        if financial_year == 2025:
            return tcs_snapshot_2025, list(warnings_2025)
        if financial_year == 2026:
            return tcs_snapshot_2026, list(warnings_2026)
        raise AssertionError(
            f"cached builder only supports FY2025/FY2026, got {financial_year}"
        )

    originals = {}
    for mod in (historical_mod, package_mod):
        if getattr(mod, "build_year_snapshot", None) is not _cached:
            originals[mod] = mod.build_year_snapshot  # type: ignore[attr-defined]
            mod.build_year_snapshot = _cached  # type: ignore[attr-defined]
    try:
        yield
    finally:
        for mod, original in originals.items():
            mod.build_year_snapshot = original  # type: ignore[attr-defined]


# =============================================================================
# Offline snapshot building for tests that call build_year_snapshot directly
# =============================================================================

@pytest.fixture(scope="session")
def offline_nse_client() -> _OfflineNSEClient:
    """Offline NSE client backed by the local ``data/raw/nse`` cache."""
    return _OfflineNSEClient(DATA_DIR / "raw" / "nse")


@pytest.fixture
def offline_snapshot_builder(offline_nse_client):
    """``build_year_snapshot`` bound to the offline cache (zero network).

    Also swaps ``download_ixbrl`` in ``src.xbrl.historical`` for a local
    copy of the cached ``ixbrl.html`` for the duration of the test.
    """
    import src.xbrl.historical as historical_mod

    original_download_ixbrl = historical_mod.download_ixbrl

    def _offline_ixbrl(url, target_path, timeout=60, user_agent="NSE-XBRL-Parser/1.0 (iXBRL downloader)"):
        return _offline_download_ixbrl(
            offline_nse_client, url, target_path, timeout, user_agent
        )

    historical_mod.download_ixbrl = _offline_ixbrl

    def _build(symbol, basis, audit_status, financial_year,
               data_dir="data", verify_urls=False):
        return build_year_snapshot(
            symbol, basis, audit_status, financial_year,
            data_dir=data_dir, verify_urls=verify_urls, client=offline_nse_client,
        )

    try:
        yield _build
    finally:
        historical_mod.download_ixbrl = original_download_ixbrl
from __future__ import annotations
import hashlib
import json
import logging
import os
import random
import time
from datetime import date, datetime, timezone
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from .errors import NSEConnectionError, NSEHTTPError, NSEAPIError
from .normalization import format_nse_date, parse_nse_timestamp

logger = logging.getLogger(__name__)

BASE_URL = "https://www.nseindia.com"
API_ENDPOINT = "/api/integrated-filing-results"
DEFAULT_HEADERS = {
    "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36",
    "Accept": "application/json, text/plain, */*",
    "Referer": "https://www.nseindia.com/companies-listing/corporate-filings",
}

PAGE_SIZE = 20
MAX_PAGES = 50
REQUEST_TIMEOUT = 30
HEAD_TIMEOUT = 10
DOWNLOAD_TIMEOUT = 60
MAX_RETRIES = 3
RETRY_BACKOFF_BASE = 1.0


class NSEClient:
    """Client for NSE Integrated Filing API."""

    def __init__(
        self,
        base_url: str = BASE_URL,
        headers: Optional[dict[str, str]] = None,
        timeout: int = REQUEST_TIMEOUT,
        max_pages: int = MAX_PAGES,
        raw_dir: str = "data/raw/nse",
    ):
        self.base_url = base_url.rstrip("/")
        self.api_url = f"{self.base_url}{API_ENDPOINT}"
        self.timeout = timeout
        self.max_pages = max_pages
        self.raw_dir = Path(raw_dir)
        self.raw_dir.mkdir(parents=True, exist_ok=True)

        self.session = requests.Session()
        self.session.headers.update(DEFAULT_HEADERS)
        if headers:
            self.session.headers.update(headers)

        self._seed_session()

    def _seed_session(self) -> None:
        """Seed session with cookies by hitting NSE homepage."""
        try:
            resp = self.session.get(self.base_url, timeout=self.timeout)
            resp.raise_for_status()
            logger.debug("Session seeded with NSE homepage")
        except Exception as e:
            logger.warning(f"Failed to seed session from NSE homepage: {e}")

    def _request_with_retry(self, url: str, params: dict[str, Any]) -> requests.Response:
        """Execute GET request with bounded retries for transient errors."""
        last_error = None
        for attempt in range(MAX_RETRIES):
            try:
                resp = self.session.get(url, params=params, timeout=self.timeout)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise NSEHTTPError(
                        f"Transient HTTP error {resp.status_code}",
                        resp.status_code,
                        resp.url,
                    )
                resp.raise_for_status()
                return resp
            except requests.exceptions.Timeout as e:
                last_error = e
            except requests.exceptions.ConnectionError as e:
                last_error = e
            except NSEHTTPError as e:
                # Retry on transient status codes (429, 5xx)
                if e.status_code in (429, 500, 502, 503, 504):
                    last_error = e
                else:
                    raise
            except requests.exceptions.HTTPError as e:
                raise NSEHTTPError(
                    f"HTTP error: {e}",
                    e.response.status_code if e.response else 0,
                    e.response.url if e.response else url,
                ) from e

            if attempt < MAX_RETRIES - 1:
                backoff = RETRY_BACKOFF_BASE * (2**attempt) + random.uniform(0, 0.5)
                logger.warning(f"Request failed (attempt {attempt + 1}/{MAX_RETRIES}): {last_error}. Retrying in {backoff:.1f}s")
                time.sleep(backoff)

        raise NSEConnectionError(f"Max retries exceeded: {last_error}", last_error)

    def _persist_raw(self, symbol: str, period_end: date, page: int, raw_text: str) -> Path:
        """Save raw response text byte-for-byte."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        dir_path = self.raw_dir / symbol.upper() / period_end.isoformat()
        dir_path.mkdir(parents=True, exist_ok=True)
        file_path = dir_path / f"{ts}_p{page}.json"
        temp_path = file_path.with_suffix(".tmp")
        temp_path.write_text(raw_text, encoding="utf-8")
        temp_path.replace(file_path)
        logger.debug(f"Persisted raw response to {file_path}")
        return file_path

    def _make_composite_key(self, record: dict[str, Any]) -> str:
        """
        Create deterministic composite key for records without seq_Id.

        Note: seq_Id is an NSE filing identifier observed in the current
        dataset. It is used for deduplication within a single query.
        Global uniqueness across different symbols/periods is NOT assumed
        and must be validated over time.
        """
        key_parts = [
            record.get("symbol", ""),
            record.get("qe_Date", ""),
            record.get("type_Sub", ""),
            record.get("xbrl", ""),
            record.get("ixbrl", ""),
            record.get("audited", ""),
            record.get("consolidated", ""),
        ]
        key_str = "|".join(key_parts)
        return hashlib.sha256(key_str.encode()).hexdigest()[:16]

    def fetch_all(
        self,
        symbol: str,
        period_end: date,
        issuer: Optional[str] = None,
    ) -> tuple[list[dict[str, Any]], str]:
        """
        Fetch all pages for a given symbol and period_end.
        Returns (records, source_api_url) where source_api_url is the page-1 URL.
        """
        params = {
            "index": "equities",
            "symbol": symbol,
            "period_ended": format_nse_date(period_end),
            "type": "Integrated Filing- Financials",
            "size": PAGE_SIZE,
        }
        if issuer:
            params["issuer"] = issuer

        source_api_url = f"{self.api_url}?{urlencode(params)}&page=1"

        unique_records: dict[str, dict[str, Any]] = {}
        page = 1

        while page <= self.max_pages:
            params["page"] = page
            logger.info(f"Fetching page {page} for {symbol} {period_end.isoformat()}")

            resp = self._request_with_retry(self.api_url, params)
            raw_text = resp.text
            self._persist_raw(symbol, period_end, page, raw_text)

            try:
                data = resp.json()
            except json.JSONDecodeError as e:
                raise NSEAPIError(f"Invalid JSON response: {e}", raw_text) from e

            records = data.get("data", [])
            total_count = int(data.get("totalCount", 0))

            if not isinstance(records, list):
                raise NSEAPIError(f"Expected 'data' to be a list, got {type(records)}")

            new_count = 0
            for rec in records:
                seq_id = rec.get("seq_Id")
                key = seq_id if seq_id else self._make_composite_key(rec)
                if key not in unique_records:
                    unique_records[key] = rec
                    new_count += 1

            logger.info(f"Page {page}: {len(records)} records, {new_count} new, total unique: {len(unique_records)}")

            if len(unique_records) >= total_count:
                break

            if new_count == 0:
                if total_count > len(unique_records):
                    raise NSEAPIError(
                        f"Pagination incomplete: unique records ({len(unique_records)}) < totalCount ({total_count}) "
                        f"but page returned no new records"
                    )
                break

            page += 1

        if page > self.max_pages:
            raise NSEAPIError(f"Exceeded max pages ({self.max_pages}) for {symbol} {period_end.isoformat()}")

        return list(unique_records.values()), source_api_url

    def head_probe(self, url: str) -> Optional[int]:
        """Perform lightweight HEAD probe on XBRL URL. Returns status code or None on failure."""
        try:
            resp = self.session.head(url, timeout=HEAD_TIMEOUT, allow_redirects=True)
            return resp.status_code
        except Exception as e:
            logger.warning(f"HEAD probe failed for {url}: {e}")
            return None

    def download_file(self, url: str, timeout: int = DOWNLOAD_TIMEOUT) -> requests.Response:
        """
        Stream a file download with bounded retries for transient errors.

        Returns a stream-enabled requests.Response with status 200.
        Raises NSEHTTPError on non-transient non-200 status.
        """
        last_error = None
        for attempt in range(MAX_RETRIES):
            resp = None
            try:
                resp = self.session.get(url, stream=True, timeout=timeout)
                if resp.status_code in (429, 500, 502, 503, 504):
                    raise NSEHTTPError(
                        f"Transient HTTP error {resp.status_code}",
                        resp.status_code,
                        resp.url,
                    )
                if resp.status_code != 200:
                    raise NSEHTTPError(
                        f"Download failed with HTTP {resp.status_code}",
                        resp.status_code,
                        resp.url,
                    )
                return resp
            except requests.exceptions.Timeout as e:
                last_error = e
                if resp is not None:
                    resp.close()
            except requests.exceptions.ConnectionError as e:
                last_error = e
                if resp is not None:
                    resp.close()
            except NSEHTTPError as e:
                if resp is not None:
                    resp.close()
                if e.status_code in (429, 500, 502, 503, 504):
                    last_error = e
                else:
                    raise

            if attempt < MAX_RETRIES - 1:
                backoff = RETRY_BACKOFF_BASE * (2**attempt) + random.uniform(0, 0.5)
                logger.warning(f"Download failed (attempt {attempt + 1}/{MAX_RETRIES}): {last_error}. Retrying in {backoff:.1f}s")
                time.sleep(backoff)

        raise NSEConnectionError(f"Max retries exceeded: {last_error}", last_error)


def build_client(**kwargs) -> NSEClient:
    """Factory function for creating NSEClient."""
    return NSEClient(**kwargs)
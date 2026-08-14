import json
import hashlib
import pytest
from datetime import date
from pathlib import Path

from nse.downloader import download_xbrl, _compute_sha256
from nse.errors import XBRLDownloadError, XBRLIntegrityError, NSEHTTPError, NSEConnectionError
from nse.models import FilingResult
from nse.discovery import find_filing
from nse.client import NSEClient


def make_filing(symbol="TCS", xbrl_url="https://nsearchives.nseindia.com/corporate/xbrl/file.xml",
                period_end=date(2026, 3, 31), basis="consolidated", audit_status="audited",
                submission_type="Original", seq_id="150312"):
    return FilingResult(
        symbol=symbol,
        company_name="Test Company",
        isin=None,
        period_end=period_end,
        basis=basis,
        audit_status=audit_status,
        submission_type=submission_type,
        filing_date=None,
        broadcast_date=None,
        creation_date=None,
        revised_date=None,
        revision_remark=None,
        seq_id=seq_id,
        xbrl_url=xbrl_url,
        xbrl_file_size=None,
        ixbrl_url=None,
        ixbrl_file_size=None,
        raw_record={},
        source_api_url="https://mock/api",
        retrieved_at=None,
        all_candidate_records=[],
        xbrl_reference_present=True,
        xbrl_url_valid=True,
    )


class FakeResponse:
    def __init__(self, content: bytes, status: int = 200, content_type: str = "application/xml"):
        self.content = content
        self.status_code = status
        self.headers = {"Content-Type": content_type}
        self.url = "https://mock/xbrl.xml"
        self.closed = False

    def iter_content(self, chunk_size: int):
        for i in range(0, len(self.content), chunk_size):
            yield self.content[i:i + chunk_size]

    def close(self):
        self.closed = True


class FakeClient:
    def __init__(self, response=None, error=None):
        self.response = response
        self.error = error

    def download_file(self, url, timeout=60):
        if self.error is not None:
            raise self.error
        return self.response


CONTENT = b"""<?xml version="1.0" encoding="UTF-8"?>
<xbrli:xbrl xmlns:xbrli="http://www.xbrl.org/2003/instance">
  <context id="c1"><entity><identifier>TCS</identifier></entity></context>
</xbrli:xbrl>"""


class TestDownloadXbrlUnit:
    def test_successful_download(self, tmp_path):
        client = FakeClient(response=FakeResponse(CONTENT))
        filing = make_filing()

        result = download_xbrl(filing, tmp_path, client=client)

        expected_dir = tmp_path / "raw" / "nse" / "xbrl" / "TCS" / "2026-03-31" / "consolidated" / "audited" / "Original"
        assert result.file_path == expected_dir / "filing.xml"
        assert result.file_path.exists()
        assert result.file_path.read_bytes() == CONTENT
        assert result.http_status == 200
        assert result.content_type == "application/xml"
        assert result.content_length == len(CONTENT)
        assert result.sha256 == hashlib.sha256(CONTENT).hexdigest()
        assert filing.xbrl_download_status == 200

        metadata_path = expected_dir / "metadata.json"
        assert metadata_path.exists()
        meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        assert meta["symbol"] == "TCS"
        assert meta["period_end"] == "2026-03-31"
        assert meta["basis"] == "consolidated"
        assert meta["audit_status"] == "audited"
        assert meta["submission_type"] == "Original"
        assert meta["seq_id"] == "150312"
        assert meta["http_status"] == 200
        assert meta["content_length"] == len(CONTENT)
        assert meta["sha256"] == result.sha256

        assert not list(expected_dir.glob("*.part"))

    def test_redownload_unchanged_keeps_file(self, tmp_path):
        client = FakeClient(response=FakeResponse(CONTENT))
        filing = make_filing()

        first = download_xbrl(filing, tmp_path, client=client)
        original_mtime = first.file_path.stat().st_mtime_ns

        second = download_xbrl(filing, tmp_path, client=client)
        assert second.sha256 == first.sha256
        assert second.file_path.read_bytes() == CONTENT
        assert second.file_path.stat().st_mtime_ns == original_mtime
        assert not list(first.file_path.parent.glob("*.part"))

    def test_integrity_mismatch_raises(self, tmp_path):
        filing = make_filing()

        client = FakeClient(response=FakeResponse(CONTENT))
        download_xbrl(filing, tmp_path, client=client)

        meta_path = tmp_path / "raw" / "nse" / "xbrl" / "TCS" / "2026-03-31" / "consolidated" / "audited" / "Original" / "metadata.json"
        meta = json.loads(meta_path.read_text(encoding="utf-8"))
        expected = meta["sha256"]

        client.response = FakeResponse(b"DIFFERENT CONTENT")
        with pytest.raises(XBRLIntegrityError) as exc:
            download_xbrl(filing, tmp_path, client=client)
        assert exc.value.expected_sha256 == expected
        assert exc.value.actual_sha256 == hashlib.sha256(b"DIFFERENT CONTENT").hexdigest()
        assert exc.value.expected_sha256 != exc.value.actual_sha256
        assert not list(meta_path.parent.glob("*.part"))

    def test_non_200_raises_download_error(self, tmp_path):
        client = FakeClient(error=NSEHTTPError("HTTP 403", 403, "https://mock/xbrl.xml"))
        with pytest.raises(XBRLDownloadError) as exc:
            download_xbrl(make_filing(), tmp_path, client=client)
        assert exc.value.http_status == 403

    def test_network_error_raises_download_error(self, tmp_path):
        client = FakeClient(error=NSEConnectionError("connection refused"))
        with pytest.raises(XBRLDownloadError):
            download_xbrl(make_filing(), tmp_path, client=client)

    def test_no_part_files_left_after_failure(self, tmp_path):
        client = FakeClient(error=NSEConnectionError("boom"))
        with pytest.raises(XBRLDownloadError):
            download_xbrl(make_filing(), tmp_path, client=client)
        target_dir = tmp_path / "raw" / "nse" / "xbrl" / "TCS" / "2026-03-31" / "consolidated" / "audited" / "Original"
        assert not list(target_dir.glob("*.part"))

    def test_content_length_from_bytes_when_header_absent(self, tmp_path):
        resp = FakeResponse(CONTENT, content_type=None)
        resp.headers = {}
        client = FakeClient(response=resp)
        result = download_xbrl(make_filing(), tmp_path, client=client)
        assert result.content_type is None
        assert result.content_length == len(CONTENT)


class TestMutationDetection:
    def test_test_b_one_byte_change_detected(self, tmp_path):
        # Mandated Test B: sha256(A) != sha256(B) after a one-byte mutation
        path = tmp_path / "file.xml"
        path.write_bytes(CONTENT)
        sha_a = _compute_sha256(path)

        mutated = bytearray(CONTENT)
        mutated[0] ^= 0x01  # flip one byte
        path.write_bytes(bytes(mutated))
        sha_b = _compute_sha256(path)

        assert sha_a != sha_b

    def test_test_b_integrity_error_on_second_download(self, tmp_path):
        # Download, mutate source, re-download -> XBRLIntegrityError
        client = FakeClient(response=FakeResponse(CONTENT))
        filing = make_filing()
        download_xbrl(filing, tmp_path, client=client)

        mutated = bytearray(CONTENT)
        mutated[-1] ^= 0x01
        client.response = FakeResponse(bytes(mutated))

        with pytest.raises(XBRLIntegrityError):
            download_xbrl(filing, tmp_path, client=client)


@pytest.mark.integration
class TestDownloadXbrlIntegration:
    """Live end-to-end: find_filing -> download_xbrl against real NSE."""

    @pytest.fixture
    def real_client(self):
        return NSEClient()

    def _run(self, real_client, tmp_path, symbol, period_end, basis, audit, expected_seq):
        filing = find_filing(
            symbol=symbol,
            period_end=period_end,
            basis=basis,
            audit_status=audit,
            client=real_client,
            verify_urls=False,
        )
        assert filing.seq_id == expected_seq

        result = download_xbrl(filing, tmp_path, client=real_client)
        assert result.http_status == 200
        assert result.sha256 == _compute_sha256(result.file_path)
        assert result.file_path.stat().st_size > 0
        assert result.content_type is not None

        metadata_path = result.file_path.parent / "metadata.json"
        meta = json.loads(metadata_path.read_text(encoding="utf-8"))
        assert meta["sha256"] == result.sha256
        assert meta["symbol"] == symbol
        assert filing.xbrl_download_status == 200
        return result

    def test_tcs_fy2026_consolidated_live(self, real_client, tmp_path):
        self._run(real_client, tmp_path, "TCS", date(2026, 3, 31), "consolidated", "audited", "150312")

    def test_tcs_fy2026_standalone_live(self, real_client, tmp_path):
        self._run(real_client, tmp_path, "TCS", date(2026, 3, 31), "standalone", "audited", "150311")

    def test_lt_fy2026_standalone_revision_live(self, real_client, tmp_path):
        self._run(real_client, tmp_path, "LT", date(2026, 3, 31), "standalone", "audited", "156063")

    def test_lt_fy2026_consolidated_live(self, real_client, tmp_path):
        self._run(real_client, tmp_path, "LT", date(2026, 3, 31), "consolidated", "audited", "155661")

    def test_itc_fy2026_consolidated_live(self, real_client, tmp_path):
        self._run(real_client, tmp_path, "ITC", date(2026, 3, 31), "consolidated", "audited", "159756")
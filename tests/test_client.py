import pytest
import json
from datetime import date
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from nse.client import NSEClient, build_client
from nse.errors import NSEConnectionError, NSEHTTPError, NSEAPIError
from nse.normalization import format_nse_date


class TestNSEClient:
    @pytest.fixture
    def client(self, tmp_path):
        with patch.object(NSEClient, '_seed_session'):
            c = NSEClient(raw_dir=str(tmp_path / "raw"))
        return c

    def test_build_client(self):
        with patch.object(NSEClient, '_seed_session'):
            c = build_client()
            assert isinstance(c, NSEClient)

    def test_format_nse_date_used_in_params(self, client):
        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp = Mock()
            mock_resp.text = '{"data":[],"size":20,"page":0,"totalCount":0}'
            mock_resp.json.return_value = {"data": [], "size": 20, "page": 0, "totalCount": 0}
            mock_resp.raise_for_status = Mock()
            mock_req.return_value = mock_resp

            client.fetch_all("TCS", date(2026, 3, 31))

            call_args = mock_req.call_args
            # call_args is a tuple of (args, kwargs)
            params = call_args.kwargs.get('params') if call_args.kwargs else call_args.args[1]
            assert params['period_ended'] == '31-Mar-2026'


class TestFetchAllPagination:
    @pytest.fixture
    def client(self, tmp_path):
        with patch.object(NSEClient, '_seed_session'):
            c = NSEClient(raw_dir=str(tmp_path / "raw"), max_pages=5)
        return c

    def test_single_page(self, client):
        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp = Mock()
            mock_resp.text = '{"data":[{"seq_Id":"1"}],"size":20,"page":0,"totalCount":1}'
            mock_resp.json.return_value = {"data": [{"seq_Id": "1"}], "size": 20, "page": 0, "totalCount": 1}
            mock_req.return_value = mock_resp

            records, url = client.fetch_all("TCS", date(2026, 3, 31))

            assert len(records) == 1
            assert records[0]["seq_Id"] == "1"
            assert "page=1" in url

    def test_multiple_pages_dedup_by_seq_id(self, client):
        page1 = {"data": [{"seq_Id": "1"}, {"seq_Id": "2"}], "size": 20, "page": 0, "totalCount": 3}
        page2 = {"data": [{"seq_Id": "2"}, {"seq_Id": "3"}], "size": 20, "page": 1, "totalCount": 3}

        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp1 = Mock()
            mock_resp1.text = json.dumps(page1)
            mock_resp1.json.return_value = page1

            mock_resp2 = Mock()
            mock_resp2.text = json.dumps(page2)
            mock_resp2.json.return_value = page2

            mock_req.side_effect = [mock_resp1, mock_resp2]

            records, _ = client.fetch_all("TCS", date(2026, 3, 31))

            assert len(records) == 3
            seq_ids = {r["seq_Id"] for r in records}
            assert seq_ids == {"1", "2", "3"}

    def test_incomplete_pagination_raises(self, client):
        page1 = {"data": [{"seq_Id": "1"}], "size": 20, "page": 0, "totalCount": 5}
        page2 = {"data": [], "size": 20, "page": 1, "totalCount": 5}

        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp1 = Mock()
            mock_resp1.text = json.dumps(page1)
            mock_resp1.json.return_value = page1

            mock_resp2 = Mock()
            mock_resp2.text = json.dumps(page2)
            mock_resp2.json.return_value = page2

            mock_req.side_effect = [mock_resp1, mock_resp2]

            with pytest.raises(NSEAPIError) as exc:
                client.fetch_all("TCS", date(2026, 3, 31))
            assert "incomplete" in str(exc.value).lower()

    def test_composite_key_fallback(self, client):
        page1 = {"data": [{"xbrl": "a.xml"}, {"xbrl": "b.xml"}], "size": 20, "page": 0, "totalCount": 2}

        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp = Mock()
            mock_resp.text = json.dumps(page1)
            mock_resp.json.return_value = page1
            mock_req.return_value = mock_resp

            records, _ = client.fetch_all("TCS", date(2026, 3, 31))

            assert len(records) == 2


class TestRetryLogic:
    @pytest.fixture
    def client(self, tmp_path):
        with patch.object(NSEClient, '_seed_session'):
            c = NSEClient(raw_dir=str(tmp_path / "raw"), max_pages=2)
        return c

    def test_retry_on_429(self, client):
        # Mock session.get to return 429 then success
        with patch.object(client.session, 'get') as mock_get:
            mock_fail = Mock()
            mock_fail.status_code = 429
            mock_fail.raise_for_status.side_effect = Exception("429")

            mock_ok = Mock()
            mock_ok.text = '{"data":[],"size":20,"page":0,"totalCount":0}'
            mock_ok.json.return_value = {"data": [], "size": 20, "page": 0, "totalCount": 0}
            mock_ok.raise_for_status = Mock()
            mock_ok.status_code = 200

            mock_get.side_effect = [mock_fail, mock_ok]

            # Should retry and succeed on second attempt
            records, _ = client.fetch_all("TCS", date(2026, 3, 31))
            assert len(records) == 0
            assert mock_get.call_count == 2


class TestRawPersistence:
    @pytest.fixture
    def client(self, tmp_path):
        with patch.object(NSEClient, '_seed_session'):
            c = NSEClient(raw_dir=str(tmp_path / "raw"))
        return c

    def test_raw_file_created(self, client, tmp_path):
        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp = Mock()
            mock_resp.text = '{"data":[{"seq_Id":"1"}],"size":20,"page":0,"totalCount":1}'
            mock_resp.json.return_value = {"data": [{"seq_Id": "1"}], "size": 20, "page": 0, "totalCount": 1}
            mock_req.return_value = mock_resp

            client.fetch_all("TCS", date(2026, 3, 31))

            raw_files = list((tmp_path / "raw" / "TCS" / "2026-03-31").glob("*.json"))
            assert len(raw_files) == 1
            content = raw_files[0].read_text(encoding="utf-8")
            assert '"seq_Id":"1"' in content

    def test_raw_file_byte_for_byte(self, client, tmp_path):
        raw_text = '{"data":[{"seq_Id":"1"}],"size":20,"page":0,"totalCount":1}'

        with patch.object(client, '_request_with_retry') as mock_req:
            mock_resp = Mock()
            mock_resp.text = raw_text
            mock_resp.json.return_value = json.loads(raw_text)
            mock_req.return_value = mock_resp

            client.fetch_all("TCS", date(2026, 3, 31))

            raw_files = list((tmp_path / "raw" / "TCS" / "2026-03-31").glob("*.json"))
            saved = raw_files[0].read_bytes()
            assert saved == raw_text.encode('utf-8')


class TestHeadProbe:
    @pytest.fixture
    def client(self, tmp_path):
        with patch.object(NSEClient, '_seed_session'):
            c = NSEClient(raw_dir=str(tmp_path / "raw"))
        return c

    def test_head_probe_returns_status(self, client):
        with patch.object(client.session, 'head') as mock_head:
            mock_resp = Mock()
            mock_resp.status_code = 200
            mock_head.return_value = mock_resp

            status = client.head_probe("https://example.com/file.xml")
            assert status == 200

    def test_head_probe_returns_none_on_error(self, client):
        with patch.object(client.session, 'head') as mock_head:
            mock_head.side_effect = Exception("connection failed")

            status = client.head_probe("https://example.com/file.xml")
            assert status is None
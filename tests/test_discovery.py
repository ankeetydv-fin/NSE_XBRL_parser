import pytest
import json
from datetime import date
from unittest.mock import Mock, patch, MagicMock
from pathlib import Path

from nse.discovery import find_filing
from nse.errors import (
    FilingNotFoundError,
    FilingSelectionAmbiguityError,
    InvalidFilingMetadataError,
    InvalidXBRLReferenceError,
    NSEAPIError,
)
from nse.client import NSEClient


FIXTURE_DIR = Path(__file__).parent / "fixtures"


def load_fixture(name: str) -> dict:
    with open(FIXTURE_DIR / name, encoding="utf-8") as f:
        return json.load(f)


class MockNSEClient:
    def __init__(self, fixture_name: str):
        self.fixture = load_fixture(fixture_name)
        self.head_status = None

    def fetch_all(self, symbol, period_end, issuer=None):
        return self.fixture.get("data", []), "https://mock.api/url"

    def head_probe(self, url):
        return self.head_status


class TestFindFilingWithFixtures:
    def test_tcs_2026_03_31_consolidated(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.symbol == "TCS"
        assert result.basis == "consolidated"
        assert result.audit_status == "audited"
        assert result.submission_type == "Original"
        assert result.seq_id == "150312"
        assert result.xbrl_url is not None
        assert result.ixbrl_url is not None
        assert result.xbrl_reference_present is True
        assert result.xbrl_url_valid is True
        assert result.xbrl_probe_status is None
        assert result.xbrl_download_status is None
        assert result.selected_record == result.raw_record
        assert len(result.all_candidate_records) == 1

    def test_tcs_2026_03_31_standalone(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="standalone",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.symbol == "TCS"
        assert result.basis == "standalone"
        assert result.audit_status == "audited"
        assert result.submission_type == "Original"
        assert result.seq_id == "150311"

    def test_tcs_2026_06_30_consolidated(self):
        client = MockNSEClient("tcs_2026_06_30.json")
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 6, 30),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.symbol == "TCS"
        assert result.basis == "consolidated"
        assert result.audit_status == "audited"
        assert result.submission_type == "Original"
        assert result.seq_id == "173420"

    def test_lt_2026_03_31_standalone_selects_revision(self):
        client = MockNSEClient("lt_2026_03_31.json")
        result = find_filing(
            symbol="LT",
            period_end=date(2026, 3, 31),
            basis="standalone",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.symbol == "LT"
        assert result.basis == "standalone"
        assert result.submission_type == "Revision"
        assert result.seq_id == "156063"
        assert result.revised_date is not None
        assert "Paid_up Share Capital" in (result.revision_remark or "")
        assert len(result.all_candidate_records) == 3
        candidate_types = {r["type_Sub"] for r in result.all_candidate_records}
        assert candidate_types == {"Original", "Revision"}

    def test_lt_2026_03_31_consolidated_selects_original(self):
        client = MockNSEClient("lt_2026_03_31.json")
        result = find_filing(
            symbol="LT",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.symbol == "LT"
        assert result.basis == "consolidated"
        assert result.submission_type == "Original"
        assert result.seq_id == "155661"
        assert len(result.all_candidate_records) == 1

    def test_itc_2026_03_31_consolidated(self):
        client = MockNSEClient("itc_2026_03_31.json")
        result = find_filing(
            symbol="ITC",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.symbol == "ITC"
        assert result.company_name == "ITC Limited"
        assert result.basis == "consolidated"
        assert result.submission_type == "Original"
        assert result.seq_id == "159756"
        assert len(result.all_candidate_records) == 1

    def test_nonexistent_period_raises(self):
        client = MockNSEClient("tcs_empty.json")
        with pytest.raises(FilingNotFoundError) as exc:
            find_filing(
                symbol="TCS",
                period_end=date(1900, 1, 1),
                basis="consolidated",
                audit_status="audited",
                client=client,
                verify_urls=False,
            )
        assert exc.value.symbol == "TCS"
        assert exc.value.period_end == "1900-01-01"

    def test_missing_xbrl_raises(self):
        client = MockNSEClient("mock_missing_xbrl.json")
        with pytest.raises(InvalidXBRLReferenceError):
            find_filing(
                symbol="TCS",
                period_end=date(2026, 3, 31),
                basis="consolidated",
                audit_status="audited",
                client=client,
                verify_urls=False,
            )

    def test_multiple_revisions_shuffled_picks_latest(self):
        client = MockNSEClient("mock_revisions_shuffled.json")
        result = find_filing(
            symbol="LT",
            period_end=date(2026, 3, 31),
            basis="standalone",
            audit_status="audited",
            client=client,
            verify_urls=False,
        )
        assert result.seq_id == "156063"
        assert result.submission_type == "Revision"


class TestFindFilingErrors:
    def test_unknown_basis_raises(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        with pytest.raises(InvalidFilingMetadataError):
            find_filing(
                symbol="TCS",
                period_end=date(2026, 3, 31),
                basis="Consol",
                audit_status="audited",
                client=client,
                verify_urls=False,
            )

    def test_unknown_audit_raises(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        with pytest.raises(InvalidFilingMetadataError):
            find_filing(
                symbol="TCS",
                period_end=date(2026, 3, 31),
                basis="consolidated",
                audit_status="Reviewed",
                client=client,
                verify_urls=False,
            )

    def test_symbol_mismatch_raises(self):
        fixture = load_fixture("tcs_2026_03_31.json")
        fixture["data"][0]["symbol"] = "INFY"
        import tempfile
        with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
            json.dump(fixture, f)
            temp_path = f.name

        class BadClient:
            def fetch_all(self, *a, **kw):
                with open(temp_path, encoding="utf-8") as fp:
                    data = json.load(fp)
                return data.get("data", []), "mock"
            def head_probe(self, url):
                return None

        with pytest.raises(InvalidFilingMetadataError):
            find_filing(
                symbol="TCS",
                period_end=date(2026, 3, 31),
                basis="consolidated",
                audit_status="audited",
                client=BadClient(),
                verify_urls=False,
            )

    def test_head_probe_recorded(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        client.head_status = 200
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=True,
        )
        assert result.xbrl_probe_status == 200

    def test_head_probe_403_does_not_flip_url_valid(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        client.head_status = 403
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=True,
        )
        assert result.xbrl_reference_present is True
        assert result.xbrl_url_valid is True
        assert result.xbrl_probe_status == 403

    def test_head_probe_failure_records_none(self):
        client = MockNSEClient("tcs_2026_03_31.json")
        client.head_status = None
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=client,
            verify_urls=True,
        )
        assert result.xbrl_reference_present is True
        assert result.xbrl_url_valid is True
        assert result.xbrl_probe_status is None


@pytest.mark.integration
class TestFindFilingIntegration:
    """Integration tests hitting live NSE API. Marked for optional execution."""

    @pytest.fixture
    def real_client(self):
        return NSEClient()

    def test_tcs_2026_03_31_consolidated_live(self, real_client):
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=real_client,
            verify_urls=True,
        )
        assert result.symbol == "TCS"
        assert result.basis == "consolidated"
        assert result.submission_type == "Original"
        assert result.xbrl_url is not None
        assert result.ixbrl_url is not None
        assert result.xbrl_reference_present is True
        assert result.xbrl_url_valid is True

    def test_tcs_2026_03_31_standalone_live(self, real_client):
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 3, 31),
            basis="standalone",
            audit_status="audited",
            client=real_client,
            verify_urls=True,
        )
        assert result.symbol == "TCS"
        assert result.basis == "standalone"
        assert result.submission_type == "Original"

    def test_tcs_2026_06_30_live(self, real_client):
        result = find_filing(
            symbol="TCS",
            period_end=date(2026, 6, 30),
            basis="consolidated",
            audit_status="audited",
            client=real_client,
            verify_urls=True,
        )
        assert result.symbol == "TCS"
        assert result.basis == "consolidated"
        assert result.submission_type == "Original"

    def test_lt_2026_03_31_standalone_live(self, real_client):
        result = find_filing(
            symbol="LT",
            period_end=date(2026, 3, 31),
            basis="standalone",
            audit_status="audited",
            client=real_client,
            verify_urls=True,
        )
        assert result.symbol == "LT"
        assert result.basis == "standalone"
        assert result.submission_type == "Revision"
        assert result.seq_id == "156063"

    def test_lt_2026_03_31_consolidated_live(self, real_client):
        result = find_filing(
            symbol="LT",
            period_end=date(2026, 3, 31),
            basis="consolidated",
            audit_status="audited",
            client=real_client,
            verify_urls=True,
        )
        assert result.symbol == "LT"
        assert result.basis == "consolidated"
        assert result.submission_type == "Original"
        assert result.seq_id == "155661"
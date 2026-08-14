import pytest
from datetime import date, datetime
from zoneinfo import ZoneInfo

from nse.normalization import (
    parse_nse_date,
    parse_nse_timestamp,
    format_nse_date,
    normalize_basis,
    normalize_audit,
    is_valid_xbrl_url,
    parse_file_size,
    get_revision_timestamp,
)


class TestParseNSEDate:
    def test_uppercase_month(self):
        assert parse_nse_date("31-MAR-2026") == date(2026, 3, 31)

    def test_titlecase_month(self):
        assert parse_nse_date("31-Mar-2026") == date(2026, 3, 31)

    def test_lowercase_month(self):
        assert parse_nse_date("31-mar-2026") == date(2026, 3, 31)

    def test_september_abbreviation(self):
        assert parse_nse_date("01-SEP-2026") == date(2026, 9, 1)

    def test_invalid_format(self):
        with pytest.raises(ValueError):
            parse_nse_date("2026-03-31")

    def test_empty_string(self):
        with pytest.raises(ValueError):
            parse_nse_date("")


class TestParseNSETimestamp:
    def test_timestamp_with_time(self):
        dt = parse_nse_timestamp("09-Apr-2026 23:42:16")
        assert dt == datetime(2026, 4, 9, 23, 42, 16, tzinfo=ZoneInfo("Asia/Kolkata"))

    def test_none_returns_none(self):
        assert parse_nse_timestamp(None) is None

    def test_empty_string_returns_none(self):
        assert parse_nse_timestamp("") is None

    def test_revision_timestamp(self):
        dt = parse_nse_timestamp("07-MAY-2026 18:28:47")
        assert dt == datetime(2026, 5, 7, 18, 28, 47, tzinfo=ZoneInfo("Asia/Kolkata"))


class TestFormatNSEDate:
    def test_formats_correctly(self):
        assert format_nse_date(date(2026, 3, 31)) == "31-Mar-2026"

    def test_single_digit_day(self):
        assert format_nse_date(date(2026, 1, 5)) == "05-Jan-2026"


class TestNormalizeBasis:
    def test_consolidated(self):
        assert normalize_basis("Consolidated") == "consolidated"

    def test_consolidated_lowercase(self):
        assert normalize_basis("consolidated") == "consolidated"

    def test_typo_consoloidated(self):
        assert normalize_basis("Consoloidated") == "consolidated"

    def test_standalone(self):
        assert normalize_basis("Standalone") == "standalone"

    def test_standalone_lowercase(self):
        assert normalize_basis("standalone") == "standalone"

    def test_stand_alone(self):
        assert normalize_basis("Stand Alone") == "standalone"

    def test_unknown_returns_none(self):
        assert normalize_basis("Consol") is None

    def test_empty_returns_none(self):
        assert normalize_basis("") is None


class TestNormalizeAudit:
    def test_audited(self):
        assert normalize_audit("Audited") == "audited"

    def test_unaudited(self):
        assert normalize_audit("Unaudited") == "unaudited"

    def test_case_insensitive(self):
        assert normalize_audit("audited") == "audited"

    def test_unknown_returns_none(self):
        assert normalize_audit("Reviewed") is None

    def test_empty_returns_none(self):
        assert normalize_audit("") is None


class TestIsValidXBRLUrl:
    def test_valid_https(self):
        assert is_valid_xbrl_url("https://nsearchives.nseindia.com/corporate/xbrl/file.xml")

    def test_valid_other_host(self):
        assert is_valid_xbrl_url("https://example.com/file.xml")

    def test_dash_returns_false(self):
        assert is_valid_xbrl_url("-") is False

    def test_empty_returns_false(self):
        assert is_valid_xbrl_url("") is False

    def test_none_returns_false(self):
        assert is_valid_xbrl_url(None) is False

    def test_http_not_https(self):
        assert is_valid_xbrl_url("http://example.com/file.xml") is False


class TestParseFileSize:
    def test_kb(self):
        assert parse_file_size("107.27 KB") == 109844

    def test_mb(self):
        # 1.09 MB = 1.09 * 1024 * 1024 = 1142947.84 -> round to 1142948
        assert parse_file_size("1.09 MB") == 1142948

    def test_zero_bytes(self):
        assert parse_file_size("0 Bytes") == 0

    def test_bytes(self):
        assert parse_file_size("1024 Bytes") == 1024

    def test_gb(self):
        assert parse_file_size("1 GB") == 1073741824

    def test_unparseable_returns_none(self):
        assert parse_file_size("unknown") is None

    def test_empty_returns_none(self):
        assert parse_file_size("") is None


class TestGetRevisionTimestamp:
    def test_revised_date_preferred(self):
        rec = {
            "revised_Date": "07-MAY-2026 18:28:47",
            "broadcast_Date": "09-Apr-2026 23:42:16",
            "creation_Date": "09-Apr-2026 23:42:18",
        }
        ts = get_revision_timestamp(rec)
        assert ts == datetime(2026, 5, 7, 18, 28, 47, tzinfo=ZoneInfo("Asia/Kolkata"))

    def test_fallback_to_broadcast(self):
        rec = {
            "revised_Date": None,
            "broadcast_Date": "09-Apr-2026 23:42:16",
            "creation_Date": "09-Apr-2026 23:42:18",
        }
        ts = get_revision_timestamp(rec)
        assert ts == datetime(2026, 4, 9, 23, 42, 16, tzinfo=ZoneInfo("Asia/Kolkata"))

    def test_fallback_to_creation(self):
        rec = {
            "revised_Date": None,
            "broadcast_Date": None,
            "creation_Date": "09-Apr-2026 23:42:18",
        }
        ts = get_revision_timestamp(rec)
        assert ts == datetime(2026, 4, 9, 23, 42, 18, tzinfo=ZoneInfo("Asia/Kolkata"))

    def test_all_none_returns_none(self):
        rec = {"revised_Date": None, "broadcast_Date": None, "creation_Date": None}
        assert get_revision_timestamp(rec) is None
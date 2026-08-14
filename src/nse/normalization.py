from __future__ import annotations
import re
from datetime import date, datetime, time
from zoneinfo import ZoneInfo
from urllib.parse import urlparse
from typing import Optional

IST = ZoneInfo("Asia/Kolkata")

MONTHS = {
    "JAN": 1, "FEB": 2, "MAR": 3, "APR": 4, "MAY": 5, "JUN": 6,
    "JUL": 7, "AUG": 8, "SEP": 9, "OCT": 10, "NOV": 11, "DEC": 12,
}

MONTHS_ABBR = {
    1: "Jan", 2: "Feb", 3: "Mar", 4: "Apr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Aug", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dec",
}

BASIS_MAP = {
    "consolidated": "consolidated",
    "consoloidated": "consolidated",
    "standalone": "standalone",
    "stand alone": "standalone",
}

AUDIT_MAP = {
    "audited": "audited",
    "unaudited": "unaudited",
}


def parse_nse_date(date_str: str) -> date:
    """Parse NSE date strings like '31-MAR-2026' or '31-Mar-2026'."""
    if not date_str:
        raise ValueError("Empty date string")
    parts = date_str.strip().split("-")
    if len(parts) != 3:
        raise ValueError(f"Invalid date format: {date_str}")
    day_str, month_str, year_str = parts
    month_key = month_str.upper()[:3]
    if month_key not in MONTHS:
        raise ValueError(f"Unknown month: {month_str}")
    return date(int(year_str), MONTHS[month_key], int(day_str))


def parse_nse_timestamp(ts_str: str | None) -> datetime | None:
    """Parse NSE timestamp strings like '09-Apr-2026 23:42:16' into aware IST datetime."""
    if not ts_str:
        return None
    ts_str = ts_str.strip()
    if not ts_str:
        return None
    try:
        date_part, time_part = ts_str.split(" ", 1)
    except ValueError:
        raise ValueError(f"Invalid timestamp format: {ts_str}")
    d = parse_nse_date(date_part)
    h, m, s = map(int, time_part.split(":"))
    return datetime.combine(d, time(h, m, s), tzinfo=IST)


def format_nse_date(d: date) -> str:
    """Format date as NSE expects: 'DD-MMM-YYYY' (e.g., '31-Mar-2026')."""
    return f"{d.day:02d}-{MONTHS_ABBR[d.month]}-{d.year}"


def normalize_basis(value: str | None) -> str | None:
    """Normalize consolidation basis to canonical form."""
    if not value:
        return None
    key = value.strip().lower()
    key = re.sub(r"\s+", " ", key)
    return BASIS_MAP.get(key)


def normalize_audit(value: str | None) -> str | None:
    """Normalize audit status to canonical form."""
    if not value:
        return None
    key = value.strip().lower()
    return AUDIT_MAP.get(key)


def is_xbrl_reference_present(value: str | None) -> bool:
    """Check whether the raw record actually carries an XBRL reference."""
    return value is not None and value != "" and value != "-"


def is_valid_xbrl_url(url: str | None) -> bool:
    """Check if XBRL URL is structurally valid."""
    if not is_xbrl_reference_present(url):
        return False
    try:
        parsed = urlparse(url)
        return parsed.scheme == "https" and parsed.netloc != ""
    except Exception:
        return False


def parse_file_size(size_str: str | None) -> int | None:
    """Parse file size strings like '107.27 KB' or '0 Bytes' to bytes (int)."""
    if not size_str:
        return None
    size_str = size_str.strip().upper()
    if size_str == "0 BYTES":
        return 0
    match = re.match(r"^([\d.]+)\s*(KB|MB|GB|BYTES?)$", size_str)
    if not match:
        return None
    value, unit = match.groups()
    value = float(value)
    multipliers = {
        "KB": 1024,
        "MB": 1024 * 1024,
        "GB": 1024 * 1024 * 1024,
        "BYTE": 1,
        "BYTES": 1,
    }
    multiplier = multipliers.get(unit)
    if multiplier is None:
        return None
    return round(value * multiplier)


def get_revision_timestamp(record: dict) -> datetime | None:
    """Get the best available revision timestamp for a record."""
    for field in ("revised_Date", "broadcast_Date", "creation_Date"):
        ts = parse_nse_timestamp(record.get(field))
        if ts is not None:
            return ts
    return None
from __future__ import annotations

from .client import NSEClient, build_client
from .discovery import find_filing
from .downloader import download_xbrl
from .errors import (
    FilingNotFoundError,
    FilingSelectionAmbiguityError,
    InvalidFilingMetadataError,
    InvalidXBRLReferenceError,
    NSEAPIError,
    NSEConnectionError,
    NSEHTTPError,
    XBRLDownloadError,
    XBRLIntegrityError,
)
from .models import FilingResult, XBRLDownloadResult
from .normalization import (
    format_nse_date,
    is_valid_xbrl_url,
    is_xbrl_reference_present,
    normalize_audit,
    normalize_basis,
    parse_file_size,
    parse_nse_date,
    parse_nse_timestamp,
)
from .revision import select_latest_submission

__version__ = "2.0.0"

__all__ = [
    "NSEClient",
    "build_client",
    "find_filing",
    "download_xbrl",
    "FilingResult",
    "XBRLDownloadResult",
    "FilingNotFoundError",
    "FilingSelectionAmbiguityError",
    "InvalidFilingMetadataError",
    "InvalidXBRLReferenceError",
    "NSEAPIError",
    "NSEConnectionError",
    "NSEHTTPError",
    "XBRLDownloadError",
    "XBRLIntegrityError",
    "select_latest_submission",
    "normalize_basis",
    "normalize_audit",
    "parse_nse_date",
    "parse_nse_timestamp",
    "format_nse_date",
    "is_valid_xbrl_url",
    "is_xbrl_reference_present",
    "parse_file_size",
]
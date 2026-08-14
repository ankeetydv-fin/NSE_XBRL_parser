class NSEError(Exception):
    """Base exception for NSE-related errors."""


class NSEConnectionError(NSEError):
    """Raised when a network connection to NSE fails."""
    def __init__(self, message: str, original_error: Exception | None = None):
        super().__init__(message)
        self.original_error = original_error


class NSEHTTPError(NSEError):
    """Raised when NSE returns an HTTP error status (4xx, 5xx)."""
    def __init__(self, message: str, status_code: int, url: str):
        super().__init__(message)
        self.status_code = status_code
        self.url = url


class NSEAPIError(NSEError):
    """Raised when NSE API returns malformed or unexpected data."""
    def __init__(self, message: str, response_text: str | None = None):
        super().__init__(message)
        self.response_text = response_text


class FilingNotFoundError(NSEError):
    """Raised when no filing matches the search criteria."""
    def __init__(self, symbol: str, period_end: str, basis: str, audit_status: str):
        message = (
            f"No filing found for symbol={symbol}, period_end={period_end}, "
            f"basis={basis}, audit_status={audit_status}"
        )
        super().__init__(message)
        self.symbol = symbol
        self.period_end = period_end
        self.basis = basis
        self.audit_status = audit_status


class FilingSelectionAmbiguityError(NSEError):
    """Raised when multiple filings match and cannot be deterministically resolved."""
    def __init__(self, message: str, candidates: list[dict]):
        super().__init__(message)
        self.candidates = candidates


class InvalidFilingMetadataError(NSEError):
    """Raised when a filing record contains invalid or unrecognized metadata."""
    def __init__(self, message: str, record: dict | None = None):
        super().__init__(message)
        self.record = record


class InvalidXBRLReferenceError(NSEError):
    """Raised when the selected filing has an invalid or missing XBRL URL."""
    def __init__(self, message: str, record: dict | None = None):
        super().__init__(message)
        self.record = record


class XBRLDownloadError(NSEError):
    """Raised when XBRL file download fails (network, timeout, non-200 HTTP)."""
    def __init__(self, message: str, http_status: int | None = None, url: str | None = None):
        super().__init__(message)
        self.http_status = http_status
        self.url = url


class XBRLIntegrityError(NSEError):
    """Raised when downloaded XBRL SHA-256 does not match the stored value."""
    def __init__(self, message: str, expected_sha256: str, actual_sha256: str, file_path: str | None = None):
        super().__init__(message)
        self.expected_sha256 = expected_sha256
        self.actual_sha256 = actual_sha256
        self.file_path = file_path
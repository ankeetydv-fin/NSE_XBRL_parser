"""Errors for the XBRL reconnaissance package."""


class XBRLParseError(ValueError):
    """The document is not well-formed XML (no lenient parsing is allowed)."""

    def __init__(self, message: str, file_path: str = "", cause: Exception | None = None):
        self.file_path = file_path
        self.cause = cause
        super().__init__(message)
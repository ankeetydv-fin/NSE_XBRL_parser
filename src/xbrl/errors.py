"""Errors for the XBRL reconnaissance package."""


class XBRLParseError(ValueError):
    """The document is not well-formed XML (no lenient parsing is allowed)."""

    def __init__(self, message: str, file_path: str = "", cause: Exception | None = None):
        self.file_path = file_path
        self.cause = cause
        super().__init__(message)


class XBRLStructureError(ValueError):
    """Count validation mismatch between parsed elements and XML element counts."""

    def __init__(self, message: str, mismatches: list[str] | None = None):
        self.mismatches = mismatches or []
        super().__init__(message)


# Phase 3C: Semantic Registry Errors


class SemanticRegistryError(Exception):
    """Base exception for semantic registry operations."""


class TaxonomyImportError(SemanticRegistryError):
    """Raised when taxonomy import fails at any validation gate."""

    def __init__(self, message: str, gate: str, details: dict | None = None):
        super().__init__(message)
        self.gate = gate
        self.details = details or {}


class TaxonomyVersionMismatchError(TaxonomyImportError):
    """Raised when taxonomy version in manifest doesn't match expected."""

    pass


class TaxonomyHashMismatchError(TaxonomyImportError):
    """Raised when file SHA-256 doesn't match manifest."""

    def __init__(self, message: str, file_path: str, expected: str, actual: str):
        super().__init__(message, gate="hash_verification")
        self.file_path = file_path
        self.expected = expected
        self.actual = actual
"""XBRL reconnaissance package (Phase 2B).

Read-only inspection utilities for NSE Reg 33 Ind AS XBRL instance documents.
No canonical financial extraction; raw XML is treated as a black box.
"""

from .errors import XBRLParseError
from .loader import XbrlDocument, load_document
from .recon import (
    ContextInfo,
    FactInfo,
    ReconReport,
    UnitInfo,
    recon_document,
)
from .fingerprint import context_fingerprint, unit_fingerprint

__all__ = [
    "XBRLParseError",
    "XbrlDocument",
    "load_document",
    "ContextInfo",
    "FactInfo",
    "UnitInfo",
    "ReconReport",
    "recon_document",
    "context_fingerprint",
    "unit_fingerprint",
]
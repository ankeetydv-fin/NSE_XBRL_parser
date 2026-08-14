"""XBRL package (Phase 2B reconnaissance + Phase 2C fact engine).

Read-only inspection and extraction utilities for NSE Reg 33 Ind AS XBRL
instance documents. Raw XML is treated as a black box; no canonical
financial extraction and no semantic resolution.
"""

from .errors import XBRLParseError, XBRLStructureError
from .loader import XbrlDocument, load_document
from .recon import (
    ContextInfo,
    FactInfo,
    ReconReport,
    UnitInfo,
    recon_document,
)
from .fingerprint import context_fingerprint, unit_fingerprint
from .models import (
    Context,
    DimensionMember,
    FactExtractionResult,
    ExtractionValidation,
    RawFact,
    Unit,
    make_context_fingerprint,
    make_fact_id,
    make_unit_fingerprint,
)
from .fact_engine import extract_document
from .adapter.nse import NSEExtraction, NSEFactView, adapt_nse

__all__ = [
    "XBRLParseError",
    "XBRLStructureError",
    "XbrlDocument",
    "load_document",
    "ContextInfo",
    "FactInfo",
    "UnitInfo",
    "ReconReport",
    "recon_document",
    "context_fingerprint",
    "unit_fingerprint",
    "Context",
    "DimensionMember",
    "RawFact",
    "Unit",
    "FactExtractionResult",
    "ExtractionValidation",
    "make_context_fingerprint",
    "make_fact_id",
    "make_unit_fingerprint",
    "extract_document",
    "adapt_nse",
    "NSEExtraction",
    "NSEFactView",
]
"""Well-formedness loading and document metadata for XBRL instances."""

from __future__ import annotations

import hashlib
import io
import re
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

from .errors import XBRLParseError

CHUNK_SIZE = 64 * 1024

_XML_DECL_RE = re.compile(r"^\s*<\?xml[^>]*encoding\s*=\s*[\"']([^\"']+)[\"']", re.IGNORECASE)

_XMLNS_PREFIXED_RE = re.compile(r'xmlns:([A-Za-z_][\w.-]*)\s*=\s*["\']([^"\']+)["\']')
_XMLNS_DEFAULT_RE = re.compile(r'xmlns\s*=\s*["\']([^"\']+)["\']')

_XBRL_INSTANCE_NS = "http://www.xbrl.org/2003/instance"

_SNIPPET_RE = re.compile(
    r'<(\w+):([\w.-]+)([^>]*)>(.*?)</\1:\2>',
    re.DOTALL,
)
_CONTEXT_REF_RE = re.compile(r'contextRef="([^"]*)"')
_ID_RE = re.compile(r'\bid="([^"]*)"')


def _build_snippet_indexes(raw_text: str):
    fact_index: dict[tuple[str, str], str] = {}
    context_index: dict[str, str] = {}
    unit_index: dict[str, str] = {}
    for m in _SNIPPET_RE.finditer(raw_text):
        local = m.group(2)
        attrs = m.group(3)
        snippet = m.group(0)
        cr = _CONTEXT_REF_RE.search(attrs)
        if cr is not None:
            fact_index.setdefault((local, cr.group(1)), snippet)
            continue
        idm = _ID_RE.search(attrs)
        if idm is None:
            continue
        if local == "context":
            context_index.setdefault(idm.group(1), snippet)
        elif local == "unit":
            unit_index.setdefault(idm.group(1), snippet)
    return fact_index, context_index, unit_index


def _compute_sha256(raw_bytes: bytes) -> str:
    return hashlib.sha256(raw_bytes).hexdigest()


def _detect_declared_encoding(raw_bytes: bytes) -> str | None:
    head = raw_bytes[:1024]
    try:
        text = head.decode("utf-8", errors="replace")
    except Exception:
        return None
    match = _XML_DECL_RE.match(text)
    return match.group(1) if match else None


def _extract_namespace_map(raw_text: str) -> dict[str, str]:
    nsmap: dict[str, str] = {}
    for m in _XMLNS_PREFIXED_RE.finditer(raw_text):
        nsmap.setdefault(m.group(1), m.group(2))
    for m in _XMLNS_DEFAULT_RE.finditer(raw_text):
        nsmap.setdefault("", m.group(1))
    return nsmap


@dataclass
class XbrlDocument:
    """A loaded, well-formed XBRL instance document (raw, uninterpreted)."""

    path: Path
    file_size: int
    sha256: str
    declared_encoding: str | None
    root: ET.Element
    namespace_map: dict[str, str] = field(default_factory=dict)
    raw_text: str = ""
    fact_snippet_index: dict[tuple[str, str], str] = field(default_factory=dict)
    context_snippet_index: dict[str, str] = field(default_factory=dict)
    unit_snippet_index: dict[str, str] = field(default_factory=dict)


def load_document(path: str | Path) -> XbrlDocument:
    """Parse an XBRL instance document strictly.

    Args:
        path: Path to the XML file.

    Returns:
        XbrlDocument with raw metadata and parsed root element.

    Raises:
        XBRLParseError: the file is not well-formed XML. No lenient parsing
            is performed; a malformed document must fail loudly.
    """
    path = Path(path)
    try:
        with open(path, "rb") as f:
            raw_bytes = f.read()
        tree = ET.parse(io.BytesIO(raw_bytes))
    except (ET.ParseError, OSError) as e:
        raise XBRLParseError(
            f"Malformed or unreadable XML at {path}: {e}",
            file_path=str(path),
            cause=e,
        )

    raw_text = raw_bytes.decode("utf-8", errors="replace")
    fact_index, context_index, unit_index = _build_snippet_indexes(raw_text)
    namespace_map = _extract_namespace_map(raw_text)

    return XbrlDocument(
        path=path,
        file_size=len(raw_bytes),
        sha256=_compute_sha256(raw_bytes),
        declared_encoding=_detect_declared_encoding(raw_bytes),
        root=tree.getroot(),
        namespace_map=namespace_map,
        raw_text=raw_text,
        fact_snippet_index=fact_index,
        context_snippet_index=context_index,
        unit_snippet_index=unit_index,
    )


def resolve_qname(value: str, namespace_map: dict[str, str]) -> str:
    """Resolve a (possibly prefixed) QName string to Clark notation."""
    if ":" in value:
        prefix, local = value.split(":", 1)
        uri = namespace_map.get(prefix)
        if uri is None:
            return value
        return f"{{{uri}}}{local}"
    return value
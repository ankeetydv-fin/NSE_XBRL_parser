"""Well-formedness loading and document metadata for XBRL instances."""

from __future__ import annotations

import hashlib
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


def _compute_sha256(path: Path) -> str:
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def _detect_declared_encoding(path: Path) -> str | None:
    with open(path, "rb") as f:
        head = f.read(1024)
    try:
        text = head.decode("utf-8", errors="replace")
    except Exception:
        return None
    match = _XML_DECL_RE.match(text)
    return match.group(1) if match else None


def _extract_namespace_map(path: Path) -> dict[str, str]:
    """Recover prefix -> URI declarations from the raw document text.

    ElementTree resolves QNames at parse time and drops ``xmlns``
    declarations from element attributes, so the prefix map is recovered
    from the raw bytes instead.
    """
    with open(path, "rb") as f:
        raw = f.read()
    try:
        text = raw.decode("utf-8", errors="replace")
    except Exception:
        return {}
    nsmap: dict[str, str] = {}
    for m in _XMLNS_PREFIXED_RE.finditer(text):
        nsmap.setdefault(m.group(1), m.group(2))
    for m in _XMLNS_DEFAULT_RE.finditer(text):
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
        tree = ET.parse(str(path))
    except (ET.ParseError, OSError) as e:
        raise XBRLParseError(
            f"Malformed or unreadable XML at {path}: {e}",
            file_path=str(path),
            cause=e,
        )

    root = tree.getroot()

    namespace_map = _extract_namespace_map(path)

    return XbrlDocument(
        path=path,
        file_size=path.stat().st_size,
        sha256=_compute_sha256(path),
        declared_encoding=_detect_declared_encoding(path),
        root=root,
        namespace_map=namespace_map,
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
"""Phase 4A — iXBRL Presentation Extraction Layer.

Extracts statement sections, labels, displayed values, and (where present)
XBRL concept / context references from NSE iXBRL HTML files.

NSE iXBRL files (observed corpus: TCS, LT, ITC FY2026) are rendered XHTML
1.0 Transitional containing NO ix:* attributes and NO contextRef / unitRef
on data cells.  Structure is recovered from the visual HTML layout (headings,
table CSS classes, column order).  If a future NSE filing does contain ix:*
inline XBRL attributes, this module also handles them via standard attribute
inspection.

No external dependencies beyond the Python standard library.

Architectural boundary:
  - No semantic inference.
  - No concept renaming or canonical mapping.
  - No float.  Displayed values are preserved as raw strings.
  - No XBRL fact deduplication.
  - Does not raise on parse errors; issues are captured as warnings.
"""

from __future__ import annotations

import logging
import urllib.error
import urllib.request
from dataclasses import dataclass
from html.parser import HTMLParser
from pathlib import Path
from typing import Optional

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# CSS class fragments that mark section-heading rows within a table.
# Matched against the lowercased space-split class string.
# ---------------------------------------------------------------------------
_SECTION_ROW_CLASSES: frozenset[str] = frozenset({
    "subtitle_bg",
    "subtitle",
    "header_bg",
    "section_header",
    "report_heading",
    "table_heading",
    "heading_bg",
    "headingbg",
    "subheading",
    "subheading_bg",
})

# CSS class fragments that mark total / subtotal rows (still data rows).
_TOTAL_ROW_CLASSES: frozenset[str] = frozenset({
    "total_bg",
    "total",
    "subtotal_bg",
    "subtotal",
    "grand_total",
    "totalbg",
    "subtotalbg",
})

# Inline XBRL element local names (prefix is stripped before matching,
# and the result is lower-cased for comparison).
_IX_FACT_LOCALS: frozenset[str] = frozenset({
    "nonfraction",
    "nonnumeric",
    "fraction",
})

# HTML heading tag local names.
_HEADING_TAGS: frozenset[str] = frozenset({"h1", "h2", "h3", "h4", "h5", "h6"})


# ===========================================================================
# Public data models
# ===========================================================================


@dataclass(frozen=True, slots=True)
class PresentationLineItem:
    """One displayed cell in the iXBRL presentation.

    A single table data row with N value columns produces N
    ``PresentationLineItem`` objects, all sharing the same ``label``.
    ``column_index`` (0-based) distinguishes the value columns.
    Ordering across all rows is given by ``order``.
    """

    statement_section: str
    """Nearest preceding h1-h6 heading text, e.g. "Financial Results Ind-AS".
    Falls back to "General" if no heading precedes the table."""

    subsection: Optional[str]
    """Text of the last subtitle_bg row within this table, e.g. "1 Income".
    None if no subsection heading has been seen yet."""

    label: str
    """Visible label from the first cell of the row (whitespace-normalised)."""

    order: int
    """Monotonically increasing document position (0-based)."""

    column_index: int
    """0 = first value column, 1 = second value column, …"""

    column_header: Optional[str]
    """Column heading text detected from <th> row, e.g. "Q4 FY2026".
    None if no column headers were detected."""

    displayed_value: Optional[str]
    """Cell text exactly as shown: "70,69,800.00", "(25,400.00)", or None."""

    row_type: str
    """"data" | "total" | "section_heading" | "column_header"."""

    concept_ref: Optional[str]
    """XBRL concept QName from ix:name attribute; None for pure-HTML NSE files."""

    context_ref: Optional[str]
    """XBRL contextRef from ix:contextRef; None for pure-HTML NSE files."""

    unit_ref: Optional[str]
    """XBRL unitRef from ix:unitRef; None for pure-HTML NSE files."""

    decimals: Optional[str]
    """XBRL decimals attribute; None for pure-HTML NSE files."""

    scale: Optional[str]
    """XBRL scale attribute; None for pure-HTML NSE files."""


@dataclass(frozen=True, slots=True)
class IXBRLExtractionWarning:
    """Non-fatal issue encountered during extraction."""

    code: str
    """Short machine-readable code, e.g. "NO_ITEMS_EXTRACTED"."""

    message: str
    """Human-readable description."""

    context: Optional[str] = None
    """Additional context (file path, row label, table index, etc.)."""


@dataclass(frozen=True, slots=True)
class IXBRLExtractionResult:
    """Complete extraction result for one iXBRL HTML file."""

    source_path: Optional[str]
    """Absolute path string; None if extracted from in-memory bytes or str."""

    items: tuple[PresentationLineItem, ...]
    """All items in strict document order."""

    warnings: tuple[IXBRLExtractionWarning, ...]
    """Non-fatal issues; empty tuple if extraction was clean."""

    column_headers: tuple[str, ...]
    """Unique column headers in first-seen order, e.g. ("Q4 FY2026", "FY2026")."""

    sections: tuple[str, ...]
    """Unique statement-section names in first-seen order."""


# ===========================================================================
# Internal parser helpers
# ===========================================================================


class _CellInfo:
    """Mutable accumulator for one <td>/<th> element."""

    __slots__ = (
        "text_parts",
        "classes",
        "colspan",
        "is_th",
        "ix_name",
        "ix_context",
        "ix_unit",
        "ix_decimals",
        "ix_scale",
    )

    def __init__(self, classes: str, colspan: int, is_th: bool) -> None:
        self.text_parts: list[str] = []
        self.classes: str = classes
        self.colspan: int = colspan
        self.is_th: bool = is_th
        # inline XBRL attributes (filled when ix:* tag is encountered inside cell)
        self.ix_name: Optional[str] = None
        self.ix_context: Optional[str] = None
        self.ix_unit: Optional[str] = None
        self.ix_decimals: Optional[str] = None
        self.ix_scale: Optional[str] = None

    @property
    def text(self) -> str:
        """Whitespace-normalised cell text (joins all text fragments)."""
        return " ".join("".join(self.text_parts).split())


class _RowInfo:
    """Mutable accumulator for one <tr> element."""

    __slots__ = ("cells", "classes")

    def __init__(self, classes: str) -> None:
        self.cells: list[_CellInfo] = []
        self.classes: str = classes


# ===========================================================================
# State-machine HTML parser
# ===========================================================================


class _NSEHTMLParser(HTMLParser):
    """State-machine HTML parser for NSE financial result tables.

    Handles:
    - h1-h6 headings (outside tables) → statement section names.
    - <table> → groups of rows; nested tables are ignored.
    - <tr class="subtitle_bg"> → within-table subsection headings.
    - <tr> with <th> elements → column header rows.
    - Other <tr> → data rows emitting PresentationLineItem objects.
    - ix:nonFraction / ix:nonNumeric attributes → XBRL provenance capture.
    """

    def __init__(self) -> None:
        super().__init__()

        # Heading state (only meaningful outside tables)
        self._in_heading: bool = False
        self._heading_parts: list[str] = []

        # Table nesting depth (we only process the outermost table)
        self._table_depth: int = 0

        # Row / cell state (valid only when _table_depth == 1)
        self._in_row: bool = False
        self._current_row: Optional[_RowInfo] = None
        self._in_cell: bool = False
        self._current_cell: Optional[_CellInfo] = None

        # Inline XBRL element nesting depth
        self._ix_depth: int = 0

        # Current section / subsection text
        self._current_section: str = "General"
        self._current_subsection: Optional[str] = None

        # Column headers accumulated from the last header row in this table
        self._column_headers: list[str] = []
        # Row counter within the current table (used to detect header rows)
        self._table_row_index: int = 0

        # Output accumulators
        self._items: list[PresentationLineItem] = []
        self._warnings: list[IXBRLExtractionWarning] = []
        self._all_sections: list[str] = []       # ordered, no duplicates
        self._all_col_headers: list[str] = []    # ordered, no duplicates
        self._order_counter: int = 0

    # ------------------------------------------------------------------
    # Public result accessor
    # ------------------------------------------------------------------

    def build_result(self, source_path: Optional[str]) -> IXBRLExtractionResult:
        """Return the extraction result after feed() and close() have been called."""
        return IXBRLExtractionResult(
            source_path=source_path,
            items=tuple(self._items),
            warnings=tuple(self._warnings),
            column_headers=tuple(self._all_col_headers),
            sections=tuple(self._all_sections),
        )

    # ------------------------------------------------------------------
    # HTMLParser overrides
    # ------------------------------------------------------------------

    def handle_starttag(
        self, tag: str, attrs: list[tuple[str, Optional[str]]]
    ) -> None:
        attr_dict: dict[str, str] = {k.lower(): (v or "") for k, v in attrs}
        tag_lower = tag.lower()

        # Strip namespace prefix (e.g. "ix:nonFraction" → prefix="ix", local="nonfraction")
        if ":" in tag_lower:
            prefix, local = tag_lower.split(":", 1)
        else:
            prefix, local = "", tag_lower

        # ── Headings (only meaningful when not inside a table) ─────────
        if local in _HEADING_TAGS and self._table_depth == 0:
            self._in_heading = True
            self._heading_parts = []
            return

        # ── Inline XBRL fact elements (ix:nonFraction / ix:nonNumeric) ─
        if prefix in ("ix", "i") and local in _IX_FACT_LOCALS:
            self._ix_depth += 1
            if (
                self._ix_depth == 1
                and self._in_cell
                and self._current_cell is not None
            ):
                # Capture XBRL attributes onto the enclosing cell
                cell = self._current_cell
                cell.ix_name = attr_dict.get("name") or None
                # HTML parsers lower-case attribute names
                cell.ix_context = attr_dict.get("contextref") or None
                cell.ix_unit = attr_dict.get("unitref") or None
                cell.ix_decimals = attr_dict.get("decimals") or None
                cell.ix_scale = attr_dict.get("scale") or None
            return

        # ── <table> ────────────────────────────────────────────────────
        if local == "table":
            if self._table_depth == 0:
                self._on_enter_table()
            self._table_depth += 1
            return

        # ── <tr> (top-level table only) ────────────────────────────────
        if local == "tr" and self._table_depth == 1:
            self._current_row = _RowInfo(classes=attr_dict.get("class", ""))
            self._in_row = True
            return

        # ── <td> / <th> (top-level table only) ────────────────────────
        if local in ("td", "th") and self._in_row and self._table_depth == 1:
            try:
                colspan = int(attr_dict.get("colspan", "1"))
            except ValueError:
                colspan = 1
            self._current_cell = _CellInfo(
                classes=attr_dict.get("class", ""),
                colspan=colspan,
                is_th=(local == "th"),
            )
            self._in_cell = True
            return

    def handle_endtag(self, tag: str) -> None:
        tag_lower = tag.lower()
        if ":" in tag_lower:
            prefix, local = tag_lower.split(":", 1)
        else:
            prefix, local = "", tag_lower

        # ── End heading ────────────────────────────────────────────────
        if local in _HEADING_TAGS and self._in_heading:
            text = " ".join("".join(self._heading_parts).split())
            if text:
                self._current_section = text
                self._current_subsection = None
                if text not in self._all_sections:
                    self._all_sections.append(text)
            self._in_heading = False
            self._heading_parts = []
            return

        # ── End ix:* ───────────────────────────────────────────────────
        if prefix in ("ix", "i") and local in _IX_FACT_LOCALS:
            if self._ix_depth > 0:
                self._ix_depth -= 1
            return

        # ── End table ──────────────────────────────────────────────────
        if local == "table":
            self._table_depth = max(0, self._table_depth - 1)
            if self._table_depth == 0:
                self._on_exit_table()
            return

        # ── End row ────────────────────────────────────────────────────
        if local == "tr" and self._in_row and self._table_depth == 1:
            self._process_row(self._current_row)
            self._current_row = None
            self._in_row = False
            self._in_cell = False
            self._current_cell = None
            return

        # ── End cell ───────────────────────────────────────────────────
        if local in ("td", "th") and self._in_cell and self._table_depth == 1:
            if self._current_row is not None and self._current_cell is not None:
                self._current_row.cells.append(self._current_cell)
            self._current_cell = None
            self._in_cell = False
            return

    def handle_data(self, data: str) -> None:
        if self._in_heading:
            self._heading_parts.append(data)
        elif self._in_cell and self._current_cell is not None:
            self._current_cell.text_parts.append(data)

    def handle_entityref(self, name: str) -> None:
        """Map common named HTML entities to their characters."""
        _ENTITIES: dict[str, str] = {
            "amp": "&", "lt": "<", "gt": ">",
            "nbsp": " ", "quot": '"', "apos": "'",
        }
        char = _ENTITIES.get(name.lower(), "")
        if self._in_heading:
            self._heading_parts.append(char)
        elif self._in_cell and self._current_cell is not None:
            self._current_cell.text_parts.append(char)

    def handle_charref(self, name: str) -> None:
        """Convert numeric character references (&#39; / &#x27;) to chars."""
        try:
            char = chr(int(name, 16) if name.startswith(("x", "X")) else int(name))
        except (ValueError, OverflowError):
            char = ""
        if self._in_heading:
            self._heading_parts.append(char)
        elif self._in_cell and self._current_cell is not None:
            self._current_cell.text_parts.append(char)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _on_enter_table(self) -> None:
        """Called when we enter a top-level table."""
        self._column_headers = []
        self._table_row_index = 0

    def _on_exit_table(self) -> None:
        """Called when we exit a top-level table."""
        self._column_headers = []
        self._table_row_index = 0

    def _row_class_set(self, row: _RowInfo) -> frozenset[str]:
        return frozenset(row.classes.lower().split())

    def _is_section_heading_row(self, row: _RowInfo) -> bool:
        """True if the row represents a within-table subsection heading."""
        if self._row_class_set(row) & _SECTION_ROW_CLASSES:
            return True
        # A single cell with colspan > 1 (spanning most/all columns) with
        # no value cells is typically a section heading.
        if len(row.cells) == 1 and row.cells[0].colspan > 1:
            return True
        return False

    def _is_column_header_row(self, row: _RowInfo) -> bool:
        """True if the row contains <th> elements (column headers)."""
        return any(c.is_th for c in row.cells)

    def _is_total_row(self, row: _RowInfo) -> bool:
        return bool(self._row_class_set(row) & _TOTAL_ROW_CLASSES)

    def _process_row(self, row: Optional[_RowInfo]) -> None:
        """Classify a completed row and emit PresentationLineItems."""
        if row is None or not row.cells:
            return

        self._table_row_index += 1

        # ── Column header row ──────────────────────────────────────────
        if self._is_column_header_row(row):
            # cells[0] is usually "Particulars" or "Line item"; cells[1:] = column headers
            self._column_headers = []
            for cell in row.cells[1:]:
                header = cell.text
                if header:
                    self._column_headers.append(header)
                    if header not in self._all_col_headers:
                        self._all_col_headers.append(header)
            # Emit column_header items so document order is preserved
            for col_idx, cell in enumerate(row.cells[1:]):
                if not cell.text:
                    continue
                self._items.append(PresentationLineItem(
                    statement_section=self._current_section,
                    subsection=self._current_subsection,
                    label=row.cells[0].text if row.cells else "",
                    order=self._order_counter,
                    column_index=col_idx,
                    column_header=cell.text or None,
                    displayed_value=cell.text or None,
                    row_type="column_header",
                    concept_ref=None,
                    context_ref=None,
                    unit_ref=None,
                    decimals=None,
                    scale=None,
                ))
                self._order_counter += 1
            return

        # ── Section heading row ────────────────────────────────────────
        if self._is_section_heading_row(row):
            heading_text = " ".join(c.text for c in row.cells).strip()
            if heading_text:
                self._current_subsection = heading_text
                self._items.append(PresentationLineItem(
                    statement_section=self._current_section,
                    subsection=None,   # this row IS the subsection marker
                    label=heading_text,
                    order=self._order_counter,
                    column_index=0,
                    column_header=None,
                    displayed_value=None,
                    row_type="section_heading",
                    concept_ref=None,
                    context_ref=None,
                    unit_ref=None,
                    decimals=None,
                    scale=None,
                ))
                self._order_counter += 1
            return

        # ── Data / total row ───────────────────────────────────────────
        label_text = row.cells[0].text if row.cells else ""
        if not label_text:
            return  # blank label rows are silently skipped

        row_type = "total" if self._is_total_row(row) else "data"
        value_cells = row.cells[1:]

        if not value_cells:
            # Row has a label but no value columns
            self._items.append(PresentationLineItem(
                statement_section=self._current_section,
                subsection=self._current_subsection,
                label=label_text,
                order=self._order_counter,
                column_index=0,
                column_header=(
                    self._column_headers[0] if self._column_headers else None
                ),
                displayed_value=None,
                row_type=row_type,
                concept_ref=None,
                context_ref=None,
                unit_ref=None,
                decimals=None,
                scale=None,
            ))
            self._order_counter += 1
            return

        # One PresentationLineItem per value column
        for col_idx, cell in enumerate(value_cells):
            col_header = (
                self._column_headers[col_idx]
                if col_idx < len(self._column_headers)
                else None
            )
            raw_text = cell.text.strip()
            displayed = raw_text if raw_text else None
            self._items.append(PresentationLineItem(
                statement_section=self._current_section,
                subsection=self._current_subsection,
                label=label_text,
                order=self._order_counter,
                column_index=col_idx,
                column_header=col_header,
                displayed_value=displayed,
                row_type=row_type,
                concept_ref=cell.ix_name,
                context_ref=cell.ix_context,
                unit_ref=cell.ix_unit,
                decimals=cell.ix_decimals,
                scale=cell.ix_scale,
            ))
            self._order_counter += 1


# ===========================================================================
# Public API
# ===========================================================================


def extract_presentation(
    html_source: "str | Path | bytes",
    source_label: Optional[str] = None,
) -> IXBRLExtractionResult:
    """Extract presentation rows from an NSE iXBRL HTML file.

    Args:
        html_source:
            - A :class:`pathlib.Path` to an HTML file.
            - Raw ``bytes`` (decoded as UTF-8 with replacement).
            - A ``str`` containing HTML text.
        source_label:
            Human-readable identifier used in warning messages (defaults to
            the file path when ``html_source`` is a ``Path``).

    Returns:
        :class:`IXBRLExtractionResult` with all items and any non-fatal
        warnings.  This function never raises; parse errors are collected
        as warnings and partial results are returned.

    Notes:
        - Displayed values are preserved exactly as raw strings.  No numeric
          interpretation is performed; no ``float`` is used anywhere.
        - For NSE pure-HTML filings (no ``ix:*`` attributes), ``concept_ref``
          and ``context_ref`` are ``None`` on every item.
        - For inline-XBRL filings, attributes are captured verbatim.
    """
    warnings: list[IXBRLExtractionWarning] = []
    source_path: Optional[str] = None

    # ── Resolve input to a text string ──────────────────────────────────
    if isinstance(html_source, Path):
        source_path = str(html_source.resolve())
        source_label = source_label or source_path
        try:
            html_text: str = html_source.read_text(encoding="utf-8", errors="replace")
        except OSError as exc:
            warnings.append(IXBRLExtractionWarning(
                code="FILE_READ_ERROR",
                message=f"Cannot read HTML file: {exc}",
                context=source_path,
            ))
            return IXBRLExtractionResult(
                source_path=source_path,
                items=(),
                warnings=tuple(warnings),
                column_headers=(),
                sections=(),
            )
    elif isinstance(html_source, (bytes, bytearray)):
        html_text = html_source.decode("utf-8", errors="replace")
    else:
        html_text = str(html_source)

    if not html_text.strip():
        warnings.append(IXBRLExtractionWarning(
            code="EMPTY_HTML",
            message="HTML content is empty or whitespace-only.",
            context=source_label,
        ))
        return IXBRLExtractionResult(
            source_path=source_path,
            items=(),
            warnings=tuple(warnings),
            column_headers=(),
            sections=(),
        )

    # ── Parse ────────────────────────────────────────────────────────────
    parser = _NSEHTMLParser()
    try:
        parser.feed(html_text)
        parser.close()
    except Exception as exc:  # noqa: BLE001  (bare-except intentional: catch all parser errors)
        warnings.append(IXBRLExtractionWarning(
            code="HTML_PARSE_ERROR",
            message=f"HTML parser raised an exception: {exc}",
            context=source_label,
        ))
        # Fall through with whatever partial data the parser accumulated.

    result = parser.build_result(source_path)

    combined_warnings: list[IXBRLExtractionWarning] = list(warnings) + list(result.warnings)

    if not result.items:
        combined_warnings.append(IXBRLExtractionWarning(
            code="NO_ITEMS_EXTRACTED",
            message=(
                "No presentation items were extracted from the HTML.  "
                "The file may not contain recognisable financial tables, "
                "or all tables may be nested / empty."
            ),
            context=source_label,
        ))

    logger.debug(
        "extract_presentation: source=%r items=%d sections=%s col_headers=%s warnings=%d",
        source_path or source_label,
        len(result.items),
        result.sections,
        result.column_headers,
        len(combined_warnings),
    )

    return IXBRLExtractionResult(
        source_path=result.source_path,
        items=result.items,
        warnings=tuple(combined_warnings),
        column_headers=result.column_headers,
        sections=result.sections,
    )


def download_ixbrl(
    url: str,
    target_path: "str | Path",
    timeout: int = 60,
    user_agent: str = "NSE-XBRL-Parser/1.0 (iXBRL downloader)",
) -> Path:
    """Download an iXBRL HTML file from *url* and save it to *target_path*.

    Uses ``urllib.request`` from the standard library (no third-party HTTP
    dependency).

    Args:
        url:
            iXBRL HTML URL from :attr:`nse.models.FilingResult.ixbrl_url`.
        target_path:
            Local destination file path.  Parent directories are created
            automatically.
        timeout:
            HTTP read timeout in seconds.
        user_agent:
            ``User-Agent`` header value sent with the request.

    Returns:
        Resolved :class:`~pathlib.Path` to the saved HTML file.

    Raises:
        OSError: Wraps ``urllib.error.URLError`` and file-write failures.
    """
    target = Path(target_path)
    target.parent.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(url, headers={"User-Agent": user_agent})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            content: bytes = resp.read()
    except urllib.error.URLError as exc:
        raise OSError(
            f"Failed to download iXBRL HTML from {url!r}: {exc}"
        ) from exc

    target.write_bytes(content)
    logger.info(
        "Downloaded iXBRL HTML: url=%r → path=%s (%d bytes)",
        url,
        target,
        len(content),
    )
    return target.resolve()

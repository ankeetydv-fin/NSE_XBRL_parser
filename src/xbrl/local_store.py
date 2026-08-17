"""Local Storage Module for XBRL Panels and Evidence.

Uses SQLite for queryable storage of filings, facts, observations, and panels.
All numeric values stored as TEXT (string-encoded Decimal), never float.
"""

from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path
from typing import Any, Iterator, Optional

from .evidence import FinancialFactEvidence, FilingMetadata
from .historical import HistoricalFilingSnapshot, Observation, ObservationStatus
from .models import RawFact
from .statement_assembly import StatementLineItem, StatementPanel


@dataclass(frozen=True, slots=True)
class StoredObservation:
    """Observation retrieved from storage with provenance."""
    symbol: str
    financial_year: int
    line_item_key: str
    label: str
    source_concept_qname: str
    raw_value: Optional[str]
    value: Optional[Decimal]
    display_value: Optional[str]
    unit: Optional[str]
    status: ObservationStatus
    evidence_id: Optional[str]
    xbrl_sha256: Optional[str]
    filing_id: Optional[str]
    period_class: Optional[str]
    dimensions: Optional[str]  # JSON-encoded
    source_ordinal: Optional[int]


class LocalStore:
    """SQLite-backed storage for XBRL filings, facts, observations, and panels."""

    SCHEMA = """
    -- Filings table: one row per filing (company + year + basis + audit)
    CREATE TABLE IF NOT EXISTS filings (
        filing_id TEXT PRIMARY KEY,
        symbol TEXT NOT NULL,
        company_name TEXT NOT NULL,
        period_end TEXT NOT NULL,  -- ISO date
        financial_year INTEGER NOT NULL,
        basis TEXT NOT NULL,
        audit_status TEXT NOT NULL,
        submission_type TEXT,
        xbrl_url TEXT,
        xbrl_sha256 TEXT,
        source_xml_path TEXT,
        created_at TEXT DEFAULT (datetime('now'))
    );

    -- Facts table: raw XBRL facts from evidence layer
    CREATE TABLE IF NOT EXISTS facts (
        fact_id TEXT PRIMARY KEY,
        filing_id TEXT NOT NULL REFERENCES filings(filing_id),
        evidence_id TEXT NOT NULL,
        source_ordinal INTEGER NOT NULL,
        financial_year INTEGER NOT NULL,
        qname TEXT NOT NULL,
        namespace_uri TEXT NOT NULL,
        local_name TEXT NOT NULL,
        raw_value TEXT,
        interpreted_value TEXT,  -- str(Decimal), never float
        decimals TEXT,
        scale TEXT,
        nil INTEGER NOT NULL DEFAULT 0,
        value_type TEXT NOT NULL,
        context_ref TEXT,
        context_fingerprint TEXT,
        period_type TEXT,
        period_class TEXT,
        start_date TEXT,
        end_date TEXT,
        instant TEXT,
        entity_scheme TEXT,
        entity_identifier TEXT,
        unit_ref TEXT,
        unit_fingerprint TEXT,
        unit_measures TEXT,  -- JSON array
        unit_numerator TEXT,  -- JSON array
        unit_denominator TEXT,  -- JSON array
        unit_is_divide INTEGER NOT NULL DEFAULT 0,
        symbol TEXT NOT NULL,
        company_name TEXT NOT NULL,
        period_end TEXT NOT NULL,
        basis TEXT NOT NULL,
        audit_status TEXT NOT NULL,
        xbrl_url TEXT,
        source_xml_sha256 TEXT NOT NULL,
        source_xml_path TEXT NOT NULL,
        raw_fact_xml TEXT,
        raw_context_xml TEXT,
        raw_unit_xml TEXT,
        dimensions TEXT,  -- JSON array
        created_at TEXT DEFAULT (datetime('now'))
    );

    -- Observations table: panel cells (line_item x financial_year)
    CREATE TABLE IF NOT EXISTS observations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT NOT NULL,
        financial_year INTEGER NOT NULL,
        line_item_key TEXT NOT NULL,
        label TEXT,
        source_concept_qname TEXT,
        raw_value TEXT,
        value TEXT,  -- str(Decimal), never float
        display_value TEXT,
        unit TEXT,
        status TEXT NOT NULL,
        evidence_id TEXT,
        xbrl_sha256 TEXT,
        filing_id TEXT,
        period_class TEXT,
        dimensions TEXT,  -- JSON array
        source_ordinal INTEGER,
        identity_id TEXT,
        statement_section TEXT,
        created_at TEXT DEFAULT (datetime('now')),
        UNIQUE(symbol, financial_year, line_item_key)
    );

    -- Panels table: assembled statement panels metadata
    CREATE TABLE IF NOT EXISTS panels (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        symbol TEXT NOT NULL,
        basis TEXT NOT NULL,
        audit_status TEXT NOT NULL,
        statement_type TEXT NOT NULL,  -- 'P&L', 'Balance_Sheet', 'Cash_Flow'
        profile_path TEXT NOT NULL,
        period_class_filter TEXT,
        financial_years TEXT NOT NULL,  -- JSON array
        created_at TEXT DEFAULT (datetime('now')),
        UNIQUE(symbol, basis, audit_status, statement_type)
    );

    -- Indexes for common queries
    CREATE INDEX IF NOT EXISTS idx_facts_filing ON facts(filing_id);
    CREATE INDEX IF NOT EXISTS idx_facts_qname ON facts(qname);
    CREATE INDEX IF NOT EXISTS idx_obs_symbol_year ON observations(symbol, financial_year);
    CREATE INDEX IF NOT EXISTS idx_obs_line_item ON observations(line_item_key);
    CREATE INDEX IF NOT EXISTS idx_panels_symbol ON panels(symbol);
    """

    def __init__(self, db_path: str | Path = "data/xbrl_store.db"):
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_db()

    def _init_db(self) -> None:
        """Initialize database schema."""
        with self._conn() as conn:
            conn.executescript(self.SCHEMA)

    @contextmanager
    def _conn(self) -> Iterator[sqlite3.Connection]:
        """Get a database connection with row factory."""
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        conn.execute("PRAGMA foreign_keys = ON")
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            conn.close()

    # =========================================================================
    # Filing operations
    # =========================================================================

    def store_filing(self, metadata: FilingMetadata, snapshot: HistoricalFilingSnapshot) -> None:
        """Store filing metadata and snapshot info."""
        with self._conn() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO filings (
                    filing_id, symbol, company_name, period_end, financial_year,
                    basis, audit_status, submission_type, xbrl_url, xbrl_sha256,
                    source_xml_path
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                metadata.filing_id,
                metadata.symbol,
                metadata.company_name,
                metadata.period_end.isoformat(),
                snapshot.financial_year,
                metadata.basis,
                metadata.audit_status,
                snapshot.submission_type,
                metadata.xbrl_url,
                metadata.source_xml_sha256,
                metadata.source_xml_path,
            ))

    # =========================================================================
    # Fact/Evidence operations
    # =========================================================================

    def store_facts(self, evidence_rows: tuple[FinancialFactEvidence, ...], filing_metadata: FilingMetadata, financial_year: int) -> None:
        """Store all evidence facts for a filing."""
        with self._conn() as conn:
            for ev in evidence_rows:
                dims_json = json.dumps([
                    {
                        "dimension_qname": d.dimension_qname,
                        "member_kind": d.member_kind,
                        "member_qname": d.member_qname,
                        "member_value": d.member_value,
                        "raw_typed_value": d.raw_typed_value,
                        "container": d.container,
                        "axis_qname": d.axis_qname,
                    }
                    for d in ev.dimensions
                ], ensure_ascii=False)

                conn.execute("""
                    INSERT OR REPLACE INTO facts (
                        fact_id, filing_id, evidence_id, source_ordinal, financial_year,
                        qname, namespace_uri, local_name,
                        raw_value, interpreted_value, decimals, scale, nil, value_type,
                        context_ref, context_fingerprint,
                        period_type, period_class, start_date, end_date, instant,
                        entity_scheme, entity_identifier,
                        unit_ref, unit_fingerprint,
                        unit_measures, unit_numerator, unit_denominator, unit_is_divide,
                        symbol, company_name, period_end, basis, audit_status,
                        xbrl_url, source_xml_sha256, source_xml_path,
                        raw_fact_xml, raw_context_xml, raw_unit_xml,
                        dimensions
                    ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    ev.fact_id,
                    ev.filing_id,
                    ev.evidence_id,
                    ev.source_ordinal,
                    financial_year,
                    ev.qname,
                    ev.namespace_uri,
                    ev.local_name,
                    ev.raw_value,
                    str(ev.interpreted_value) if ev.interpreted_value is not None else None,
                    ev.decimals,
                    ev.scale,
                    1 if ev.nil else 0,
                    ev.value_type,
                    ev.context_ref,
                    ev.context_fingerprint,
                    ev.period_type,
                    ev.period_class,
                    ev.start_date.isoformat() if ev.start_date else None,
                    ev.end_date.isoformat() if ev.end_date else None,
                    ev.instant.isoformat() if ev.instant else None,
                    ev.entity_scheme,
                    ev.entity_identifier,
                    ev.unit_ref,
                    ev.unit_fingerprint,
                    json.dumps(list(ev.unit_measures), ensure_ascii=False),
                    json.dumps(list(ev.unit_numerator), ensure_ascii=False),
                    json.dumps(list(ev.unit_denominator), ensure_ascii=False),
                    1 if ev.unit_is_divide else 0,
                    ev.symbol,
                    ev.company_name,
                    ev.period_end.isoformat(),
                    ev.basis,
                    ev.audit_status,
                    ev.xbrl_url,
                    ev.source_xml_sha256,
                    ev.source_xml_path,
                    ev.raw_fact_xml,
                    ev.raw_context_xml,
                    ev.raw_unit_xml,
                    dims_json,
                ))

    # =========================================================================
    # Panel/Observation operations
    # =========================================================================

    def store_panel(self, panel: StatementPanel, filing_metadata: FilingMetadata | None = None) -> None:
        """Store a complete statement panel with all observations."""
        # Determine statement type from panel sections
        sections = set(panel.sections)
        if "Statement of Profit and Loss" in sections:
            statement_type = "P&L"
        elif "Balance Sheet" in sections:
            statement_type = "Balance_Sheet"
        elif "Cash Flow Statement" in sections:
            statement_type = "Cash_Flow"
        else:
            statement_type = "Unknown"

        # Store panel metadata
        with self._conn() as conn:
            conn.execute("""
                INSERT OR REPLACE INTO panels (
                    symbol, basis, audit_status, statement_type,
                    profile_path, period_class_filter, financial_years
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                panel.symbol,
                panel.basis,
                panel.audit_status,
                statement_type,
                "",  # profile_path not available from panel
                "",  # period_class_filter not available
                json.dumps(list(panel.years)),
            ))

            # Store each observation
            for li in panel.line_items:
                for fy in panel.years:
                    obs = li.observations.get(fy)
                    if obs is None:
                        continue

                    dims_json = json.dumps(
                        [list(d) for d in obs.dimensions] if obs.dimensions else [],
                        ensure_ascii=False
                    )

                    conn.execute("""
                        INSERT OR REPLACE INTO observations (
                            symbol, financial_year, line_item_key, label,
                            source_concept_qname, raw_value, value, display_value,
                            unit, status, evidence_id, xbrl_sha256, filing_id,
                            period_class, dimensions, source_ordinal, identity_id,
                            statement_section
                        ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                    """, (
                        panel.symbol,
                        fy,
                        li.source_concept_qname,
                        li.label or "",
                        obs.source_concept_qname or "",
                        obs.raw_value or "",
                        str(obs.value) if obs.value is not None else "",
                        obs.display_value or "",
                        obs.unit or "",
                        obs.status,
                        obs.evidence_id or "",
                        obs.xbrl_sha256 or "",
                        obs.filing_id or "",
                        obs.period_class or "",
                        dims_json,
                        obs.source_ordinal,
                        li.identity_id,
                        li.statement_section or "",
                    ))

    # =========================================================================
    # Query operations
    # =========================================================================

    def query_panel(
        self,
        symbol: str,
        year: int,
        line_item_key: str,
    ) -> Optional[StoredObservation]:
        """Query a single observation from the panel.

        Args:
            symbol: Company symbol (e.g., "TCS")
            year: Financial year (e.g., 2026)
            line_item_key: The line item key (e.g., "RevenueFromOperations")

        Returns:
            StoredObservation if found, None otherwise.
        """
        with self._conn() as conn:
            row = conn.execute("""
                SELECT * FROM observations
                WHERE symbol = ? AND financial_year = ? AND line_item_key = ?
            """, (symbol, year, line_item_key)).fetchone()

            if row is None:
                return None

            return self._row_to_observation(row)

    def query_panel_all(
        self,
        symbol: str,
        year: int,
        statement_type: Optional[str] = None,
    ) -> list[StoredObservation]:
        """Query all observations for a symbol/year, optionally filtered by statement type."""
        with self._conn() as conn:
            if statement_type:
                # Need to join with panels to filter by statement_type
                rows = conn.execute("""
                    SELECT o.* FROM observations o
                    JOIN panels p ON o.symbol = p.symbol
                    WHERE o.symbol = ? AND o.financial_year = ?
                    AND p.statement_type = ? AND p.basis = o.basis
                """, (symbol, year, statement_type)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM observations
                    WHERE symbol = ? AND financial_year = ?
                    ORDER BY identity_id
                """, (symbol, year)).fetchall()

            return [self._row_to_observation(row) for row in rows]

    def query_facts_by_qname(
        self,
        symbol: str,
        qname: str,
        year: Optional[int] = None,
    ) -> list[dict]:
        """Query raw facts by XBRL concept QName."""
        with self._conn() as conn:
            if year:
                rows = conn.execute("""
                    SELECT * FROM facts
                    WHERE symbol = ? AND qname = ? AND financial_year = ?
                    ORDER BY source_ordinal
                """, (symbol, qname, year)).fetchall()
            else:
                rows = conn.execute("""
                    SELECT * FROM facts
                    WHERE symbol = ? AND qname = ?
                    ORDER BY financial_year, source_ordinal
                """, (symbol, qname)).fetchall()

            return [dict(row) for row in rows]

    def query_filing(self, filing_id: str) -> Optional[dict]:
        """Get filing metadata by filing_id."""
        with self._conn() as conn:
            row = conn.execute("SELECT * FROM filings WHERE filing_id = ?", (filing_id,)).fetchone()
            return dict(row) if row else None

    def _row_to_observation(self, row: sqlite3.Row) -> StoredObservation:
        """Convert a database row to StoredObservation."""
        value = None
        if row["value"]:
            try:
                value = Decimal(row["value"])
            except Exception:
                value = None

        return StoredObservation(
            symbol=row["symbol"],
            financial_year=row["financial_year"],
            line_item_key=row["line_item_key"],
            label=row["label"] or "",
            source_concept_qname=row["source_concept_qname"] or "",
            raw_value=row["raw_value"] or None,
            value=value,
            display_value=row["display_value"] or None,
            unit=row["unit"] or None,
            status=row["status"],
            evidence_id=row["evidence_id"] or None,
            xbrl_sha256=row["xbrl_sha256"] or None,
            filing_id=row["filing_id"] or None,
            period_class=row["period_class"] or None,
            dimensions=row["dimensions"] or None,
            source_ordinal=row["source_ordinal"],
        )

    # =========================================================================
    # Bulk operations for TCS/LT/ITC
    # =========================================================================

    def store_all_tcs_panels(self) -> None:
        """Build and store all TCS panels (P&L, BS, CF) for FY2025/FY2026."""
        from .package_panels import _build_tcs_panels
        from .display_format import add_display_columns
        from .historical import build_year_snapshot
        from .evidence import FilingMetadata, build_evidence
        from .resolver import extract_and_resolve

        # Build snapshots
        snapshots = []
        for fy in [2025, 2026]:
            snapshot, warnings = build_year_snapshot(
                "TCS", "consolidated", "audited", fy,
                data_dir="data", verify_urls=False
            )
            if snapshot:
                snapshots.append(snapshot)

        if len(snapshots) < 2:
            raise RuntimeError("Could not build TCS snapshots")

        # Build panels
        pl_panel, bs_panel, cf_panel = _build_tcs_panels()

        # Add display columns
        pl_panel = add_display_columns(pl_panel)
        bs_panel = add_display_columns(bs_panel)
        cf_panel = add_display_columns(cf_panel)

        # Store each panel
        for panel in [pl_panel, bs_panel, cf_panel]:
            self.store_panel(panel)

        # Also store underlying facts/evidence
        for snapshot in snapshots:
            if snapshot.status == "OBSERVED":
                # Reconstruct FilingMetadata from snapshot
                metadata = FilingMetadata(
                    filing_id=snapshot.filing_id,
                    symbol=snapshot.symbol,
                    company_name=snapshot.company_name,
                    period_end=snapshot.period_end,
                    basis=snapshot.basis,
                    audit_status=snapshot.audit_status,
                    xbrl_url=snapshot.xbrl_url or "",
                    source_xml_sha256=snapshot.xbrl_sha256 or "",
                    source_xml_path="",
                )
                # Store filing first (for FK)
                self.store_filing(metadata, snapshot)
                self.store_facts(snapshot.evidence, metadata, snapshot.financial_year)


def open_store(db_path: str | Path = "data/xbrl_store.db") -> LocalStore:
    """Convenience function to open a LocalStore."""
    return LocalStore(db_path)


if __name__ == "__main__":
    store = open_store()
    print("Storing all TCS panels...")
    store.store_all_tcs_panels()
    print("Done.")
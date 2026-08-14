from __future__ import annotations
from dataclasses import dataclass, field, asdict
from datetime import date, datetime
from pathlib import Path
from typing import Any, Optional
import json


@dataclass
class FilingResult:
    """Structured result of a filing discovery."""
    symbol: str
    company_name: str
    isin: Optional[str]
    period_end: date
    basis: str
    audit_status: str
    submission_type: str
    filing_date: Optional[datetime]
    broadcast_date: Optional[datetime]
    creation_date: Optional[datetime]
    revised_date: Optional[datetime]
    revision_remark: Optional[str]
    seq_id: str
    xbrl_url: str
    xbrl_file_size: Optional[int]
    ixbrl_url: Optional[str]
    ixbrl_file_size: Optional[int]
    raw_record: dict[str, Any]
    source_api_url: str
    retrieved_at: datetime
    all_candidate_records: list[dict[str, Any]] = field(default_factory=list)
    xbrl_reference_present: bool = True
    xbrl_url_valid: bool = True
    xbrl_probe_status: Optional[int] = None
    xbrl_download_status: Optional[int] = None

    @property
    def selected_record(self) -> dict[str, Any]:
        """The selected raw NSE record (alias of raw_record)."""
        return self.raw_record

    def as_dict(self) -> dict[str, Any]:
        """Convert to dict with JSON-serializable values."""
        d = asdict(self)
        d.pop("selected_record", None)
        d["period_end"] = self.period_end.isoformat()
        if self.filing_date:
            d["filing_date"] = self.filing_date.isoformat()
        if self.broadcast_date:
            d["broadcast_date"] = self.broadcast_date.isoformat()
        if self.creation_date:
            d["creation_date"] = self.creation_date.isoformat()
        if self.revised_date:
            d["revised_date"] = self.revised_date.isoformat()
        d["retrieved_at"] = self.retrieved_at.isoformat()
        d["raw_record"] = json.loads(json.dumps(self.raw_record, default=str))
        d["selected_record"] = d["raw_record"]
        d["all_candidate_records"] = json.loads(
            json.dumps(self.all_candidate_records, default=str)
        )
        return d

    def to_cli_output(self) -> str:
        """Format for CLI display per spec §24."""
        lines = [
            f"Company: {self.company_name}",
            f"Symbol: {self.symbol}",
            f"Period End: {self.period_end.isoformat()}",
            f"Basis: {self.basis.capitalize()}",
            f"Audit: {self.audit_status.capitalize()}",
            f"Submission: {self.submission_type}",
            f"Seq ID: {self.seq_id}",
            f"XBRL: {self.xbrl_url}",
        ]
        if self.ixbrl_url:
            lines.append(f"iXBRL: {self.ixbrl_url}")
        return "\n".join(lines)


@dataclass
class XBRLDownloadResult:
    """Result of an XBRL file download with integrity metadata."""
    symbol: str
    period_end: date
    basis: str
    audit_status: str
    submission_type: str
    seq_id: str
    source_url: str
    retrieved_at: datetime
    http_status: int
    content_type: Optional[str]
    content_length: int
    sha256: str
    file_path: Path

    def as_dict(self) -> dict[str, Any]:
        """Convert to dict with JSON-serializable values."""
        return {
            "symbol": self.symbol,
            "period_end": self.period_end.isoformat(),
            "basis": self.basis,
            "audit_status": self.audit_status,
            "submission_type": self.submission_type,
            "seq_id": self.seq_id,
            "source_url": self.source_url,
            "retrieved_at": self.retrieved_at.isoformat(),
            "http_status": self.http_status,
            "content_type": self.content_type,
            "content_length": self.content_length,
            "sha256": self.sha256,
            "file_path": str(self.file_path),
        }
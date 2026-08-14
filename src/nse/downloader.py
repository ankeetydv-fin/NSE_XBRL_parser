from __future__ import annotations
import hashlib
import json
import logging
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional

from .client import NSEClient, build_client
from .errors import XBRLDownloadError, XBRLIntegrityError, NSEConnectionError, NSEHTTPError
from .models import FilingResult, XBRLDownloadResult

logger = logging.getLogger(__name__)

FILENAME = "filing.xml"
METADATA_FILENAME = "metadata.json"
CHUNK_SIZE = 64 * 1024


def _compute_sha256(path: Path) -> str:
    """Compute SHA-256 of a file."""
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(CHUNK_SIZE), b""):
            h.update(chunk)
    return h.hexdigest()


def download_xbrl(
    filing: FilingResult,
    data_dir: Path | str,
    client: Optional[NSEClient] = None,
) -> XBRLDownloadResult:
    """
    Download the XBRL file referenced by a FilingResult and preserve it
    byte-for-byte with SHA-256 provenance metadata.

    Integrity model:
      - The download is streamed to a temporary .part file.
      - SHA-256 is computed on the temp file.
      - If a previous download exists (metadata.json and/or filing.xml),
        the new hash MUST match; a mismatch raises XBRLIntegrityError
        (source mutation detected).
      - On match, the existing file is kept untouched and metadata is
        refreshed. On first download, the temp file is atomically renamed
        to filing.xml.

    Args:
        filing: A validated FilingResult from Phase 1 discovery.
        data_dir: Base data directory (e.g., "data").
        client: Optional NSEClient (created if not provided).

    Returns:
        XBRLDownloadResult with full provenance metadata.

    Raises:
        XBRLDownloadError: download failed (network, timeout, non-200).
        XBRLIntegrityError: SHA-256 mismatch with previous download.
    """
    if client is None:
        client = build_client()

    target_dir = (
        Path(data_dir)
        / "raw"
        / "nse"
        / "xbrl"
        / filing.symbol.upper()
        / filing.period_end.isoformat()
        / filing.basis
        / filing.audit_status
        / filing.submission_type
    )
    target_dir.mkdir(parents=True, exist_ok=True)

    file_path = target_dir / FILENAME
    metadata_path = target_dir / METADATA_FILENAME
    part_path = target_dir / f"{FILENAME}.part"
    metadata_part_path = target_dir / f"{METADATA_FILENAME}.part"

    try:
        resp = client.download_file(filing.xbrl_url)
    except NSEConnectionError as e:
        raise XBRLDownloadError(
            f"Network failure while downloading XBRL for {filing.symbol}: {e}",
            url=filing.xbrl_url,
        ) from e
    except NSEHTTPError as e:
        raise XBRLDownloadError(
            f"HTTP {e.status_code} while downloading XBRL for {filing.symbol}",
            http_status=e.status_code,
            url=filing.xbrl_url,
        ) from e

    http_status = resp.status_code
    content_type = resp.headers.get("Content-Type")

    sha256 = ""
    content_length = 0
    try:
        h = hashlib.sha256()
        with open(part_path, "wb") as f:
            for chunk in resp.iter_content(chunk_size=CHUNK_SIZE):
                if not chunk:
                    continue
                f.write(chunk)
                h.update(chunk)
                content_length += len(chunk)
        sha256 = h.hexdigest()
        logger.info(
            f"Downloaded XBRL for {filing.symbol} seq_id={filing.seq_id} "
            f"http_status={http_status} content_type={content_type} "
            f"content_length={content_length} sha256={sha256}"
        )
    finally:
        resp.close()

    previous_sha256 = None
    metadata_exists = metadata_path.exists()
    file_exists = file_path.exists()

    if metadata_exists:
        try:
            with open(metadata_path, encoding="utf-8") as f:
                prev_meta = json.load(f)
            previous_sha256 = prev_meta.get("sha256")
        except (json.JSONDecodeError, OSError) as e:
            raise XBRLIntegrityError(
                f"Corrupt or unreadable metadata.json at {metadata_path}",
                expected_sha256="<unreadable>",
                actual_sha256=sha256,
                file_path=str(metadata_path),
            ) from e

    if file_exists and not metadata_exists:
        previous_sha256 = _compute_sha256(file_path)

    if metadata_exists and not file_exists:
        raise XBRLIntegrityError(
            f"Inconsistent state: metadata.json exists but {FILENAME} is missing at {target_dir}",
            expected_sha256=previous_sha256 or "<missing>",
            actual_sha256=sha256,
            file_path=str(file_path),
        )

    if previous_sha256 is not None:
        if sha256 != previous_sha256:
            part_path.unlink(missing_ok=True)
            raise XBRLIntegrityError(
                f"SHA-256 mismatch for {filing.symbol} {filing.period_end.isoformat()} "
                f"seq_id={filing.seq_id}: source mutation detected "
                f"(expected {previous_sha256}, got {sha256})",
                expected_sha256=previous_sha256,
                actual_sha256=sha256,
                file_path=str(file_path),
            )
        logger.info(
            f"XBRL unchanged for {filing.symbol} seq_id={filing.seq_id} "
            f"sha256={sha256}; keeping existing file"
        )
        part_path.unlink(missing_ok=True)
    else:
        part_path.replace(file_path)
        logger.info(f"Saved XBRL file to {file_path}")

    retrieved_at = datetime.now(timezone.utc).replace(tzinfo=None)

    metadata = {
        "symbol": filing.symbol,
        "period_end": filing.period_end.isoformat(),
        "basis": filing.basis,
        "audit_status": filing.audit_status,
        "submission_type": filing.submission_type,
        "seq_id": filing.seq_id,
        "source_url": filing.xbrl_url,
        "retrieved_at": retrieved_at.isoformat(),
        "http_status": http_status,
        "content_type": content_type,
        "content_length": content_length,
        "sha256": sha256,
    }

    with open(metadata_part_path, "w", encoding="utf-8") as f:
        json.dump(metadata, f, indent=2, sort_keys=True)
    metadata_part_path.replace(metadata_path)

    filing.xbrl_download_status = http_status

    return XBRLDownloadResult(
        symbol=filing.symbol,
        period_end=filing.period_end,
        basis=filing.basis,
        audit_status=filing.audit_status,
        submission_type=filing.submission_type,
        seq_id=filing.seq_id,
        source_url=filing.xbrl_url,
        retrieved_at=retrieved_at,
        http_status=http_status,
        content_type=content_type,
        content_length=content_length,
        sha256=sha256,
        file_path=file_path,
    )
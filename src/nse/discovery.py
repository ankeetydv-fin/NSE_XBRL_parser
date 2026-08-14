from __future__ import annotations
import argparse
import logging
from datetime import date, datetime, timezone
from typing import Any, Optional

from .client import NSEClient, build_client
from .errors import (
    FilingNotFoundError,
    FilingSelectionAmbiguityError,
    InvalidFilingMetadataError,
    InvalidXBRLReferenceError,
)
from .models import FilingResult
from .normalization import (
    format_nse_date,
    is_valid_xbrl_url,
    is_xbrl_reference_present,
    normalize_audit,
    normalize_basis,
    parse_file_size,
    parse_nse_date,
    parse_nse_timestamp,
)
from .revision import select_latest_submission

logger = logging.getLogger(__name__)


def find_filing(
    symbol: str,
    period_end: date | str,
    basis: str,
    audit_status: str,
    issuer: Optional[str] = None,
    client: Optional[NSEClient] = None,
    verify_urls: bool = True,
) -> FilingResult:
    """
    Find the correct NSE Integrated Filing – Financials filing.
    
    Args:
        symbol: NSE symbol (e.g., "TCS")
        period_end: Period end date (date object or ISO string "YYYY-MM-DD")
        basis: "consolidated" or "standalone" (case-insensitive)
        audit_status: "audited" or "unaudited" (case-insensitive)
        issuer: Optional issuer name
        client: Optional NSEClient instance (created if not provided)
        verify_urls: Whether to perform HEAD probe on XBRL URL
    
    Returns:
        FilingResult with complete metadata
    
    Raises:
        FilingNotFoundError: no matching filing
        FilingSelectionAmbiguityError: ambiguous match
        InvalidFilingMetadataError: invalid record metadata
        InvalidXBRLReferenceError: missing/invalid XBRL URL
        NSEConnectionError, NSEHTTPError, NSEAPIError: API errors
    """
    if isinstance(period_end, str):
        period_end = date.fromisoformat(period_end)

    norm_basis = normalize_basis(basis)
    if norm_basis is None:
        raise InvalidFilingMetadataError(f"Unknown basis: {basis}")

    norm_audit = normalize_audit(audit_status)
    if norm_audit is None:
        raise InvalidFilingMetadataError(f"Unknown audit status: {audit_status}")

    if client is None:
        client = build_client()

    logger.info(
        f"symbol={symbol} period_end={period_end.isoformat()} basis={norm_basis} "
        f"audit={norm_audit} issuer={issuer}"
    )

    records, source_api_url = client.fetch_all(symbol, period_end, issuer)
    logger.info(f"candidate_count={len(records)}")

    filtered = []
    for rec in records:
        try:
            rec_qe = parse_nse_date(rec.get("qe_Date", ""))
        except ValueError:
            logger.warning(f"Skipping record with invalid qe_Date: {rec.get('seq_Id')}")
            continue

        if rec_qe != period_end:
            continue

        rec_audit = normalize_audit(rec.get("audited"))
        if rec_audit != norm_audit:
            continue

        rec_basis = normalize_basis(rec.get("consolidated"))
        if rec_basis != norm_basis:
            continue

        rec_symbol = rec.get("symbol", "").strip().upper()
        if rec_symbol != symbol.strip().upper():
            raise InvalidFilingMetadataError(
                f"Record symbol mismatch: got {rec_symbol}, expected {symbol}",
                record=rec,
            )

        filtered.append(rec)

    logger.info(f"filtered_count={len(filtered)}")

    if not filtered:
        raise FilingNotFoundError(symbol, period_end.isoformat(), norm_basis, norm_audit)

    selection = select_latest_submission(filtered)
    selected = selection["selected_submission"]
    candidates = selection["candidate_submissions"]

    seq_id = selected.get("seq_Id")
    if not seq_id:
        raise InvalidFilingMetadataError("Selected record missing seq_Id", record=selected)

    xbrl_url = selected.get("xbrl")
    xbrl_reference_present = is_xbrl_reference_present(xbrl_url)
    xbrl_url_valid = is_valid_xbrl_url(xbrl_url)
    if not xbrl_url_valid:
        raise InvalidXBRLReferenceError(
            f"Invalid or missing XBRL URL: {xbrl_url}",
            record=selected,
        )

    xbrl_probe_status = None
    if verify_urls:
        xbrl_probe_status = client.head_probe(xbrl_url)
        logger.info(f"xbrl_probe_status={xbrl_probe_status}")

    company_name = selected.get("cmName") or selected.get("smName") or ""

    filing_date = parse_nse_timestamp(selected.get("creation_Date"))
    if filing_date is None:
        filing_date = parse_nse_timestamp(selected.get("broadcast_Date"))

    result = FilingResult(
        symbol=symbol.upper(),
        company_name=company_name,
        isin=None,
        period_end=period_end,
        basis=norm_basis,
        audit_status=norm_audit,
        submission_type=selected.get("type_Sub", ""),
        filing_date=filing_date,
        broadcast_date=parse_nse_timestamp(selected.get("broadcast_Date")),
        creation_date=parse_nse_timestamp(selected.get("creation_Date")),
        revised_date=parse_nse_timestamp(selected.get("revised_Date")),
        revision_remark=selected.get("revision_Remark"),
        seq_id=seq_id,
        xbrl_url=xbrl_url,
        xbrl_file_size=parse_file_size(selected.get("xbrlFileSize")),
        ixbrl_url=selected.get("ixbrl") if selected.get("ixbrl") and selected.get("ixbrl") != "-" else None,
        ixbrl_file_size=parse_file_size(selected.get("ixbrlFileSize")),
        raw_record=selected,
        source_api_url=source_api_url,
        retrieved_at=datetime.now(timezone.utc).replace(tzinfo=None),
        all_candidate_records=candidates,
        xbrl_reference_present=xbrl_reference_present,
        xbrl_url_valid=xbrl_url_valid,
        xbrl_probe_status=xbrl_probe_status,
    )

    logger.info(
        f"selected_seq_id={seq_id} submission_type={result.submission_type} "
        f"basis={result.basis} audit_status={result.audit_status} "
        f"xbrl_reference_present={xbrl_reference_present} xbrl_url_valid={xbrl_url_valid} "
        f"xbrl_probe_status={xbrl_probe_status}"
    )

    return result


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s %(levelname)s %(name)s %(message)s",
        datefmt="%H:%M:%S",
    )


def _cli() -> int:
    parser = argparse.ArgumentParser(
        description="NSE Integrated Filing – Financials discovery",
        formatter_class=argparse.ArgumentDefaultsHelpFormatter,
    )
    parser.add_argument("--symbol", required=True, help="NSE symbol (e.g., TCS)")
    parser.add_argument(
        "--period-end", required=True, help="Period end date (YYYY-MM-DD)"
    )
    parser.add_argument(
        "--basis",
        required=True,
        choices=["consolidated", "standalone"],
        help="Consolidation basis",
    )
    parser.add_argument(
        "--audit",
        required=True,
        choices=["audited", "unaudited"],
        help="Audit status",
    )
    parser.add_argument("--issuer", help="Issuer name (optional)")
    parser.add_argument(
        "--no-verify-urls",
        action="store_true",
        help="Skip HEAD probe on XBRL URL",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Verbose logging")

    args = parser.parse_args()
    _setup_logging(args.verbose)

    try:
        result = find_filing(
            symbol=args.symbol,
            period_end=args.period_end,
            basis=args.basis,
            audit_status=args.audit,
            issuer=args.issuer,
            verify_urls=not args.no_verify_urls,
        )
        print(result.to_cli_output())
        return 0
    except Exception as e:
        logger.error(f"Discovery failed: {e}")
        if args.verbose:
            import traceback
            traceback.print_exc()
        return 1


if __name__ == "__main__":
    raise SystemExit(_cli())
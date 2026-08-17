"""NSE XBRL parser command-line interface.

Commands (all output deterministic JSON, sorted keys):

- ``discover``  — find NSE Integrated Filing – Financials metadata
- ``download``  — discover the filing and download the XBRL instance
- ``assemble``  — build P&L / Balance Sheet / Cash Flow statement panels
- ``validate``  — assemble panels and run financial statement validation

Errors are printed to stderr and the process exits non-zero.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date, datetime
from decimal import Decimal
from typing import Any, Callable, Optional

PROFILE_FILES: dict[str, dict[str, str]] = {
    "TCS": {
        "pl": "docs/tcs_consolidated_pl_profile.json",
        "bs": "docs/tcs_consolidated_bs_profile.json",
        "cf": "docs/tcs_consolidated_cf_profile.json",
    },
    "LT": {
        "pl": "docs/lt_consolidated_pl_profile.json",
        "bs": "docs/lt_consolidated_bs_profile.json",
        "cf": "docs/lt_consolidated_cf_profile.json",
    },
    "ITC": {
        "pl": "docs/itc_consolidated_pl_profile.json",
        "bs": "docs/itc_consolidated_bs_profile.json",
        "cf": "docs/itc_consolidated_cf_profile.json",
    },
}


class _DecimalEncoder(json.JSONEncoder):
    def default(self, o: Any) -> Any:
        if isinstance(o, Decimal):
            return str(o)
        if isinstance(o, (date, datetime)):
            return o.isoformat()
        return super().default(o)


def _emit(payload: Any) -> None:
    print(json.dumps(payload, cls=_DecimalEncoder, indent=2, sort_keys=True, ensure_ascii=False))


def _parse_years(raw: str) -> list[int]:
    years = []
    for part in raw.split(","):
        part = part.strip()
        if not part:
            continue
        try:
            years.append(int(part))
        except ValueError:
            raise ValueError(f"Invalid year: {part!r} (expected YYYY, e.g. 2026 or 2025,2026)")
    if not years:
        raise ValueError("--years requires at least one year (e.g. 2026 or 2025,2026)")
    return sorted(set(years))


def _common_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--symbol", required=True, help="NSE symbol (e.g., TCS)")
    parser.add_argument("--period-end", required=True, help="Period end date (YYYY-MM-DD)")
    parser.add_argument("--basis", required=True, choices=["consolidated", "standalone"])
    parser.add_argument("--audit", required=True, choices=["audited", "unaudited"])


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="nse-xbrl",
        description="Primary-source NSE XBRL financial data extraction and statement panel assembly",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_discover = sub.add_parser("discover", help="Find NSE filing metadata")
    _common_args(p_discover)
    p_discover.add_argument("--issuer", help="Issuer name (optional)")
    p_discover.add_argument("--no-verify-urls", action="store_true", help="Skip HEAD probe on XBRL URL")

    p_download = sub.add_parser("download", help="Discover and download the XBRL filing")
    _common_args(p_download)
    p_download.add_argument("--issuer", help="Issuer name (optional)")
    p_download.add_argument("--no-verify-urls", action="store_true", help="Skip HEAD probe on XBRL URL")
    p_download.add_argument("--data-dir", default="data", help="Base data directory")

    p_assemble = sub.add_parser("assemble", help="Assemble statement panels (P&L, Balance Sheet, Cash Flow)")
    _common_args(p_assemble)
    p_assemble.add_argument("--years", default="2026", help="Comma-separated FY end years, e.g. 2025,2026")
    p_assemble.add_argument("--data-dir", default="data", help="Base data directory")

    p_validate = sub.add_parser("validate", help="Assemble panels and run statement validation")
    _common_args(p_validate)
    p_validate.add_argument("--years", default="2026", help="Comma-separated FY end years, e.g. 2025,2026")
    p_validate.add_argument("--data-dir", default="data", help="Base data directory")

    return parser


def _cmd_discover(args: argparse.Namespace) -> int:
    from src.nse.discovery import find_filing

    result = find_filing(
        symbol=args.symbol,
        period_end=args.period_end,
        basis=args.basis,
        audit_status=args.audit,
        issuer=args.issuer,
        verify_urls=not args.no_verify_urls,
    )
    _emit(result.as_dict())
    return 0


def _cmd_download(args: argparse.Namespace) -> int:
    from src.nse.discovery import find_filing
    from src.nse.downloader import download_xbrl

    filing = find_filing(
        symbol=args.symbol,
        period_end=args.period_end,
        basis=args.basis,
        audit_status=args.audit,
        issuer=args.issuer,
        verify_urls=not args.no_verify_urls,
    )
    result = download_xbrl(filing=filing, data_dir=args.data_dir)
    _emit(result.as_dict())
    return 0


def _profile_for(symbol: str) -> dict[str, str]:
    symbol = symbol.upper()
    if symbol not in PROFILE_FILES:
        raise ValueError(
            f"No presentation profiles configured for symbol {symbol!r}; "
            f"available: {', '.join(sorted(PROFILE_FILES))}"
        )
    return PROFILE_FILES[symbol]


def _build_panels(
    symbol: str,
    basis: str,
    audit_status: str,
    years: list[int],
    data_dir: str,
) -> tuple[Any, Any, Any]:
    from src.xbrl.historical import build_year_snapshot
    from src.xbrl.presentation_profile import load_profile
    from src.xbrl.statement_assembly import assemble_statement_panel

    snapshots = []
    for fy in years:
        snapshot, warnings = build_year_snapshot(
            symbol=symbol,
            basis=basis,
            audit_status=audit_status,
            financial_year=fy,
            data_dir=data_dir,
            verify_urls=False,
        )
        for w in warnings:
            print(f"WARNING: {w}", file=sys.stderr)
        if snapshot is not None:
            snapshots.append(snapshot)

    if not snapshots:
        raise ValueError(f"No usable XBRL data found for {symbol} {basis} {audit_status} years={years}")

    profile = _profile_for(symbol)
    pl_panel = assemble_statement_panel(
        snapshots,
        profile=load_profile(profile["pl"]),
        period_class_filter="full_financial_year",
    )
    bs_panel = assemble_statement_panel(
        snapshots,
        profile=load_profile(profile["bs"]),
        period_class_filter="fy_end_instant",
    )
    cf_panel = assemble_statement_panel(
        snapshots,
        profile=load_profile(profile["cf"]),
        period_class_filter=None,
    )
    return pl_panel, bs_panel, cf_panel


def _cmd_assemble(args: argparse.Namespace) -> int:
    from src.xbrl.display_format import add_display_columns
    from src.xbrl.statement_assembly import panel_to_json

    years = _parse_years(args.years)
    pl_panel, bs_panel, cf_panel = _build_panels(
        args.symbol, args.basis, args.audit, years, args.data_dir
    )
    pl_panel = add_display_columns(pl_panel)
    bs_panel = add_display_columns(bs_panel)
    cf_panel = add_display_columns(cf_panel)

    _emit({
        "symbol": pl_panel.symbol,
        "basis": pl_panel.basis,
        "audit_status": pl_panel.audit_status,
        "years": pl_panel.years,
        "profit_and_loss": json.loads(panel_to_json(pl_panel)),
        "balance_sheet": json.loads(panel_to_json(bs_panel)),
        "cash_flow": json.loads(panel_to_json(cf_panel)),
    })
    return 0


def _cmd_validate(args: argparse.Namespace) -> int:
    from src.xbrl.display_format import add_display_columns
    from src.xbrl.validation import validate_statements

    years = _parse_years(args.years)
    pl_panel, bs_panel, cf_panel = _build_panels(
        args.symbol, args.basis, args.audit, years, args.data_dir
    )
    pl_panel = add_display_columns(pl_panel)
    bs_panel = add_display_columns(bs_panel)
    cf_panel = add_display_columns(cf_panel)

    results = validate_statements(pl_panel, bs_panel, cf_panel)
    _emit({
        "symbol": pl_panel.symbol,
        "basis": pl_panel.basis,
        "audit_status": pl_panel.audit_status,
        "years": list(pl_panel.years),
        "results": [
            {
                "check_name": r.check_name,
                "passed": r.passed,
                "left_side": r.left_side,
                "right_side": r.right_side,
                "difference": r.difference,
                "message": r.message,
            }
            for r in results
        ],
    })
    return 0


_HANDLERS: dict[str, Callable[[argparse.Namespace], int]] = {
    "discover": _cmd_discover,
    "download": _cmd_download,
    "assemble": _cmd_assemble,
    "validate": _cmd_validate,
}


def main(argv: Optional[list[str]] = None) -> int:
    for stream in (sys.stdout, sys.stderr):
        reconfigure = getattr(stream, "reconfigure", None)
        if reconfigure is not None:
            reconfigure(encoding="utf-8", errors="replace")
    parser = build_parser()
    args = parser.parse_args(argv)
    handler = _HANDLERS[args.command]
    try:
        return handler(args)
    except Exception as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
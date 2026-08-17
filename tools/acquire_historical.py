import json
from pathlib import Path
from src.nse.discovery import find_filing
from src.nse.downloader import download_xbrl
from src.nse.client import build_client
from src.nse.errors import NSEHTTPError, NSEConnectionError, FilingNotFoundError

def main():
    # Diagnostic mode: just one filing
    symbols = ["TCS"]
    bases = ["consolidated"]
    period_ends = ["2022-03-31"]  # Using a known failing period for diagnostic
    audit_status = "audited"
    
    data_dir = Path("data")
    docs_dir = Path("docs")
    docs_dir.mkdir(exist_ok=True)
    
    report_path = docs_dir / "historical_coverage_report.md"
    error_log_path = data_dir / "coverage_error_log.txt"
    client = build_client()
    
    results = []
    
    for symbol in symbols:
        for basis in bases:
            for period_end in period_ends:
                print(f"Checking {symbol} {basis} {period_end}...")
                filing_found = False
                reason = ""
                filing = None
                
                try:
                    filing = find_filing(
                        symbol=symbol,
                        period_end=period_end,
                        basis=basis,
                        audit_status=audit_status,
                        verify_urls=True,
                        client=client
                    )
                    filing_found = True
                except FilingNotFoundError:
                    reason = "NO_FILING"
                except NSEHTTPError as e:
                    reason = f"HTTP_{e.status_code}"
                    error_log_path.write_text(f"NSEHTTPError: {e}\nStatus: {e.status_code}\n", encoding="utf-8")
                    if e.status_code == 403:
                        print("STOPPING on first 403.")
                        results.append({"symbol": symbol, "basis": basis, "period_end": period_end, "filing_found": False, "reason": reason})
                        _write_report(report_path, results)
                        return
                except NSEConnectionError as e:
                    reason = "NETWORK_ERROR"
                    error_log_path.write_text(f"NSEConnectionError: {e}\n", encoding="utf-8")
                except Exception as e:
                    reason = f"{type(e).__name__}"
                    error_log_path.write_text(f"Exception {type(e).__name__}: {e}\n", encoding="utf-8")
                
                if filing_found and filing is not None:
                    # Save raw API response
                    raw_dir = data_dir / "raw" / "nse" / symbol / period_end / "coverage"
                    raw_dir.mkdir(parents=True, exist_ok=True)
                    raw_path = raw_dir / f"{symbol}_{basis}_api.json"
                    if filing.raw_record:
                        raw_path.write_text(json.dumps(filing.raw_record, indent=2), encoding="utf-8")
                    
                    xbrl_present = bool(filing.xbrl_url and filing.xbrl_url != "-")
                    
                    row = {
                        "symbol": symbol,
                        "basis": basis,
                        "period_end": period_end,
                        "filing_found": True,
                        "submission": filing.submission_type or "-",
                        "seq_id": filing.seq_id or "-",
                        "xbrl_present": xbrl_present,
                        "xbrl_downloaded": False,
                        "sha256": "-",
                        "reason": ""
                    }
                    
                    if xbrl_present:
                        try:
                            download_res = download_xbrl(filing, data_dir, client=client)
                            row["xbrl_downloaded"] = True
                            row["sha256"] = download_res.sha256
                        except NSEHTTPError as e:
                            row["reason"] = f"HTTP_{e.status_code}"
                        except Exception as e:
                            row["reason"] = f"Download Failed: {type(e).__name__}"
                    else:
                        row["reason"] = "XBRL_UNAVAILABLE"
                        
                    results.append(row)
                else:
                    results.append({
                        "symbol": symbol,
                        "basis": basis,
                        "period_end": period_end,
                        "filing_found": False,
                        "submission": "-",
                        "seq_id": "-",
                        "xbrl_present": "-",
                        "xbrl_downloaded": False,
                        "sha256": "-",
                        "reason": reason
                    })
                    
    _write_report(report_path, results)

def _write_report(path, results):
    lines = [
        "# Historical XBRL Coverage Report",
        "",
        "| symbol | basis | period_end | filing_found | submission | seq_id | xbrl_present | xbrl_downloaded | sha256 | reason |",
        "|---|---|---|---|---|---|---|---|---|---|"
    ]
    
    for r in results:
        lines.append(
            f"| {r.get('symbol','-')} | {r.get('basis','-')} | {r.get('period_end','-')} | {r.get('filing_found','-')} | {r.get('submission','-')} | "
            f"{r.get('seq_id','-')} | {r.get('xbrl_present','-')} | {r.get('xbrl_downloaded','-')} | {r.get('sha256','-')} | {r.get('reason','-')} |"
        )
        
    path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Coverage report written to {path}")

if __name__ == "__main__":
    main()

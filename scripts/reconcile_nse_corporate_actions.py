"""Run a scheduled Yahoo Finance cross-check against persisted NSE actions."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from atlas.corporate_action_pipeline import run_yahoo_nse_corporate_action_reconciliation


CRITICAL_REVIEW_STATUSES = {
    "value_mismatch",
    "ambiguous_exchange",
    "ambiguous_provider",
    "unverified_identity",
}


def reconciliation_exit_code(report: dict) -> int:
    """Fail the scheduled job on missing provider coverage or critical exceptions."""
    if report.get("provider_coverage_status") in {"unavailable", "partial"}:
        return 2
    status_counts = report.get("status_counts") or {}
    critical = {
        status: int(count)
        for status, count in status_counts.items()
        if status in CRITICAL_REVIEW_STATUSES and int(count) > 0
    }
    if critical:
        print(f"::error::Corporate-action reconciliation requires review: {critical}")
        return 3
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lookback-days", type=int, default=365)
    parser.add_argument("--period", default="5y")
    parser.add_argument(
        "--output",
        default="reports/corporate_actions/yahoo_nse_reconciliation.json",
    )
    args = parser.parse_args()
    if args.lookback_days < 1:
        parser.error("--lookback-days must be positive.")

    report = run_yahoo_nse_corporate_action_reconciliation(
        lookback_days=args.lookback_days,
        period=args.period,
    )
    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(
        json.dumps(report, indent=2, ensure_ascii=False, default=str),
        encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False, default=str))
    return reconciliation_exit_code(report)


if __name__ == "__main__":
    raise SystemExit(main())

"""Print a read-only JSON health report for NSE corporate-action ingestion."""
from __future__ import annotations

import argparse
import json
import os

from atlas.nse_corporate_action_health import get_nse_corporate_action_health


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--max-ingestion-age-minutes", type=int, default=60)
    parser.add_argument("--max-master-age-minutes", type=int, default=60)
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Set DATABASE_URL or pass --database-url.")
    report = get_nse_corporate_action_health(
        args.database_url,
        max_ingestion_age_minutes=args.max_ingestion_age_minutes,
        max_master_age_minutes=args.max_master_age_minutes,
    )
    print(json.dumps(report, indent=2, default=str))
    reconciliation_ok = (
        report["reconciliation_status"] in {"fresh", "never_run"}
        and report["reconciliation_quality_status"] in {"clear", "not_run"}
    )
    return 0 if (
        report["ingestion_status"] == "fresh"
        and report["master_status"] == "fresh"
        and reconciliation_ok
    ) else 2


if __name__ == "__main__":
    raise SystemExit(main())

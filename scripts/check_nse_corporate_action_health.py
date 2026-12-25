"""Print a read-only JSON health report for NSE corporate-action ingestion."""
from __future__ import annotations

import argparse
import json
import os

from atlas.nse_corporate_action_health import get_nse_corporate_action_health


def health_exit_code(report: dict, *, scope: str = "pipeline") -> int:
    """Evaluate only the subsystem owned by the calling workflow."""
    ingestion_ok = (
        report.get("ingestion_status") == "fresh"
        and report.get("master_status") == "fresh"
    )
    if scope == "ingestion":
        return 0 if ingestion_ok else 2
    if scope != "pipeline":
        raise ValueError("scope must be 'ingestion' or 'pipeline'")
    reconciliation_ok = (
        report.get("reconciliation_status") in {"fresh", "never_run"}
        and report.get("reconciliation_quality_status") in {"clear", "not_run"}
    )
    return 0 if ingestion_ok and reconciliation_ok else 2


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database-url", default=os.environ.get("DATABASE_URL"))
    parser.add_argument("--max-ingestion-age-minutes", type=int, default=60)
    parser.add_argument("--max-master-age-minutes", type=int, default=60)
    parser.add_argument(
        "--scope",
        choices=("ingestion", "pipeline"),
        default="pipeline",
        help="ingestion checks RSS/master freshness only; pipeline also gates reconciliation quality.",
    )
    args = parser.parse_args()
    if not args.database_url:
        parser.error("Set DATABASE_URL or pass --database-url.")
    report = get_nse_corporate_action_health(
        args.database_url,
        max_ingestion_age_minutes=args.max_ingestion_age_minutes,
        max_master_age_minutes=args.max_master_age_minutes,
    )
    print(json.dumps(report, indent=2, default=str))
    return health_exit_code(report, scope=args.scope)


if __name__ == "__main__":
    raise SystemExit(main())

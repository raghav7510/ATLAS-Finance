"""Fetch NSE corporate-action RSS and persist it to PostgreSQL."""
from __future__ import annotations
import argparse
import json
import os
from pathlib import Path

from atlas.nse_corporate_action_rss import fetch_nse_corporate_action_rss
from atlas.nse_corporate_action_store import persist_nse_rss_observations


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="artifacts/nse-corporate-actions")
    args = parser.parse_args()

    parsed, raw_payload, http_metadata = fetch_nse_corporate_action_rss()
    result = persist_nse_rss_observations(
        parsed, raw_payload, http_metadata, database_url=os.environ.get("DATABASE_URL")
    )

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "source_original.xml").write_bytes(raw_payload)
    manifest = {
        "source_url": parsed["source_url"],
        "retrieved_at": parsed["retrieved_at"],
        "payload_sha256": parsed["payload_sha256"],
        "payload_bytes": parsed["payload_bytes"],
        "item_count": parsed["item_count"],
        "http": http_metadata,
        "database_persistence": result,
        "status": "persisted",
    }
    (output / "manifest.json").write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    print(json.dumps(manifest, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

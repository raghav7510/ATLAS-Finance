"""Fetch NSE corporate-action RSS and official security master, then persist both."""
from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from atlas.nse_corporate_action_rss import fetch_nse_corporate_action_rss
from atlas.nse_corporate_action_store import persist_nse_rss_observations
from atlas.nse_security_master import fetch_nse_equity_security_master


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="artifacts/nse-corporate-actions")
    args = parser.parse_args()

    # Fetch and validate both official sources before opening a database transaction.
    parsed, raw_payload, http_metadata = fetch_nse_corporate_action_rss()
    security_master, master_metadata, master_payload = fetch_nse_equity_security_master()
    result = persist_nse_rss_observations(
        parsed,
        raw_payload,
        http_metadata,
        security_master=security_master,
        security_master_metadata=master_metadata,
        security_master_raw_payload=master_payload,
        database_url=os.environ.get("DATABASE_URL"),
    )

    output = Path(args.output_dir)
    output.mkdir(parents=True, exist_ok=True)
    (output / "source_original.xml").write_bytes(raw_payload)
    (output / "security_master_original.csv").write_bytes(master_payload)
    manifest = {
        "source_url": parsed["source_url"],
        "retrieved_at": parsed["retrieved_at"],
        "payload_sha256": parsed["payload_sha256"],
        "payload_bytes": parsed["payload_bytes"],
        "item_count": parsed["item_count"],
        "http": http_metadata,
        "security_master": master_metadata,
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

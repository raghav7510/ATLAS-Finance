"""Fetch the live NSE corporate-action RSS feed into an auditable evidence bundle."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from atlas.nse_corporate_action_rss import fetch_nse_corporate_action_rss


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", default="data/corporate_actions/rss")
    args = parser.parse_args()

    parsed, raw_xml, headers = fetch_nse_corporate_action_rss()
    retrieved = parsed["retrieved_at"].replace(":", "").replace("-", "")
    run_dir = Path(args.output_dir) / retrieved
    run_dir.mkdir(parents=True, exist_ok=False)

    (run_dir / "source_original.xml").write_bytes(raw_xml)
    (run_dir / "observations.json").write_text(
        json.dumps(parsed, indent=2, ensure_ascii=False), encoding="utf-8"
    )
    manifest = {
        "source_url": parsed["source_url"],
        "retrieved_at": parsed["retrieved_at"],
        "payload_sha256": parsed["payload_sha256"],
        "payload_bytes": parsed["payload_bytes"],
        "item_count": parsed["item_count"],
        "http": headers,
        "raw_payload": "source_original.xml",
        "parsed_observations": "observations.json",
        "status": "raw_observations_only",
    }
    (run_dir / "manifest.json").write_text(
        json.dumps(manifest, indent=2), encoding="utf-8"
    )
    print(json.dumps({"run_dir": str(run_dir), **manifest}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

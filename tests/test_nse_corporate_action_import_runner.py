import hashlib
import json

import pandas as pd
import pytest

from scripts.import_nse_corporate_actions import build_import_bundle


def test_import_bundle_preserves_original_and_emits_auditable_outputs(tmp_path):
    source = tmp_path / "nse.csv"
    source_bytes = (
        b"SYMBOL,SERIES,PURPOSE,EX-DATE\n"
        b"ALPHA,EQ,Dividend - Rs 2 Per Share,10-Jul-2026\n"
        b"ALPHA,EQ,Bonus 2:1,11-Jul-2026\n"
    )
    source.write_bytes(source_bytes)

    universe = tmp_path / "universe.csv"
    pd.DataFrame([{
        "symbol": "ALPHA", "series": "EQ", "isin": "INE002A01018",
        "match_status": "matched",
    }]).to_csv(universe, index=False)

    result = build_import_bundle(
        source,
        universe,
        tmp_path / "out",
        source_url="https://www.nseindia.com/test-export.csv",
        retrieved_at="2026-07-12T10:00:00+05:30",
    )
    run_dir = tmp_path / "out" / "nse_corporate_actions_20260712T100000"

    assert (run_dir / "source_original.csv").read_bytes() == source_bytes
    manifest = json.loads((run_dir / "manifest.json").read_text())
    assert manifest["source_sha256"] == hashlib.sha256(source_bytes).hexdigest()
    assert manifest["normalized_event_count"] == 1
    assert manifest["manual_review_count"] == 1
    assert pd.read_csv(run_dir / "normalized_events.csv").iloc[0]["event_type"] == "dividend"
    assert pd.read_csv(run_dir / "manual_review.csv").iloc[0]["review_reason"] == "unsupported_or_ambiguous_purpose"
    assert result["run_dir"] == str(run_dir)


def test_import_bundle_does_not_overwrite_same_timestamp_run(tmp_path):
    source = tmp_path / "nse.csv"
    source.write_text("SYMBOL,SERIES,PURPOSE,EX-DATE\n", encoding="utf-8")
    universe = tmp_path / "universe.csv"
    pd.DataFrame(columns=["symbol", "series", "isin"]).to_csv(universe, index=False)

    kwargs = {
        "csv_path": source,
        "universe_path": universe,
        "output_dir": tmp_path / "out",
        "retrieved_at": "2026-07-12T10:00:00+05:30",
    }
    build_import_bundle(**kwargs)
    with pytest.raises(FileExistsError):
        build_import_bundle(**kwargs)

# NSE Corporate Actions import runner

The import runner turns a manually downloaded NSE Corporate Actions CSV into a reproducible local evidence bundle. It does not automate NSE downloads or imply that a report is complete.

## Command

```bash
python -m scripts.import_nse_corporate_actions \
  --csv path/to/nse_corporate_actions.csv \
  --universe data/universe/nifty500_instruments_20261221.csv \
  --output-dir data/corporate_actions/imports \
  --retrieved-at 2026-12-22T10:00:00+05:30
```

Omit `--retrieved-at` to record the current India-local timestamp. Use a unique retrieval timestamp for each import; an existing run directory is never overwritten.

## Evidence bundle

Each run directory contains:

- `source_original.csv`: byte-for-byte copy of the supplied source.
- `normalized_events.csv`: events parsed under the conservative adapter contract.
- `manual_review.csv`: unsupported purposes and identity/date exceptions.
- `manifest.json`: source URL, retrieval timestamp, SHA-256 hashes, byte count, snapshot reference, counts and limitations.

The source and instrument snapshot hashes make the inputs identifiable after later file changes. Keep the original CSV and manifest together when archiving or sharing an audit.

## Operational boundary

The instrument snapshot supplied to the command is used for identity resolution. The NIFTY 500 membership snapshot is not a complete historical security master; events outside its effective period or membership should use an appropriate historical identity snapshot. A successful import means only that the supplied rows were processed under the stated rules. It is not an exchange-completeness certification and does not yet reconcile provider observations.

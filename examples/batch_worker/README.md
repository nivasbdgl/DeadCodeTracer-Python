# Non-API Batch Worker Example

A standalone background/batch worker (no HTTP server or web framework) instrumented with `DeadCodeTracker` and `FileExporter` to emit `deadtrace_report.json`.

## Setup (Python 3.12+)

From the repository root:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e ./python
```

*(Zero third-party runtime dependencies are required.)*

## Run Once (Quick Tryout)

```bash
python examples/batch_worker/worker.py --once
```

Inspect the generated report:

```bash
python3 -m json.tool examples/batch_worker/deadtrace_report.json
```

## Run as a Continuous Background Worker

```bash
python examples/batch_worker/worker.py --poll-seconds 3 --flush-seconds 5
```

Press `Ctrl+C` to stop; `FileExporter` flushes the final report on exit.

## What You Should See

- `unused_functions` includes `export_legacy_csv` and `archive_to_tape`.
- `partially_used_functions` includes:
  - `normalize_amount` (the `EUR` and `GBP` currency conversion branches)
  - `process_invoice` (the `retry_count > 0` and `dry_run` branches)
- In the VS Code / Antigravity DeadTrace extension, set `deadtrace.workflow` to `"on-demand-files"` and add `examples/batch_worker/deadtrace_report.json` to `deadtrace.reportSources`, then run `DeadTrace: Fetch & Merge Reports`.

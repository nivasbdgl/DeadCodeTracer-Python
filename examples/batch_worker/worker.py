"""Non-API background worker service instrumented with DeadTrace FileExporter."""

from __future__ import annotations

import argparse
import signal
import sys
import threading
from pathlib import Path

from deadtrace import DeadCodeTracker, FileExporter
from pipeline import InvoiceJob, process_invoice


def load_sample_batch() -> list[InvoiceJob]:
    """Return a deterministic batch of sample invoice jobs."""
    return [
        InvoiceJob(invoice_id="inv-1001", amount=149.50, currency="USD"),
        InvoiceJob(invoice_id="inv-1002", amount=89.00, currency="USD"),
    ]


def run_batch_once() -> list[dict[str, object]]:
    """Process one batch of invoices."""
    results = [process_invoice(job) for job in load_sample_batch()]
    for item in results:
        print(f"Processed {item['invoice_id']}: {item['status']} (${item['usd_amount']})")
    return results


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Non-API batch worker with DeadTrace.")
    parser.add_argument(
        "--once",
        action="store_true",
        help="Run a single batch, write deadtrace_report.json, and exit.",
    )
    parser.add_argument(
        "--poll-seconds",
        type=float,
        default=3.0,
        help="Seconds between batches in continuous worker mode (default: 3.0).",
    )
    parser.add_argument(
        "--flush-seconds",
        type=float,
        default=5.0,
        help="Background report flush interval in continuous mode (default: 5.0).",
    )
    args = parser.parse_args(argv)

    if sys.version_info < (3, 12):
        print("Warning: sys.monitoring requires Python 3.12+; DeadTrace will run in safe_mode.")

    app_root = Path(__file__).resolve().parent
    report_path = app_root / "deadtrace_report.json"

    tracker = DeadCodeTracker(app_root=app_root, track_lines=True, mode="file")
    exporter = FileExporter(
        tracker,
        output_path=report_path,
        interval_seconds=None if args.once else args.flush_seconds,
        flush_on_exit=True,
    )

    stop_event = threading.Event()

    def _handle_signal(_signum: int, _frame: object) -> None:
        stop_event.set()

    signal.signal(signal.SIGINT, _handle_signal)
    signal.signal(signal.SIGTERM, _handle_signal)

    tracker.start()
    exporter.start()
    try:
        if args.once:
            run_batch_once()
        else:
            print(f"Worker started. Writing periodic reports to {report_path} (Ctrl+C to stop).")
            while not stop_event.is_set():
                run_batch_once()
                stop_event.wait(args.poll_seconds)
    finally:
        exporter.stop()
        tracker.stop()

    print(f"Final DeadTrace report written to {exporter.output_path}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

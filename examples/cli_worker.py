"""Example CLI/worker script demonstrating DeadCodeTracker file export mode."""

from __future__ import annotations

import sys
from pathlib import Path

from deadtrace import DeadCodeTracker, FileExporter


def active_discount(price: float, vip: bool = False) -> float:
    """Partially used function: VIP branch is never exercised in this run."""
    if vip:
        discount = price * 0.25
        return price - discount
    return price * 0.95


def legacy_unused_rule(price: float) -> float:
    """Completely unused function that should appear in unused_functions."""
    tax = price * 0.08
    return price + tax


def main() -> None:
    app_root = Path(__file__).resolve().parent
    tracker = DeadCodeTracker(app_root=app_root, track_lines=True, mode="file")
    exporter = FileExporter(
        tracker,
        output_path=app_root / "deadtrace_report.json",
        interval_seconds=None,
        flush_on_exit=True,
    )

    tracker.start()
    exporter.start()
    try:
        total = active_discount(100.0, vip=False)
        print(f"Computed total: {total}")
    finally:
        exporter.stop()
        tracker.stop()

    print(f"Report written to {exporter.output_path}")


if __name__ == "__main__":
    if sys.version_info < (3, 12):
        print("Warning: sys.monitoring requires Python 3.12+; running in safe_mode.")
    main()

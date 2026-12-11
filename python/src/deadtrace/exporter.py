"""Atomic JSON file exporter with periodic background flushing and atexit hook."""

from __future__ import annotations

import atexit
import json
import os
import tempfile
import threading
from pathlib import Path
from typing import Any

from deadtrace.tracker import DeadCodeTracker


def write_report_atomic(report: dict[str, Any], output_path: str | Path) -> Path:
    """Write `report` as JSON atomically via temporary file + os.replace()."""
    target = Path(output_path).resolve()
    target.parent.mkdir(parents=True, exist_ok=True)

    fd, tmp_name = tempfile.mkstemp(
        dir=str(target.parent),
        prefix=f".{target.name}.",
        suffix=".tmp",
    )
    tmp_path = Path(tmp_name)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            json.dump(report, handle, indent=2)
            handle.write("\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp_path, target)
    except Exception:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            pass
        raise

    return target


class FileExporter:
    """Periodically flushes DeadCodeTracker reports to disk and flushes on exit."""

    def __init__(
        self,
        tracker: DeadCodeTracker,
        output_path: str | Path = "deadtrace_report.json",
        *,
        interval_seconds: float | None = 30.0,
        flush_on_exit: bool = True,
    ) -> None:
        self.tracker = tracker
        self.output_path = Path(output_path).resolve()
        self.interval_seconds = interval_seconds
        self.flush_on_exit = flush_on_exit

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self._atexit_registered = False

    def flush(self) -> Path:
        """Build the current report and write it atomically to `output_path`."""
        report = self.tracker.build_report()
        return write_report_atomic(report, self.output_path)

    def start(self) -> None:
        """Start periodic background flushing and register atexit flush if enabled."""
        if self.flush_on_exit and not self._atexit_registered:
            atexit.register(self.stop)
            self._atexit_registered = True

        if self.interval_seconds is not None and self.interval_seconds > 0 and self._thread is None:
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="deadtrace-exporter",
                daemon=True,
            )
            self._thread.start()

    def _run_loop(self) -> None:
        assert self.interval_seconds is not None
        while not self._stop_event.wait(self.interval_seconds):
            try:
                self.flush()
            except Exception:
                pass

    def stop(self) -> None:
        """Stop the periodic thread and perform a final atomic flush."""
        self._stop_event.set()
        if self._thread is not None and self._thread.is_alive():
            if threading.current_thread() is not self._thread:
                self._thread.join(timeout=2.0)
        self._thread = None
        try:
            self.flush()
        except Exception:
            pass

"""Core sys.monitoring runtime collector for Python 3.12+."""

from __future__ import annotations

import logging
import sys
import threading
import time
import types
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

from deadtrace.indexer import CodeIndex, index_directory
from deadtrace.report import build_report_dict, normalize_rel_path, resolve_git_sha

logger = logging.getLogger("deadtrace")

_CANDIDATE_TOOL_IDS: tuple[int, ...] = (2, 3, 4, 5, 1, 0)


class DeadCodeTracker:
    """Low-overhead runtime dead-code tracker powered by CPython 3.12+ sys.monitoring."""

    def __init__(
        self,
        app_root: str | Path = ".",
        *,
        track_lines: bool = True,
        mode: str = "file",
        git_sha: str | None = None,
        host: str | None = None,
        exclude_dirs: Iterable[str] | None = None,
        safe_mode: bool = True,
    ) -> None:
        self.app_root = Path(app_root).resolve()
        self.track_lines = track_lines
        self.mode = mode
        self.host = host
        self.safe_mode = safe_mode
        self.git_sha = resolve_git_sha(self.app_root, explicit_sha=git_sha)

        self.started_at: datetime = datetime.now(timezone.utc)
        self._start_monotonic: float = time.monotonic()

        self.index: CodeIndex = index_directory(
            self.app_root,
            exclude_dirs=exclude_dirs,
            track_lines=track_lines,
        )

        self._lock = threading.Lock()
        self._hit_code_starts: set[tuple[str, int]] = set()
        self._hit_lines: set[tuple[str, int]] = set()
        self._filename_cache: dict[str, str | None] = {}

        self._tool_id: int | None = None
        self._active = False

    @property
    def is_active(self) -> bool:
        """Return True if sys.monitoring instrumentation is currently active."""
        return self._active

    def _resolve_filename(self, filename: str) -> str | None:
        """Cached lookup mapping code.co_filename to relative POSIX path or None."""
        cached = self._filename_cache.get(filename)
        if cached is not None or filename in self._filename_cache:
            return cached
        rel = normalize_rel_path(filename, self.app_root)
        self._filename_cache[filename] = rel
        return rel

    def start(self) -> bool:
        """Register sys.monitoring callbacks and begin tracking. Returns True if started."""
        if self._active:
            return True

        if sys.version_info < (3, 12) or not hasattr(sys, "monitoring"):
            msg = "deadtrace requires Python 3.12+ with sys.monitoring support."
            if not self.safe_mode:
                raise RuntimeError(msg)
            logger.warning(msg)
            return False

        monitoring = sys.monitoring
        claimed_id: int | None = None

        for candidate in _CANDIDATE_TOOL_IDS:
            try:
                monitoring.use_tool_id(candidate, "deadtrace")
                claimed_id = candidate
                break
            except ValueError:
                continue

        if claimed_id is None:
            msg = "No free sys.monitoring tool ID available (profiler/debugger conflict)."
            if not self.safe_mode:
                raise RuntimeError(msg)
            logger.warning(msg)
            return False

        self._tool_id = claimed_id
        self.started_at = datetime.now(timezone.utc)
        self._start_monotonic = time.monotonic()

        disable_sentinel = monitoring.DISABLE

        def on_py_start(code: types.CodeType, instruction_offset: int) -> Any:
            rel = self._resolve_filename(code.co_filename)
            if rel is not None:
                with self._lock:
                    self._hit_code_starts.add((rel, code.co_firstlineno))
            return disable_sentinel

        def on_line(code: types.CodeType, line_number: int) -> Any:
            rel = self._resolve_filename(code.co_filename)
            if rel is not None:
                with self._lock:
                    self._hit_lines.add((rel, line_number))
            return disable_sentinel

        try:
            monitoring.register_callback(claimed_id, monitoring.events.PY_START, on_py_start)
            events = monitoring.events.PY_START
            if self.track_lines:
                monitoring.register_callback(claimed_id, monitoring.events.LINE, on_line)
                events |= monitoring.events.LINE
            monitoring.set_events(claimed_id, events)
            self._active = True
            return True
        except Exception as exc:  # pragma: no cover - defensive guard
            self._cleanup_monitoring()
            if not self.safe_mode:
                raise
            logger.warning("Failed to enable sys.monitoring: %s", exc)
            return False

    def _cleanup_monitoring(self) -> None:
        """Disable events and release the claimed sys.monitoring tool ID."""
        if self._tool_id is None or not hasattr(sys, "monitoring"):
            self._tool_id = None
            self._active = False
            return

        monitoring = sys.monitoring
        tool_id = self._tool_id
        try:
            monitoring.set_events(tool_id, 0)
            monitoring.register_callback(tool_id, monitoring.events.PY_START, None)
            if self.track_lines:
                monitoring.register_callback(tool_id, monitoring.events.LINE, None)
            monitoring.free_tool_id(tool_id)
        except Exception:
            pass
        finally:
            self._tool_id = None
            self._active = False

    def stop(self) -> None:
        """Stop runtime monitoring and release the sys.monitoring tool ID."""
        if not self._active:
            return
        self._cleanup_monitoring()

    def build_report(self) -> dict[str, Any]:
        """Snapshot observed hits and build a Schema v1 dead-code report."""
        with self._lock:
            starts_snapshot = set(self._hit_code_starts)
            lines_snapshot = set(self._hit_lines)

        uptime = time.monotonic() - self._start_monotonic
        return build_report_dict(
            self.index,
            hit_code_starts=starts_snapshot,
            hit_lines=lines_snapshot,
            started_at=self.started_at,
            uptime_seconds=uptime,
            mode=self.mode,
            git_sha=self.git_sha,
            host=self.host,
            track_lines=self.track_lines,
        )

    def __enter__(self) -> DeadCodeTracker:
        self.start()
        return self

    def __exit__(self, exc_type: Any, exc_val: Any, exc_tb: Any) -> None:
        self.stop()

"""Schema v1 JSON report builder, path normalization, and Git SHA resolution."""

from __future__ import annotations

import os
import socket
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from deadtrace.indexer import CodeIndex

SCHEMA_VERSION = 1

_GIT_SHA_ENV_VARS: tuple[str, ...] = (
    "DEADTRACE_GIT_SHA",
    "GIT_SHA",
    "GITHUB_SHA",
    "CI_COMMIT_SHA",
    "RENDER_GIT_COMMIT",
    "HEROKU_SLUG_COMMIT",
    "VERCEL_GIT_COMMIT_SHA",
)


def utc_iso_now() -> str:
    """Return current UTC timestamp formatted as ISO-8601 with Z suffix."""
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def format_utc_iso(dt: datetime) -> str:
    """Format a timezone-aware datetime as ISO-8601 UTC string with Z suffix."""
    return dt.astimezone(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def normalize_rel_path(file_path: str | Path, app_root: Path) -> str | None:
    """Resolve `file_path` and return POSIX relative path if inside `app_root`."""
    raw = str(file_path)
    if not raw or raw.startswith("<"):
        return None
    try:
        resolved = Path(raw).resolve()
        rel = resolved.relative_to(app_root)
        return rel.as_posix()
    except (OSError, ValueError):
        return None


def _read_git_head_file(git_dir: Path) -> str | None:
    """Read HEAD SHA directly from .git without spawning a subprocess."""
    head_file = git_dir / "HEAD"
    if not head_file.is_file():
        return None
    try:
        content = head_file.read_text(encoding="utf-8").strip()
    except OSError:
        return None

    if content.startswith("ref: "):
        ref_rel = content[5:].strip()
        ref_path = git_dir / ref_rel
        if ref_path.is_file():
            try:
                return ref_path.read_text(encoding="utf-8").strip() or None
            except OSError:
                return None
        packed_refs = git_dir / "packed-refs"
        if packed_refs.is_file():
            try:
                for line in packed_refs.read_text(encoding="utf-8").splitlines():
                    if line.startswith("#") or " " not in line:
                        continue
                    sha, ref = line.split(" ", 1)
                    if ref.strip() == ref_rel:
                        return sha.strip()
            except OSError:
                return None
        return None

    return content or None


def resolve_git_sha(app_root: Path, explicit_sha: str | None = None) -> str | None:
    """Resolve the current Git commit SHA using explicit value, env vars, or .git."""
    if explicit_sha and explicit_sha.strip():
        return explicit_sha.strip()

    for env_key in _GIT_SHA_ENV_VARS:
        val = os.environ.get(env_key, "").strip()
        if val:
            return val

    # Walk up from app_root looking for .git
    for candidate in (app_root, *app_root.parents):
        git_entry = candidate / ".git"
        if git_entry.is_dir():
            sha = _read_git_head_file(git_entry)
            if sha:
                return sha
            break

    try:
        proc = subprocess.run(
            ["git", "rev-parse", "HEAD"],
            cwd=str(app_root),
            capture_output=True,
            text=True,
            timeout=2,
            check=False,
        )
        if proc.returncode == 0:
            sha = proc.stdout.strip()
            if sha:
                return sha
    except (OSError, subprocess.SubprocessError):
        pass

    return None


def build_report_dict(
    index: CodeIndex,
    *,
    hit_code_starts: set[tuple[str, int]],
    hit_lines: set[tuple[str, int]],
    started_at: datetime,
    uptime_seconds: float,
    mode: str,
    git_sha: str | None,
    host: str | None = None,
    track_lines: bool = True,
) -> dict[str, Any]:
    """Build a Schema v1 dead-code report dictionary."""
    unused_functions: list[dict[str, Any]] = []
    partially_used_functions: list[dict[str, Any]] = []

    for func in index.functions:
        file_key = func.file
        func_hit = False

        for ln in range(func.start_line, func.end_line + 1):
            if (file_key, ln) in hit_code_starts or (file_key, ln) in hit_lines:
                func_hit = True
                break

        if not func_hit:
            unused_functions.append(
                {
                    "file": func.file,
                    "function": func.function,
                    "start_line": func.start_line,
                    "end_line": func.end_line,
                }
            )
        elif track_lines and func.executable_lines:
            unhit_lines = sorted(
                ln for ln in func.executable_lines if (file_key, ln) not in hit_lines
            )
            # Exclude the `def` signature line itself if PY_START fired on the function
            # but LINE did not emit for the `def` header line.
            unhit_lines = [ln for ln in unhit_lines if ln != func.start_line]
            if unhit_lines:
                partially_used_functions.append(
                    {
                        "file": func.file,
                        "function": func.function,
                        "start_line": func.start_line,
                        "end_line": func.end_line,
                        "unused_lines": unhit_lines,
                    }
                )

    return {
        "schema_version": SCHEMA_VERSION,
        "started_at": format_utc_iso(started_at),
        "generated_at": utc_iso_now(),
        "uptime_seconds": round(max(0.0, uptime_seconds), 3),
        "source": {
            "mode": mode,
            "host": host or socket.gethostname(),
            "pid": os.getpid(),
            "git_sha": git_sha,
        },
        "unused_functions": unused_functions,
        "partially_used_functions": partially_used_functions,
    }

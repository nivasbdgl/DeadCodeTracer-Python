"""DeadTrace: Zero-setup runtime dead-code tracker for Python 3.12+."""

from __future__ import annotations

from deadtrace.exporter import FileExporter, write_report_atomic
from deadtrace.integrations.fastapi import attach_fastapi
from deadtrace.integrations.flask import attach_flask
from deadtrace.tracker import DeadCodeTracker

__all__ = [
    "DeadCodeTracker",
    "FileExporter",
    "attach_fastapi",
    "attach_flask",
    "write_report_atomic",
]

__version__ = "0.1.0"

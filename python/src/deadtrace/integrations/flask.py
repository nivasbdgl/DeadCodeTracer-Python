"""Flask integration for DeadTrace."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from deadtrace.integrations import is_token_authorized
from deadtrace.tracker import DeadCodeTracker


def attach_flask(
    app: Any,
    tracker: DeadCodeTracker | None = None,
    *,
    path: str = "/_deadtrace",
    auth_token: str | None = None,
    app_root: str | Path = ".",
    **tracker_kwargs: Any,
) -> DeadCodeTracker:
    """Attach a GET endpoint serving the DeadTrace JSON report to a Flask app."""
    from flask import jsonify, request

    if tracker is None:
        tracker_kwargs.setdefault("mode", "http")
        tracker = DeadCodeTracker(app_root=app_root, **tracker_kwargs)
        tracker.start()

    endpoint_name = f"deadtrace_report_{path.strip('/').replace('/', '_') or 'root'}"

    def _deadtrace_handler() -> Any:
        if not is_token_authorized(
            request.headers.get("Authorization"),
            request.headers.get("X-DeadTrace-Token"),
            auth_token,
        ):
            return jsonify({"error": "unauthorized"}), 401
        return jsonify(tracker.build_report()), 200

    app.add_url_rule(
        path,
        endpoint=endpoint_name,
        view_func=_deadtrace_handler,
        methods=["GET"],
    )
    return tracker

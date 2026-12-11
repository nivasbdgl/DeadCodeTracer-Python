"""FastAPI integration for DeadTrace."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from deadtrace.integrations import is_token_authorized
from deadtrace.tracker import DeadCodeTracker


def attach_fastapi(
    app: Any,
    tracker: DeadCodeTracker | None = None,
    *,
    path: str = "/_deadtrace",
    auth_token: str | None = None,
    app_root: str | Path = ".",
    **tracker_kwargs: Any,
) -> DeadCodeTracker:
    """Attach a GET endpoint serving the DeadTrace JSON report to a FastAPI app."""
    from fastapi import Request
    from fastapi.responses import JSONResponse

    if tracker is None:
        tracker_kwargs.setdefault("mode", "http")
        tracker = DeadCodeTracker(app_root=app_root, **tracker_kwargs)
        tracker.start()

    async def _deadtrace_handler(request: Request) -> JSONResponse:
        if not is_token_authorized(
            request.headers.get("authorization"),
            request.headers.get("x-deadtrace-token"),
            auth_token,
        ):
            return JSONResponse(status_code=401, content={"error": "unauthorized"})
        return JSONResponse(status_code=200, content=tracker.build_report())

    app.add_api_route(
        path,
        _deadtrace_handler,
        methods=["GET"],
        include_in_schema=False,
    )
    return tracker

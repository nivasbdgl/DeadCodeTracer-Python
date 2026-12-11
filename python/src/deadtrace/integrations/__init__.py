"""Framework integrations for serving DeadTrace reports over HTTP."""

from __future__ import annotations

import hmac


def is_token_authorized(
    authorization_header: str | None,
    x_token_header: str | None,
    expected_token: str | None,
) -> bool:
    """Validate optional Bearer or X-DeadTrace-Token header using constant-time comparison."""
    if not expected_token:
        return True

    expected_bytes = expected_token.encode("utf-8")

    if authorization_header:
        parts = authorization_header.strip().split(" ", 1)
        if len(parts) == 2 and parts[0].lower() == "bearer":
            if hmac.compare_digest(parts[1].strip().encode("utf-8"), expected_bytes):
                return True

    if x_token_header:
        if hmac.compare_digest(x_token_header.strip().encode("utf-8"), expected_bytes):
            return True

    return False

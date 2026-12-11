"""Audit helpers for the example FastAPI service."""

from __future__ import annotations


def record_quote_event(quote_id: str, total: float) -> str:
    """Record a quote creation event."""
    return f"quote-created:{quote_id}:total={total:.2f}"


def record_approval_event(quote_id: str, approver: str) -> str:
    """Record quote approval (unhit unless POST /quotes/{id}/approve is called)."""
    return f"quote-approved:{quote_id}:by={approver}"


def export_legacy_audit_xml(quote_id: str) -> str:
    """Unused legacy XML exporter."""
    return f"<audit><quote_id>{quote_id}</quote_id></audit>"

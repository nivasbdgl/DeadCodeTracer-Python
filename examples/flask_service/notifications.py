"""Notification helpers for the example Flask service."""

from __future__ import annotations


def send_order_confirmation(order_id: str, total: float) -> str:
    """Simulate sending an order confirmation message."""
    return f"confirmation:{order_id}:total={total:.2f}"


def send_refund_notice(order_id: str, amount: float) -> str:
    """Simulate sending a refund notice (unhit unless POST /orders/<id>/refund is called)."""
    return f"refund:{order_id}:amount={amount:.2f}"


def send_fax_receipt(order_id: str) -> str:
    """Unused legacy notification channel."""
    return f"fax:{order_id}"

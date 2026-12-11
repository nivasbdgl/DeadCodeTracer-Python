"""Pricing and shipping helpers for the example Flask service."""

from __future__ import annotations


def calculate_order_total(
    subtotal: float,
    *,
    express_shipping: bool = False,
    vip_discount: bool = False,
) -> dict[str, float]:
    """Compute order total with optional express shipping and VIP discount."""
    discount = 0.0
    if vip_discount:
        discount = round(subtotal * 0.15, 2)

    shipping = 19.99 if express_shipping else 5.99
    tax = round((subtotal - discount) * 0.08, 2)
    total = round(subtotal - discount + shipping + tax, 2)

    return {
        "subtotal": subtotal,
        "discount": discount,
        "shipping": shipping,
        "tax": tax,
        "total": total,
    }


def apply_seasonal_promo(subtotal: float, code: str) -> float:
    """Apply a promo code (exercised only if /orders receives a promo code)."""
    if code == "WINTER20":
        return round(subtotal * 0.8, 2)
    if code == "WELCOME10":
        return round(subtotal * 0.9, 2)
    return subtotal


def legacy_tax_override(subtotal: float) -> float:
    """Unused legacy helper kept around for demonstration."""
    flat_rate = 0.05
    return round(subtotal * (1.0 + flat_rate), 2)

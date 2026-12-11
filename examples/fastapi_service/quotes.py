"""Quote calculation helpers for the example FastAPI service."""

from __future__ import annotations


def calculate_quote(
    amount: float,
    *,
    tax_exempt: bool = False,
    enterprise_tier: bool = False,
) -> dict[str, float]:
    """Compute a quote with optional tax exemption and enterprise discount."""
    discount = 0.0
    if enterprise_tier:
        discount = round(amount * 0.20, 2)

    taxable = amount - discount
    tax = 0.0 if tax_exempt else round(taxable * 0.08, 2)
    total = round(taxable + tax, 2)

    return {
        "amount": amount,
        "discount": discount,
        "tax": tax,
        "total": total,
    }


def apply_partner_coupon(amount: float, coupon: str) -> float:
    """Apply a partner coupon (unhit unless /quotes receives a coupon)."""
    if coupon == "PARTNER15":
        return round(amount * 0.85, 2)
    return amount


def legacy_flat_fee(amount: float) -> float:
    """Unused legacy fee helper kept for demonstration."""
    return round(amount + 25.0, 2)

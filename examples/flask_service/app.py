"""Example multi-module Flask application with DeadTrace attached at /_deadtrace."""

from __future__ import annotations

import os
from pathlib import Path

from flask import Flask, jsonify, request

from deadtrace import attach_flask
from notifications import send_order_confirmation, send_refund_notice
from pricing import apply_seasonal_promo, calculate_order_total

APP_ROOT = Path(__file__).resolve().parent

app = Flask(__name__)
attach_flask(
    app,
    app_root=APP_ROOT,
    auth_token=os.environ.get("DEADTRACE_AUTH_TOKEN"),
)


@app.get("/health")
def health() -> tuple[dict[str, str], int]:
    return jsonify({"status": "ok"}), 200


@app.post("/orders")
def create_order() -> tuple[dict[str, object], int]:
    payload = request.get_json(silent=True) or {}
    subtotal = float(payload.get("subtotal", 100.0))
    express = bool(payload.get("express", False))
    vip = bool(payload.get("vip", False))
    promo_code = payload.get("promo_code")

    if isinstance(promo_code, str) and promo_code:
        subtotal = apply_seasonal_promo(subtotal, promo_code)

    breakdown = calculate_order_total(
        subtotal,
        express_shipping=express,
        vip_discount=vip,
    )
    order_id = str(payload.get("order_id", "ord-1001"))
    notice = send_order_confirmation(order_id, breakdown["total"])

    return jsonify({"order_id": order_id, "breakdown": breakdown, "notice": notice}), 201


@app.post("/orders/<order_id>/refund")
def refund_order(order_id: str) -> tuple[dict[str, object], int]:
    payload = request.get_json(silent=True) or {}
    amount = float(payload.get("amount", 0.0))
    notice = send_refund_notice(order_id, amount)
    return jsonify({"order_id": order_id, "refunded": amount, "notice": notice}), 200


if __name__ == "__main__":
    port = int(os.environ.get("PORT", "5000"))
    app.run(host="127.0.0.1", port=port)

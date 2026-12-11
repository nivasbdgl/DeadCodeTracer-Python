"""Example Flask application with DeadTrace attached at /_deadtrace."""

from __future__ import annotations

from pathlib import Path

from flask import Flask, jsonify

from deadtrace import attach_flask

app = Flask(__name__)
attach_flask(app, app_root=Path(__file__).resolve().parent)


def compute_shipping(weight_kg: float, express: bool = False) -> float:
    if express:
        return 19.99 + weight_kg * 2.5
    return 5.99 + weight_kg * 1.0


def legacy_promo_code() -> str:
    return "EXPIRED-PROMO"


@app.get("/checkout")
def checkout() -> tuple[dict[str, float], int]:
    cost = compute_shipping(2.0, express=False)
    return jsonify({"shipping": cost}), 200


if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)

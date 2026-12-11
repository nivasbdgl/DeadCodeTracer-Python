"""Example FastAPI application with DeadTrace attached at /_deadtrace."""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI

from deadtrace import attach_fastapi

app = FastAPI()
attach_fastapi(app, app_root=Path(__file__).resolve().parent)


def calculate_tax(amount: float, exempt: bool = False) -> float:
    if exempt:
        return 0.0
    return round(amount * 0.08, 2)


def deprecated_endpoint_helper() -> str:
    return "never-called"


@app.get("/quote")
def quote() -> dict[str, float]:
    return {"tax": calculate_tax(100.0, exempt=False)}

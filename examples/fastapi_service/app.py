"""Example multi-module FastAPI application with DeadTrace attached at /_deadtrace."""

from __future__ import annotations

import os
from pathlib import Path

from fastapi import FastAPI
from pydantic import BaseModel

from audit import record_approval_event, record_quote_event
from deadtrace import attach_fastapi
from quotes import apply_partner_coupon, calculate_quote

APP_ROOT = Path(__file__).resolve().parent

app = FastAPI(title="DeadTrace FastAPI Example")
attach_fastapi(
    app,
    app_root=APP_ROOT,
    auth_token=os.environ.get("DEADTRACE_AUTH_TOKEN"),
)


class QuoteRequest(BaseModel):
    quote_id: str = "q-1001"
    amount: float = 100.0
    tax_exempt: bool = False
    enterprise_tier: bool = False
    coupon: str | None = None


class ApprovalRequest(BaseModel):
    approver: str = "finance-lead"


@app.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.post("/quotes", status_code=201)
def create_quote(payload: QuoteRequest) -> dict[str, object]:
    amount = payload.amount
    if payload.coupon:
        amount = apply_partner_coupon(amount, payload.coupon)

    breakdown = calculate_quote(
        amount,
        tax_exempt=payload.tax_exempt,
        enterprise_tier=payload.enterprise_tier,
    )
    event = record_quote_event(payload.quote_id, breakdown["total"])
    return {
        "quote_id": payload.quote_id,
        "breakdown": breakdown,
        "event": event,
    }


@app.post("/quotes/{quote_id}/approve")
def approve_quote(quote_id: str, payload: ApprovalRequest) -> dict[str, str]:
    event = record_approval_event(quote_id, payload.approver)
    return {"quote_id": quote_id, "event": event}

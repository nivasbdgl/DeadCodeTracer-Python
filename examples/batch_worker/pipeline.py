"""Invoice batch processing pipeline for the non-API worker example."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class InvoiceJob:
    invoice_id: str
    amount: float
    currency: str = "USD"
    retry_count: int = 0


def normalize_amount(job: InvoiceJob) -> float:
    """Convert supported currencies to USD (non-USD branch is unhit by default)."""
    if job.currency == "EUR":
        return round(job.amount * 1.08, 2)
    if job.currency == "GBP":
        return round(job.amount * 1.27, 2)
    return round(job.amount, 2)


def process_invoice(job: InvoiceJob, *, dry_run: bool = False) -> dict[str, object]:
    """Process a single invoice job; `dry_run` and retry branches stay unhit by default."""
    usd_amount = normalize_amount(job)

    if job.retry_count > 0:
        status = "retried"
    elif dry_run:
        status = "dry-run"
    else:
        status = "settled"

    return {
        "invoice_id": job.invoice_id,
        "usd_amount": usd_amount,
        "status": status,
    }


def export_legacy_csv(jobs: list[InvoiceJob]) -> str:
    """Unused legacy CSV exporter kept for demonstration."""
    lines = ["invoice_id,amount,currency"]
    for job in jobs:
        lines.append(f"{job.invoice_id},{job.amount},{job.currency}")
    return "\n".join(lines)


def archive_to_tape(batch_id: str) -> str:
    """Unused archival stub."""
    return f"archived:{batch_id}"

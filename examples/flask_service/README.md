# Flask Service Example

A multi-module Flask application wired with `deadtrace` (`attach_flask`) so you can exercise some routes and inspect unused functions and unhit branches at `GET /_deadtrace`.

## Setup (Python 3.12+)

Make sure you are in the **repository root** (`DeadCodeTracer/`), where `./python` lives:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./python[flask]"
```

*(If you are inside `examples/flask_service/`, use `pip install -e ../../python -r requirements.txt` instead.)*

## Run the Service

```bash
python examples/flask_service/app.py
```

Optional: protect `/_deadtrace` with a bearer token:

```bash
DEADTRACE_AUTH_TOKEN=dev-secret python examples/flask_service/app.py
```

## Exercise Traffic & Inspect `/_deadtrace`

In another terminal:

```bash
# Hit health and create a standard order (leaves VIP, promo_code, and /refund unhit)
curl -s http://127.0.0.1:5000/health
curl -s -X POST http://127.0.0.1:5000/orders \
  -H "Content-Type: application/json" \
  -d '{"subtotal": 120.0, "express": false, "vip": false}'

# Fetch the live DeadTrace report
curl -s http://127.0.0.1:5000/_deadtrace | python3 -m json.tool
```

If `DEADTRACE_AUTH_TOKEN` is set:

```bash
curl -s -H "Authorization: Bearer dev-secret" http://127.0.0.1:5000/_deadtrace | python3 -m json.tool
```

## What You Should See

- `unused_functions` includes `legacy_tax_override`, `apply_seasonal_promo`, `send_refund_notice`, `refund_order`, and `send_fax_receipt`.
- `partially_used_functions` includes `calculate_order_total` (the `vip_discount` branch) and `create_order` (the `promo_code` branch).
- Connect the VS Code / Antigravity DeadTrace extension with `deadtrace.workflow: "flask-multi-ip"` and `deadtrace.flaskEndpoints: ["http://127.0.0.1:5000/_deadtrace"]` to see inline highlights and CodeLens in `examples/flask_service/`.

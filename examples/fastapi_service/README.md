# FastAPI Service Example

A multi-module FastAPI application wired with `deadtrace` (`attach_fastapi`) so you can exercise some routes and inspect unused functions and unhit branches at `GET /_deadtrace`.

## Setup (Python 3.12+)

Make sure you are in the **repository root** (`DeadCodeTracer/`), where `./python` lives:

```bash
python3.12 -m venv .venv
source .venv/bin/activate
pip install -e "./python[fastapi]" uvicorn
```

*(If you are inside `examples/fastapi_service/`, use `pip install -e ../../python -r requirements.txt` instead.)*

## Run the Service

```bash
uvicorn app:app --app-dir examples/fastapi_service --host 127.0.0.1 --port 8000
```

Optional: protect `/_deadtrace` with a bearer token:

```bash
DEADTRACE_AUTH_TOKEN=dev-secret uvicorn app:app --app-dir examples/fastapi_service --host 127.0.0.1 --port 8000
```

## Exercise Traffic & Inspect `/_deadtrace`

In another terminal:

```bash
# Hit health and create a standard quote (leaves enterprise_tier, coupon, and /approve unhit)
curl -s http://127.0.0.1:8000/health
curl -s -X POST http://127.0.0.1:8000/quotes \
  -H "Content-Type: application/json" \
  -d '{"amount": 150.0, "tax_exempt": false, "enterprise_tier": false}'

# Fetch the live DeadTrace report
curl -s http://127.0.0.1:8000/_deadtrace | python3 -m json.tool
```

If `DEADTRACE_AUTH_TOKEN` is set:

```bash
curl -s -H "Authorization: Bearer dev-secret" http://127.0.0.1:8000/_deadtrace | python3 -m json.tool
```

## What You Should See

- `unused_functions` includes `legacy_flat_fee`, `apply_partner_coupon`, `record_approval_event`, `approve_quote`, and `export_legacy_audit_xml`.
- `partially_used_functions` includes `calculate_quote` (the `enterprise_tier` branch) and `create_quote` (the `coupon` branch).
- Connect the VS Code / Antigravity DeadTrace extension with `deadtrace.workflow: "flask-multi-ip"` (works for any `/_deadtrace` HTTP endpoint) and `deadtrace.flaskEndpoints: ["http://127.0.0.1:8000/_deadtrace"]` to see inline highlights and CodeLens in `examples/fastapi_service/`.

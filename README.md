# DeadTrace

![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-blue)
![License: MIT](https://img.shields.io/badge/license-MIT-green)
![Vibecoded](https://img.shields.io/badge/vibe--coded-with%20AI-blueviolet)

Zero-setup runtime dead-code tracker for **Python 3.12+** paired with a **VS Code / Google Antigravity IDE extension**.

DeadTrace uses CPython 3.12+'s `sys.monitoring` (`PY_START` and `LINE` events with `sys.monitoring.DISABLE` after the first hit) so steady-state production overhead stays near zero—without external databases, Redis, or heavy decorators.

> **Note:** This project was designed and developed with the help of AI.

---

## Why DeadTrace?

- **Beyond Static Analysis**: Dynamic dispatch, decorators, plugin registries, and framework routes often fool static tools (`vulture`, `deadcode`). DeadTrace observes actual runtime execution.
- **Near-Zero Steady-State Overhead**: Each function and line triggers its callback **at most once**, then returns `sys.monitoring.DISABLE` so subsequent executions run at full CPython speed.
- **Function + Line Granularity**: Flags both completely unused functions (`unused_functions`) and unhit branches inside active functions (`partially_used_functions`).
- **Multi-Node Union Merging**: In load-balanced / multi-worker deployments, a function or line is flagged as unobserved **only if it was never hit across any reachable node**.
- **Observation Window & Commit Drift Awareness**: Every report includes `started_at`, `generated_at`, `uptime_seconds`, and `source.git_sha`. The IDE extension warns you if your local commit doesn't match production.

---

## Architecture

```text
┌─────────────────────────────┐      HTTP /_deadtrace       ┌──────────────────────────────┐
│  Python 3.12+ App / Nodes   │ ──────────────────────────▶ │  VS Code / Antigravity Ext.  │
│  (deadtrace sys.monitoring) │                             │  - Promise.allSettled poll   │
│  - PY_START + LINE + DISABLE│      deadtrace_report.json  │  - Fleet Set-Union Merger    │
│  - AST + co_lines() index   │ ──────────────────────────▶ │  - CodeLens + Line Highlights│
└─────────────────────────────┘                             └──────────────────────────────┘
```

---

## Screenshots

Captured from the example Flask service ([`examples/flask_service/`](examples/flask_service/)) included in this repository:

### Inline Unhit-Line Highlights & Hints
![Inline unhit-line highlights and hints](docs/images/inline-hints.jpg)

### Unused Function CodeLens
![Unused function CodeLens](docs/images/codelens.png)

### Hover Details (Fleet Coverage & Observation Window)
![Hover details showing fleet coverage and observation window](docs/images/hover-tooltip.png)

### Searchable Summary List (Click Status Bar to Jump to Code)
![Searchable QuickPick summary list](docs/images/quickpick-summary.png)

### Status Bar Indicator
![Status bar indicator](docs/images/status-bar.png)

## Demo
https://github.com/user-attachments/assets/5f95ae62-5b93-4810-af76-4a604fb824ca



---

## Onboarding: Installing in Your Service

### 1. Install the Python Package (`deadtrace`)

Any Python 3.12+ service can install `deadtrace` directly from GitHub without PyPI:

```bash
# Core package (zero runtime dependencies)
pip install "git+https://github.com/nivasbdgl/DeadCodeTracer-Python.git#subdirectory=python"

# Or pin a specific release tag / commit
pip install "git+https://github.com/nivasbdgl/DeadCodeTracer-Python.git@v0.1.0#subdirectory=python"

# With uv
uv add "deadtrace @ git+https://github.com/nivasbdgl/DeadCodeTracer-Python.git#subdirectory=python"
```

In **`requirements.txt`**:
```text
deadtrace @ git+https://github.com/nivasbdgl/DeadCodeTracer-Python.git@main#subdirectory=python
```

In **`pyproject.toml`**:
```toml
dependencies = [
    "deadtrace @ git+https://github.com/nivasbdgl/DeadCodeTracer-Python.git@main#subdirectory=python",
]
```

*(If you are developing locally from a cloned repo: `pip install -e ./python`.)*

### 2. Wire `deadtrace` into Your Service (2 Lines)

#### Flask / FastAPI Mode (`/_deadtrace`)

```python
from flask import Flask
from deadtrace import attach_flask

app = Flask(__name__)
attach_flask(app, auth_token="your-secret-token")  # exposes GET /_deadtrace
```

For FastAPI:

```python
from fastapi import FastAPI
from deadtrace import attach_fastapi

app = FastAPI()
attach_fastapi(app, auth_token="your-secret-token")
```

#### File / Worker Mode (`deadtrace_report.json`)

```python
from deadtrace import DeadCodeTracker, FileExporter

tracker = DeadCodeTracker(app_root=".", track_lines=True, mode="file")
exporter = FileExporter(tracker, output_path="deadtrace_report.json", interval_seconds=30.0)

tracker.start()
exporter.start()
```

#### Production `git_sha` Resolution
In production containers where `.git` is often stripped, `DeadCodeTracker` resolves `source.git_sha` in this order:
1. Explicit `DeadCodeTracker(git_sha=...)` / `attach_flask(..., git_sha=...)`
2. Environment variables: `DEADTRACE_GIT_SHA`, `GIT_SHA`, `GITHUB_SHA`, `CI_COMMIT_SHA`, `RENDER_GIT_COMMIT`, `HEROKU_SLUG_COMMIT`, `VERCEL_GIT_COMMIT_SHA`
3. Local `.git/HEAD` or `git rev-parse HEAD` fallback

Example in a `Dockerfile`:
```dockerfile
ARG GIT_SHA
ENV DEADTRACE_GIT_SHA=${GIT_SHA}
```

---

### 3. Install & Configure the IDE Extension (VS Code / Antigravity)

> **Note:** No `.vsix` is pre-built in the repo yet—either package it locally from `extension/` (Option A) or run it in an Extension Development Host (Option B).

#### Option A: Package & Install as `.vsix`

Run these commands from the `extension/` directory:

```bash
cd extension
npm install
npm run compile
npx @vscode/vsce package   # generates extension/deadtrace-0.1.0.vsix
```

Then install the generated `.vsix` (still inside `extension/`, or pass the full path to `deadtrace-0.1.0.vsix`):

```bash
# VS Code
code --install-extension deadtrace-0.1.0.vsix

# Google Antigravity IDE:
# Open Extensions (Cmd+Shift+X) -> "..." menu -> "Install from VSIX..." -> select extension/deadtrace-0.1.0.vsix
# (Or if the Antigravity IDE CLI is on your PATH: antigravity --install-extension deadtrace-0.1.0.vsix)
```

#### Option B: Run Without Packaging (Local Dev)

```bash
cd extension
npm install
npm run compile
```

Open the `extension/` folder in VS Code or Antigravity and press **`F5`** to launch an Extension Development Host window with DeadTrace loaded.

#### Settings
- `deadtrace.workflow`: `"flask-multi-ip"` | `"on-demand-files"`
- `deadtrace.flaskEndpoints`: `["http://10.0.1.11:5000/_deadtrace", "http://10.0.1.12:5000/_deadtrace"]`
- `deadtrace.authToken`: Optional Bearer token
- `deadtrace.reportSources`: Local paths or URLs for on-demand file merging
- `deadtrace.refreshIntervalSeconds`: Polling interval (default `30`)
- `deadtrace.showInlineHints`: Show muted inline hints on unobserved lines (default `true`)
- `deadtrace.remoteRoot`: Optional remote container path prefix to strip when mapping to local workspace files

#### Commands
- `DeadTrace: Refresh Flask Nodes`
- `DeadTrace: Fetch & Merge Reports`
- `DeadTrace: Clear Decorations`
- `DeadTrace: Show Runtime Coverage Summary`

---

## Unified Report Contract (Schema v1)

```json
{
  "schema_version": 1,
  "started_at": "2026-11-27T14:30:00Z",
  "generated_at": "2026-11-27T16:44:00Z",
  "uptime_seconds": 8040.125,
  "source": {
    "mode": "http",
    "host": "10.0.1.11",
    "pid": 1234,
    "git_sha": "abc1234"
  },
  "unused_functions": [
    {
      "file": "billing/legacy.py",
      "function": "old_discount_rule",
      "start_line": 10,
      "end_line": 28
    }
  ],
  "partially_used_functions": [
    {
      "file": "billing/discounts.py",
      "function": "calculate_discount",
      "start_line": 11,
      "end_line": 25,
      "unused_lines": [15, 16]
    }
  ]
}
```

---

## Guardrails & Caveats

- **Unobserved ≠ Dead**: Short observation windows or recently restarted processes may miss seasonal, admin, or rare error-handling paths. Always check the observation window (`started_at` → `generated_at`) before deleting code.
- **Python 3.12+ Required**: `sys.monitoring` is only available in Python 3.12+. On older interpreters, `DeadCodeTracker(..., safe_mode=True)` logs a warning and becomes a no-op.
- **Profiler Conflicts**: Only one tool can claim a given `sys.monitoring` tool ID at a time; DeadTrace probes free IDs cleanly without crashing the host app.
- **Protect `/_deadtrace` in Production**: Always configure `auth_token` and/or restrict `/_deadtrace` to internal networks/VPNs in production.

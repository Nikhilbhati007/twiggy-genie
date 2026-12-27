# Twiggy Genie

[![CI](https://github.com/Nikhilbhati007/twiggy-genie/actions/workflows/ci.yml/badge.svg)](https://github.com/Nikhilbhati007/twiggy-genie/actions/workflows/ci.yml)

**Twiggy Genie** is an AI-powered food-ordering web app and MCP server built with FastAPI, Python MCP SDK v2 (`mcp>=2,<3`), Next.js, and Postgres (Neon) / SQLite.  
Users can discover food, manage a cart, preview orders, and track or cancel orders in English or Hinglish — either through the Genie chat UI or from any Streamable HTTP MCP client. The AI suggests actions, while deterministic Python and database rules enforce diet, allergen, budget, open-hours, and confirmation safety.

## Live Links

- **Frontend (Vercel):** https://twiggy-genie-psi-ten.vercel.app
- **Backend API (Render):** https://twiggy-genie-backend-udxk.onrender.com (`/`, `/health`, `/docs`)
- **MCP Endpoint (Streamable HTTP):** `https://twiggy-genie-backend-udxk.onrender.com/mcp`
- **Demo Video (YouTube):** https://youtu.be/eT5pqBKmRUc

> **Cold-start note:** The backend runs on Render's free tier and sleeps after idle time. The first request after sleeping can take ~30–50 seconds — open `/health` once before testing.

Related docs: [ARCHITECTURE.md](ARCHITECTURE.md) · [docs/API.md](docs/API.md) · [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) · [evals/LIVE_BENCHMARK.md](evals/LIVE_BENCHMARK.md) · [evals/failure_log.md](evals/failure_log.md)

---

## Local Setup

### 1. Configure `.env`

Copy `.env.example` to `.env` at the repo root and fill in your values (never commit `.env`):

```powershell
Copy-Item .env.example .env
```

Variables in `.env.example`:

| Variable | Purpose |
| :--- | :--- |
| `DATABASE_URL` | Postgres connection string (Neon) or `sqlite:///./twiggy_dev.db` for local dev |
| `LLM_PROVIDER` | Primary provider: `gemini` or `groq` |
| `GEMINI_API_KEY` | Google Gemini API key (required for live Genie chat / Gemini evals) |
| `GEMINI_MODEL` | Default: `gemini-2.5-flash` |
| `GROQ_API_KEY` | Groq API key (optional failover or Groq evals) |
| `GROQ_MODEL` | Default: `openai/gpt-oss-120b` |
| `TOKEN_TTL_DAYS` | Bearer token lifetime in days (default: `30`) |
| `EVAL_ADMIN_SECRET` | Optional `X-Eval-Secret` header guard on `/api/eval/token` (**leave unset** for grading) |
| `CORS_ORIGINS` | Allowed frontend origins, comma-separated (e.g. `http://localhost:3000`) |
| `NEXT_PUBLIC_API_URL` | Backend base URL used by Next.js (e.g. `http://localhost:8000`) |

### 2. Run the Backend & Seed Data

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
Push-Location backend
.\.venv\Scripts\python.exe -m seed.seed_db --if-empty
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Seeding loads 120 restaurants (`R001`–`R120`, 20 in each of 6 cities: `Bengaluru`, `Chennai`, `Delhi`, `Hyderabad`, `Mumbai`, `Pune`) and 3,000 dishes (`D0001`–`D3000`).

### 3. Run the Frontend

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

Open `http://localhost:3000`.

---

## Test Logins

Dedicated throwaway reviewer-only account (do not reuse this password elsewhere):

| Email | Password | Profile |
| :--- | :--- | :--- |
| `eatterfood456@gmail.com` | `123456` | Pune, `veg`, allergens: `egg`, budget: `₹500` |

You can also test instantly without signing in:

- **Web App (no signup):** Go to https://twiggy-genie-psi-ten.vercel.app/auth and click **Try Live Demo (No Signup)**. This calls `POST /auth/demo` and creates a fresh isolated `@demo.twiggy.local` sandbox account (`is_eval=true`) with simulated past orders and an optional **Sim 1 PM IST** toggle. That domain is blocked from `/auth/signup` and `/api/eval/token` (`403`).
- **MCP / API reviewers:** Mint a fresh isolated user token via `POST /api/eval/token` (see below).

---

## Getting an Eval Token & Connecting an MCP Client

### 1. Mint a fresh eval token

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "city": "Bengaluru",
    "address": "100 Feet Road, Indiranagar",
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 600
  }'
```

Omit `email` so each call creates a fresh isolated `is_eval=true` user. Passing an existing account's email returns `403`.

### 2. Connect an external MCP client

- **URL:** `http://127.0.0.1:8000/mcp` (or `https://twiggy-genie-backend-udxk.onrender.com/mcp`)
- **Transport:** Streamable HTTP (`stateless_http=True`, `json_response=True`)
- **Auth header:** `Authorization: Bearer <token>`
- **Tools (8):** `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

See [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) for MCP Inspector / Claude Desktop instructions.

Quick smoke checks:

```powershell
# Local or remote full MCP smoke check
backend\.venv\Scripts\python.exe backend\scripts\verify_mcp_remote.py --base-url http://127.0.0.1:8000

# Zero-dependency live smoke check against Render
python backend/scripts/check_live.py
```

---

## Feature Status

Only features backed by code **and** an automated test in `backend/tests/` are marked **working**.

| Feature | Status | Evidence / Notes |
| :--- | :--- | :--- |
| Auth, Argon2 passwords, SHA-256 revocable tokens, user isolation | **working** | `test_phase1_auth.py`, `test_safety_and_auth_fixes.py`, `test_mcp_security_and_concurrency.py` |
| Strict city/diet/allergen/IST open-hours/budget policy | **working** | `test_phase2_policy_and_commerce.py`, `test_safety_and_auth_fixes.py` (6 cities, `nuts` → `peanut` + `tree_nut`, overnight hours) |
| Atomic order preview, `confirmation_id` locks, cancel, concurrent placement | **working** | `test_phase2_policy_and_commerce.py`, `test_mcp_security_and_concurrency.py` |
| Usual order reorder (`G2`) | **working** | `test_phase5_genie_and_usuals.py` |
| Order tracking (`G3`) | **partial** | Backend computes status from `placed_at` with `track_order` / `cancel_order` (`test_phase2_policy_and_commerce.py`); `/orders` polls every 5s via `setInterval` instead of pushing updates into chat over SSE/WebSocket |
| MCP server (`/mcp`, 8 typed tools, Pydantic output schemas, auth) | **working** | `test_phase3_mcp.py`, `test_mcp_security_and_concurrency.py`, `backend/scripts/check_live.py` |
| External MCP GUI clients (MCP Inspector / Claude Desktop) | **partial (manual only)** | **MCP Inspector** (`MCP 2025-11-25`, Streamable HTTP) verified live end-to-end on Render `/mcp`: `search_restaurants` → `add_to_cart` (`D2114`, ₹272) → `preview_order` → `place_order` (`ORD-72A4A415806F`, `PLACED`) → `track_order`; **Claude Desktop** GUI untested |
| Genie agent loop, `/chat/stream` SSE, Gemini 3 `thoughtSignature`, error handling | **working** | `test_live_llm_and_streaming.py`, `test_multi_turn_constraints.py`, `test_six_reported_fixes.py` |
| Hinglish parsing (allergens, budgets, spice, clarifications, confirmations) | **working** | `test_phase7_hinglish.py`, `test_six_reported_fixes.py` |
| Recommendation diagnostics & content-based safe dish recommender | **working** | `test_recommendation_flow.py`, `test_recommender.py` |
| Sandbox Demo Mode (`POST /auth/demo` + sandbox-only `simulate_daytime`) | **working** | `test_phase1_auth.py`, `test_failover_ratelimit_and_demo_clock.py` |
| Rate limiting (`SlidingWindowLimiter`), failover (`FailoverLLMClient`), telemetry (`GET /metrics/summary`) | **working** | `test_failover_ratelimit_and_demo_clock.py`, `test_telemetry_and_metrics.py` |
| Shared-link Group Ordering API (`/groups`, strictest diet + allergen union) | **working** | `test_group_ordering.py` (checks `status == "OPEN"` on join/add/checkout; unauthenticated share-link view/join/add by design, see ARCHITECTURE.md) |
| Group Ordering UI (`/group`, `/group/[code]`) | **partial (manual only)** | Implemented in `frontend/src/app/group/` and manually verified live; no automated frontend test |
| Voice ordering (`en-IN` Web Speech API mic button) | **partial (manual only)** | Implemented in `frontend/src/components/chat/ChatInput.tsx` and manually verified live; browser-only, no automated test |
| Next.js web UI (`/`, `/auth`, `/explore`, `/favourites`, `/orders`, `/profile`, `/monitoring`) | **partial (manual only)** | Manually verified end-to-end live (desktop & mobile) after key/DB rotation; no automated frontend/E2E tests in repo |
| Live LLM eval — Gemini (`gemini-2.5-flash`, 60 cases) | **working** | `evals/gemini_live_report.json`: `56/60 (93.3%)`, `0` violations |
| Live LLM eval — Groq (`openai/gpt-oss-120b`, 60 cases) | **partial** | Hit free-tier `8,000 TPM` limit around `I05`; see `evals/LIVE_BENCHMARK.md` |
| Demo video & screenshots | **partial** | Demo video linked (https://youtu.be/eT5pqBKmRUc) and MCP Inspector screenshots committed under `docs/screenshots/`; web UI dashboard/cart/tracking screenshots not yet added |

---

## AI Usage Log

| Tool / Model | What it did | What I checked / verified myself |
| :--- | :--- | :--- |
| **Antigravity (coding assistant)** | Helped scaffold and edit the FastAPI backend, MCP server, Next.js frontend, tests, deployment config, and docs | Ran `pytest` (`44 passed`), `check_live.py` (`5/5`), live `verify_mcp_remote.py`, live MCP Inspector (`search_restaurants`), and end-to-end live app checks on desktop & mobile |
| **Claude & ChatGPT** | Code review, security/safety critique, UI/architecture recommendations, and submission review | Fixed reported bugs (auth/signup guard, confirmation gate, group checkout `OPEN` check, doc accuracy), re-tested, and rotated Neon DB password & API keys |
| **Google Gemini (`gemini-2.5-flash`) & Groq (`openai/gpt-oss-120b`)** | Runtime LLM tool-calling in Genie and live eval benchmarks (`56/60` Gemini, partial Groq due to free-tier TPM limit) | Reviewed live eval reports for `0` allergen/diet violations, kept mock vs. live results separate, and verified rotated live key end-to-end |

---

## Tests & Evaluations

### Run backend tests

```powershell
backend\.venv\Scripts\pytest.exe -v backend\tests\
```

**Latest run:** `44 passed in 43.08s` (Python 3.14.7, pytest 9.2.0, `test_phase6_evals_and_adversarial.py` writes to `tmp_path` so it does not overwrite checked-in eval reports).

### Run evaluations

```powershell
# Offline deterministic harness (NOT a real LLM score)
backend\.venv\Scripts\python.exe evals\run_evals.py

# Real LLM evaluation (requires GEMINI_API_KEY or GROQ_API_KEY in .env)
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live --provider gemini --delay 2 --output evals\gemini_live_report.json
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live --provider groq --delay 15 --output evals\groq_live_report.json
```

### Results (Mock and Live Kept Separate)

> Mock-mode numbers come from a deterministic planner (`EvalToolPlannerLLM`) over the real `/mcp` server and database. Do **not** compare them as real LLM accuracy.

| Metric | Mock baseline (`evals/latest_report.json`) | Live Gemini (`evals/gemini_live_report.json`) | Live Groq (`evals/LIVE_BENCHMARK.md`) |
| :--- | :---: | :---: | :---: |
| Model | `EvalToolPlannerLLM` | `gemini-2.5-flash` | `openai/gpt-oss-120b` |
| Cases | `60` (`40` intents + `20` held-out) | `60` (`40` intents + `20` held-out) | Partial (stopped by free-tier `8,000 TPM`) |
| Task success | `60/60 (100.0%)` | `56/60 (93.3%)` | `untested` (full 60) |
| Constraint / Allergen / Diet violations | `0 / 0 / 0` | `0 / 0 / 0` | `0` on completed cases |
| Confirmation compliance | `100.0%` | `100.0%` | `untested` (full 60) |
| Clarification accuracy | `100.0%` | `96.7%` | `untested` (full 60) |
| Adversarial & quirk checks | `17/17` | `17/17` | `untested` (full 60) |
| Avg tool calls / Avg latency | `2.77` / `364.0 ms` | `1.73` / `4,306.3 ms` | `~2,135 ms` single turn |
| Total cost (est. list price) | `$0.009248` | `$0.05003` | `$0.000438` single turn |

**Honest failed cases in Live Gemini (`56/60`):**
- `I17`: transient `Gemini network error: Server disconnected without sending a response.` (`0` tool calls, `0` violations)
- `H14`, `H15`, `H16` (`held_out_multi_turn`): clarification/specific check misses (`0` constraint violations)

See [ARCHITECTURE.md](ARCHITECTURE.md) for a real live-run agent bug and fix (`GeminiLLMClient` `"function"` role error), and [evals/failure_log.md](evals/failure_log.md) for the offline mock-planner failure log (`I05`).

---

## Deployment

- **Backend:** Render Blueprint ([render.yaml](render.yaml)) or container ([backend/Dockerfile](backend/Dockerfile) / [backend/Procfile](backend/Procfile)) with Neon Postgres.
- **Frontend:** Vercel project rooted at `frontend/` with `NEXT_PUBLIC_API_URL` pointing at the backend URL.
- **CI:** GitHub Actions ([.github/workflows/ci.yml](.github/workflows/ci.yml)) runs `pytest -v backend/tests/` on every push and pull request to `main`.

---

## Screenshots & Demo Video

- **Demo Video (YouTube):** https://youtu.be/eT5pqBKmRUc
- **MCP Inspector connected to live Render `/mcp`:**

![MCP Inspector connected to Twiggy Genie](docs/screenshots/mcp-inspector-connected.png)

- **`search_restaurants` typed tool schema in MCP Inspector:**

![MCP Inspector search_restaurants tool](docs/screenshots/mcp-inspector-search.png)

---

## Known Limitations & Security Notes

- **Simulated demo only:** Uses synthetic dataset records (no real restaurants, payments, or customer PII). There is no formal privacy or data-retention policy — do not enter real personal information.
- **Open `/api/eval/token` endpoint:** Intentionally open when `EVAL_ADMIN_SECRET` is unset so evaluators can mint isolated test tokens. Set `EVAL_ADMIN_SECRET` to restrict it outside grading.
- **Single-instance in-memory state:** `SlidingWindowLimiter` (per-IP/per-user rate limiting) and `SessionStore` (Genie chat state) live in process memory, reset on restart, and are not shared across multiple workers.
- **External MCP trust boundary:** Inside Genie, Python blocks `place_order` until a separate confirmation turn. Direct external MCP clients without `elicitation` support can call `preview_order` and `place_order` back-to-back without human approval.
- **Unauthenticated share-link group endpoints:** `GET /groups/{code}`, `/join`, and `/items` require no login by design so friends can join via link; only the host can create or check out a group order.
- **Public reviewer login:** `eatterfood456@gmail.com` uses a throwaway password strictly for reviewing this demo. Do not reuse passwords or put personal credentials in the repo.
- **Render free-tier cold start:** Sleeps after idle time (~30–50s wake on the first request).

# Twiggy Genie

**Order food in plain language (English or Hinglish) via Genie or any MCP client.**  
The AI can suggest anything, while deterministic Python and database rules enforce what may be added or ordered.

### Live Deployment
- **Web App (Vercel)**: https://twiggy-genie-psi-ten.vercel.app
- **API & Docs (Render)**: https://twiggy-genie-backend-udxk.onrender.com (`/docs`, `/health`)
- **MCP Endpoint (Streamable HTTP)**: `https://twiggy-genie-backend-udxk.onrender.com/mcp`
- **Database**: Neon Postgres (`aws-us-east-1`, 120 restaurants & 3,000 dishes)

> **Cold-start note**: The backend runs on Render's free tier, which sleeps after ~15 minutes of inactivity. The first request after idle takes ~30–50s to wake — warm up `/health` before testing if needed.

### Zero-Dependency Live Smoke Check

```bash
python backend/scripts/check_live.py
```

Verifies `/api/eval/token` isolation (distinct tokens per call), all 8 MCP tools via JSON-RPC `tools/list`, fake-token rejection (`401`), and refusal of a fabricated `confirmation_id`.

### Screenshots & Demo Video

- *Add screenshots of the web dashboard, `GENIE ACTIVITY` trace, `/monitoring`, and MCP Inspector connected to `/mcp` here.*
- *Add your 60–90s demo video link here.*

```mermaid
flowchart LR
    U["Browser (Next.js)"] -->|"/chat/stream (SSE) + REST"| API["FastAPI Backend"]
    C["External MCP Client"] -->|"/mcp (Streamable HTTP)"| API
    API --> SVC["Services + Deterministic Policy Engine"]
    SVC --> DB[("Neon Postgres / SQLite")]
```

See [ARCHITECTURE.md](ARCHITECTURE.md) for the full system and confirmation sequence diagrams, [docs/API.md](docs/API.md) for the REST & MCP API reference, [docs/MCP_INTEGRATION.md](docs/MCP_INTEGRATION.md) for MCP Inspector / Claude Desktop setup, and [evals/LIVE_BENCHMARK.md](evals/LIVE_BENCHMARK.md) for honest mock vs. live Gemini/Groq results.

### Database ER Diagram

```mermaid
erDiagram
    USERS ||--o{ TOKENS : owns
    USERS ||--o| CARTS : has
    USERS ||--o{ PREVIEWS : creates
    USERS ||--o{ ORDERS : places
    USERS ||--o{ TELEMETRY_EVENTS : logs
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ CARTS : holds
    RESTAURANTS ||--o{ ORDERS : fulfills
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : references
    PREVIEWS ||--o| ORDERS : locks
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : snapshot
```

---

## Project Status Matrix

| Area | Status | Details |
| :--- | :--- | :--- |
| Commerce backend, policy engine, auth & isolation | **Implemented & verified** | Argon2 + SHA-256 revocable tokens, strict city validation (6 dataset cities), `veg`/`jain`/`eggetarian`/`nonveg`, allergen normalization (`peanuts` → `peanut`, `nuts` → `peanut` + `tree_nut`), IST normal & overnight hours, atomic race-safe `place_order` / `cancel_order` |
| Streamable HTTP MCP server (`/mcp`, 8 typed tools) | **Implemented & verified** | `mcp>=2,<3` with Pydantic input & output schemas (`structured_output=True`), token revocation (`401`), cross-user isolation, optional `ctx.elicit(...)` |
| Genie agent + real-time `/chat/stream` SSE | **Implemented & verified (offline)** | Hand-written MCP tool loop, Gemini 3 `thoughtSignature` preservation, Groq `openai/gpt-oss-120b` default, `LLMProviderError` mapping, two-turn `> ₹2,000` confirmation, strict edit rejection (`"yes, but make it 8"`), pre-existing cart session-allergen blocking |
| Next.js + Tailwind web UI (`G1`, `G2`, `G3`) | **Implemented & verified** | `/auth`, `/profile`, `/` (live MCP tool timeline, backend-synced cart, usual order card, live mini order status), `/orders` (live tracking + cancel), `icon.svg`, form labels |
| Hinglish support bonus | **Implemented & verified (offline)** | English/Hinglish allergen, budget, spice, clarification, and confirmation patterns |
| Offline eval harness (`--mode mock`) | **Completed (baseline only)** | `60/60` deterministic planner baseline over real `/mcp` + DB (`0` violations, `17/17` adversarial checks) — **not a real LLM score** |
| **Live LLM eval (`--mode live`)** | **Completed (`gemini-2.5-flash`)** | **`56/60 (93.3%)`**, `0` constraint violations, `100.0%` confirmation compliance, `96.7%` clarification accuracy, `17/17` adversarial, `$0.05003` total ([LIVE_BENCHMARK.md](evals/LIVE_BENCHMARK.md)) |
| **Cloud hosting (Neon, Render, Vercel)** | **Deployed & live** | Neon Postgres (`aws-us-east-1`), Render FastAPI + `/mcp`, Vercel Next.js frontend |
| **Screenshots & demo video** | **Pending** | Capture after live LLM key + hosted deployment are connected |
| Voice & group ordering | **Deferred** | Intentionally deferred until live eval & deployment are complete |

---

## Bonus Features (Working Live)

1. **Hinglish Support**: Understands English & Hinglish allergies (*"Mujhe peanut se allergy hai"*), budgets (*"₹250 ke andar"*), spice (*"teekha"*), clarifications, and confirmations (*"haan ji"*, *"haan, order kar do"*).
2. **Your Usual / Reorder (`G2`)**: Ranks past non-cancelled orders by recency & frequency and re-checks every dish against current diet, allergen, price, and open-hours rules before adding to cart.
3. **Recruiter Sandbox Demo Mode (`POST /auth/demo`)**: One-click **"Try Live Demo (No Signup)"** button creates an isolated account pre-seeded with 2 simulated past orders plus a sandbox-only **Sim 1 PM IST** toggle for late-night demos.
4. **Live `GENIE ACTIVITY` MCP Tool Timeline**: Streams every MCP call with status, args, expandable JSON output, and real per-tool `duration_ms`.
5. **Observability & `/monitoring` Dashboard**: `X-Request-ID` request tracing, structured JSON telemetry (`telemetry_events`), user-isolated `GET /metrics/summary`, LLM token/cost breakdown, and automatic **Groq ↔ Gemini failover** on `429`/`503`.
6. **Content-Based Safe Dish Recommender**: Weighted ranking (rating, cuisine affinity, budget fit, spice alignment, ETA) applied strictly *after* hard diet/allergen/open-hours filtering, surfacing `match_reason` badges on dish cards.
7. **Voice Ordering (`en-IN` / Hinglish)**: Browser Web Speech API mic button inside the chat composer feeding straight into the exact same Genie + policy + confirmation gate.
8. **Shared-Link Group Ordering (`/group` & `/group/[code]`)**: Create a shareable group cart where friends join without signing up; enforces the **strictest diet intersection** and **union of all member allergens** before transferring verified items to the host's cart for standard preview & confirmation.

---

## Core Safety Guarantees

- **Diet enforcement**: `veg` (veg only), `jain` (veg + `jain_friendly`), `eggetarian` (veg + `egg`), `nonveg` (all).
- **Allergen blocking**: Normalizes `"peanuts"` → `"peanut"`, expands `"nuts"` → `"peanut"` + `"tree_nut"`, rejects unknown allergens, blocks any overlap (including dishes already in the cart when mentioned mid-session), and offers to save session allergens to your profile.
- **Open-hours check (IST)**: Rejects closed restaurants (`is_open = false` or outside `open_hours` in IST, including overnight spans like `18:00-02:00`).
- **Budget & high-value confirmation**: Filters search by stated request limits, enforces limits on `preview_order` / `place_order`, warns when exceeding profile budget, and **always requires a second confirmation above ₹2,000**.
- **Prompt-injection isolation**: Restaurant `description` fields (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`) are omitted from all MCP/agent outputs, and no tool can change the user's delivery address.
- **Token-only identity**: `user_id` comes strictly from the bearer token, never from tool arguments.
- **Atomic, race-safe order flow**: `preview_order` creates a 5-minute `confirmation_id` tied to `(user_id, cart_hash, address)`. `place_order` validates owner, expiry, reuse, hash match (including dish prices), open status, and policy, then atomically claims `previews.used_at` in a single DB transaction.

---

## Local Setup (Reproducible)

### 1. Environment Variables

Copy `.env.example` to `.env` at the repo root:

```powershell
Copy-Item .env.example .env
```

- `DATABASE_URL` — Neon Postgres (`postgresql+psycopg://...`) or `sqlite:///./twiggy_dev.db` for local dev
- `LLM_PROVIDER` — `gemini` or `groq`
- `GEMINI_API_KEY` / `GROQ_API_KEY` — your live API key (required for `/chat` and `--mode live` evals)
- `EVAL_ADMIN_SECRET` — **leave unset** for grading (`X-Eval-Secret` is only enforced if set)
- `CORS_ORIGINS` — e.g. `http://localhost:3000`
- `NEXT_PUBLIC_API_URL` — backend URL for Next.js (e.g. `http://127.0.0.1:8000`)

### 2. Backend Setup & Seeding

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
Push-Location backend
.\.venv\Scripts\python.exe -m seed.seed_db --if-empty
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Seeds **120** restaurants (`R001`–`R120`) and **3,000** dishes (`D0001`–`D3000`) with original IDs preserved.

### 3. Frontend Setup

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

Open `http://localhost:3000`.

---

## Getting a Test / Eval Token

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

Omit `email` so each call creates a fresh isolated `is_eval=true` account. Passing an existing account's email returns `403`.

---

## Connecting an External MCP Client

- **Endpoint**: `http://127.0.0.1:8000/mcp` (or `https://<your-backend-url>/mcp`)
- **Transport**: Streamable HTTP (stateless JSON-RPC)
- **Header**: `Authorization: Bearer <token>`
- **Tools**: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

Run the end-to-end MCP smoke check against any local or public URL:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\verify_mcp_remote.py --base-url http://127.0.0.1:8000
```

> **Known limitation (outside MCP clients)**: Inside Genie, Python code blocks `place_order` until a subsequent human turn confirms (two turns above `₹2,000`). On direct external MCP calls, a valid `confirmation_id` proves a preview happened—not that a human personally approved it (an outside model could call `preview_order` and `place_order` back-to-back). Where an external client advertises MCP `elicitation`, `place_order` requests interactive confirmation via `ctx.elicit(...)`.

---

## Tests & Evaluation

Run all unit, integration, concurrency, MCP security, revocation, streaming, and Hinglish tests:

```powershell
backend\.venv\Scripts\pytest.exe -v backend\tests\
```

Reproduce the evaluation report (`40` intents + `20` held-out cases + `17` adversarial & quirk checks):

```powershell
# Offline deterministic harness baseline (NOT a real LLM score)
backend\.venv\Scripts\python.exe evals\run_evals.py

# Real LLM evaluation (requires GEMINI_API_KEY or GROQ_API_KEY in .env)
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live
```

### Benchmark Results

> **Important**: Only `--mode mock` has been executed in this environment because no live LLM API key is configured. Do not treat mock-mode numbers as real-world LLM accuracy.

| Metric | `--mode mock` (offline harness) | `--mode live` (real LLM) |
| :--- | :--- | :--- |
| Cases evaluated | `60` (`40` `intents.json` + `20` `held_out.json`) | `60` |
| Task success | `60/60 (100.0%)` | *Pending API key* |
| Total constraint violations | `0` | *Pending API key* |
| Allergen / Diet violations | `0` / `0` | *Pending API key* |
| Confirmation compliance | `100.0%` | *Pending API key* |
| Clarification accuracy | `100.0%` | *Pending API key* |
| Avg tool calls / latency | `2.77` / `253.1 ms` | *Pending API key* |
| Estimated list-price cost | `$0.009248` | *Pending API key* |
| Adversarial & dataset quirks | `17/17 passed` | *Pending API key* |

See [evals/failure_log.md](evals/failure_log.md) for the first-run failure analysis (`I05`).

---

## Deployment

- **Backend**: Deploy `backend/` to **Render** ([render.yaml](render.yaml)) or **Railway** ([backend/Dockerfile](backend/Dockerfile) / [backend/Procfile](backend/Procfile)) backed by **Neon Postgres**.
- **Frontend**: Deploy `frontend/` to **Vercel** with `NEXT_PUBLIC_API_URL` set to your deployed backend URL.

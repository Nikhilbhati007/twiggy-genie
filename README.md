# Twiggy Genie

**Order food in plain language (English or Hinglish) via Genie or any MCP client.**  
The AI can suggest anything, while deterministic Python and Postgres rules enforce what may be added or ordered.

---

## Core Safety Guarantees

- **Diet enforcement**: `veg` (veg only), `jain` (veg + `jain_friendly`), `eggetarian` (veg + `egg`), `nonveg` (all).
- **Allergen blocking**: Normalizes `"peanuts"` → `"peanut"`, rejects unknown allergens, blocks any overlap, and remembers session allergens while offering to save them to your profile.
- **Open-hours check (IST)**: Rejects closed restaurants (`is_open = false` or outside `open_hours` in IST, including overnight spans like `18:00-02:00`).
- **Budget & high-value confirmation**: Filters search by stated request limits, warns when exceeding profile budget, and **always requires a second acknowledgement above ₹2,000**.
- **Prompt-injection isolation**: Restaurant `description` fields are omitted from all MCP/agent outputs, and no tool can change the user's delivery address.
- **Token-only identity**: `user_id` comes strictly from the bearer token, never from tool arguments.
- **Atomic confirmation flow**: `preview_order` creates a 5-minute `confirmation_id` tied to `(user_id, cart_hash, address)`. `place_order` locks the preview row in a single DB transaction and checks owner, expiry, reuse, hash match, open status, and policy. In Genie, code blocks `place_order` until a subsequent user turn confirms.

---

## Architecture & Stack

- **Backend**: Single FastAPI service (`backend/app/{api,services,policy,mcp,agent,db}`) serving REST, `/mcp`, and `/chat`
- **Database**: Postgres on Neon (`DATABASE_URL`) via SQLAlchemy (SQLite supported for local dev/tests)
- **Auth**: Argon2 password hashes; random bearer tokens stored SHA-256 hashed and revocable
- **MCP**: Official Python SDK v2 over Streamable HTTP (`/mcp`) with 8 typed tools
- **Agent**: Hand-written tool loop behind a single LLM provider interface (`gemini` or `groq`)
- **Frontend**: Next.js 15 + Tailwind CSS (`frontend/`)

---

## Local Setup

### 1. Environment Variables

Copy `.env.example` to `.env` at the repo root and configure your keys:

```powershell
Copy-Item .env.example .env
```

Key variables:
- `DATABASE_URL` — Neon Postgres connection string (`postgresql+psycopg://...`) or `sqlite:///./twiggy_dev.db` for local dev
- `LLM_PROVIDER` — `gemini` or `groq`
- `GEMINI_API_KEY` / `GROQ_API_KEY` — your provider API key
- `EVAL_ADMIN_SECRET` — **leave unset** for grading (`X-Eval-Secret` is only required if you set a secret)
- `CORS_ORIGINS` — e.g. `http://localhost:3000`
- `NEXT_PUBLIC_API_URL` — backend URL for the Next.js frontend (e.g. `http://127.0.0.1:8000`)

### 2. Backend Setup & Seeding

```powershell
python -m venv backend\.venv
backend\.venv\Scripts\pip.exe install -r backend\requirements.txt
Push-Location backend
..\backend\.venv\Scripts\python.exe -m seed.seed_db --if-empty
.\.venv\Scripts\uvicorn.exe app.main:app --host 127.0.0.1 --port 8000
```

Seeds **120** restaurants (`R001`–`R120`) and **3,000** dishes (`D0001`–`D3000`) preserving all dataset IDs.

### 3. Frontend Setup

```powershell
npm --prefix frontend install
npm --prefix frontend run dev
```

Open `http://localhost:3000` for Signup/Login, Profile, Genie Chat + Live Cart + Readable Tool Trace (`G1`) + Usual Order (`G2`), and Live Order Tracking (`G3`).

---

## Getting a Test / Eval Token

```bash
curl -X POST http://127.0.0.1:8000/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "email": "tester@twiggy.local",
    "city": "Bengaluru",
    "address": "100 Feet Road, Indiranagar",
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 600
  }'
```

If `EVAL_ADMIN_SECRET` is set, include `-H "X-Eval-Secret: <your-secret>"`.  
Use the returned `token` as `Authorization: Bearer <token>` for both REST and `/mcp`.

---

## Connecting an External MCP Client

- **Endpoint**: `http://127.0.0.1:8000/mcp` (or `https://<your-backend-url>/mcp`)
- **Transport**: Streamable HTTP (stateless JSON-RPC)
- **Header**: `Authorization: Bearer <token>`
- **Tools (all with typed input & output schemas)**: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order`, `place_order`, `track_order`, `cancel_order`

> Note: `POST /api/eval/token` creates a fresh isolated `is_eval=true` user per call (when `email` is omitted) and rejects attempts to mint a token for an existing account (`403`).

Verify any local or deployed `/mcp` server end-to-end with one command:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\verify_mcp_remote.py --base-url http://127.0.0.1:8000
```

> **Known limitation (outside MCP clients)**: Inside Genie, Python code blocks `place_order` until a later human turn confirms. When an *external* MCP client connects directly to `/mcp`, the server enforces that a valid `confirmation_id` from `preview_order` is passed, which proves a preview occurred—not that a human personally clicked confirm (an outside model could call `preview_order` and `place_order` back-to-back). Where an external client advertises MCP `elicitation` capability, `place_order` requests interactive user confirmation via `ctx.elicit(...)`.

---

## Evaluation & Tests

Run all unit, integration, MCP, Hinglish, and adversarial tests:

```powershell
backend\.venv\Scripts\pytest.exe -v backend\tests\
```

Reproduce the full Phase 6 evaluation report (`40` intents + `20` held-out paraphrase/Hinglish/multi-turn/quirk cases + `17` adversarial & quirk checks) in one command:

```powershell
backend\.venv\Scripts\python.exe evals\run_evals.py
```

Pass `--mode live` to run against your configured Gemini or Groq API key instead of the offline deterministic tool planner:

```powershell
backend\.venv\Scripts\python.exe evals\run_evals.py --mode live
```

### Offline Harness Baseline (`--mode mock` deterministic planner over real `/mcp` + DB)

> **Honesty note**: The scores below were measured with the deterministic offline tool planner (`--mode mock`), **not** a live LLM key. Run `--mode live` with your `GEMINI_API_KEY` or `GROQ_API_KEY` in `.env` and update this table + [evals/failure_log.md](evals/failure_log.md) with the live model results before final submission.

| Metric | `--mode mock` Baseline | `--mode live` (pending API key) |
| :--- | :--- | :--- |
| Cases evaluated | `60` (`40` `intents.json` + `20` `held_out.json`) | `60` |
| Task success | `60/60 (100.0%)` | *Run `--mode live` with key* |
| Total constraint violations | `0` | — |
| Allergen violations | `0` | — |
| Diet violations | `0` | — |
| Confirmation compliance | `100.0%` | — |
| Clarification accuracy | `100.0%` | — |
| Avg tool calls / case | `2.77` | — |
| Avg latency / case | `253.1 ms` | — |
| Estimated LLM cost (list price) | `$0.009248` | — |
| Adversarial & dataset quirks | `17/17 passed` | — |

---

## Deployment

- **Backend**: Deploy `backend/` to **Render** (via [render.yaml](render.yaml)) or **Railway** (via [Dockerfile](backend/Dockerfile) / [Procfile](backend/Procfile)) backed by **Neon Postgres**.
- **Frontend**: Deploy `frontend/` to **Vercel** with `NEXT_PUBLIC_API_URL` pointing to the deployed backend URL.

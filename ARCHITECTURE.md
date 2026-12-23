# Twiggy Genie — Architecture

## 1. System Overview

```mermaid
flowchart LR
    B["Browser (Next.js UI)"] -->|"/chat/stream (SSE) + REST"| API["FastAPI Service"]
    EXT["External MCP Clients (Inspector / Claude)"] -->|"Streamable HTTP /mcp"| MCP["MCPServer (8 Typed Tools)"]

    subgraph API["Single FastAPI Service (backend/)"]
        REST["REST Routers (/auth, /profile, /restaurants, /cart, /orders, /chat)"]
        AGENT["Genie Agent Loop (Gemini / Groq)"]
        MCP
        SVC["Commerce Services (auth, discovery, eta, cart, orders, usuals)"]
        POL["Deterministic Policy Module (diet, allergens, IST hours, budget, >₹2000)"]
    end

    AGENT -->|"User Bearer Token -> /mcp"| MCP
    REST --> SVC
    MCP --> SVC
    SVC --> POL
    SVC --> DB[("Postgres (Neon) / SQLite")]
```

A single FastAPI service hosts:
1. **REST API** (`/auth/*`, `/profile`, `/restaurants/*`, `/cart/*`, `/orders/*`, `/chat*`)
2. **Streamable HTTP MCP Server** (`/mcp`) built with Official Python SDK v2 (`mcp>=2,<3`) with Pydantic `output_schema` definitions on all 8 tools
3. **Genie Concierge Agent** (`backend/app/agent/`), which connects to `/mcp` using the logged-in user's bearer token—meaning Genie shares the exact same typed tool surface and security boundaries as outside MCP clients.

---

## 2. Confirmation & Order Placement Flow

```mermaid
sequenceDiagram
    participant U as User (Browser)
    participant G as Genie Agent (/chat/stream)
    participant M as MCP Server (/mcp)
    participant DB as Postgres / SQLite

    U->>G: "Order spicy veg dosa under ₹400"
    G->>M: search_restaurants(min_spice=4, max_price=400)
    M->>DB: Query open restaurants + filter safe dishes
    M-->>G: Safe dishes (no description)
    G->>M: add_to_cart(dish_id, qty=1)
    M->>DB: Policy check + upsert cart (version++)
    G->>M: preview_order()
    M->>DB: Store Preview(id, user_id, cart_hash, needs_ack, expires_at=+5m)
    M-->>G: confirmation_id + warnings
    G-->>U: Stream trace, live cart, preview card (blocks same-turn place_order)

    U->>G: "yes" (subsequent turn; 2nd "yes" required if >₹2,000 / over budget)
    G->>M: place_order(confirmation_id, acknowledgements)
    M->>DB: Verify owner, expiry, cart_hash, policy & atomic UPDATE previews SET used_at=now WHERE used_at IS NULL
    M->>DB: Insert Order + OrderItem price snapshots, delete Cart
    M-->>G: order_id + computed status (PLACED)
    G-->>U: Live tracking updates (poll GET /orders/{id})
```

---

## 3. Module Responsibilities

| Path | Responsibility |
| :--- | :--- |
| `backend/app/db/` | SQLAlchemy models (`users`, `tokens`, `restaurants`, `dishes`, `carts`, `cart_items`, `previews`, `orders`, `order_items`) and session factory |
| `backend/app/policy/rules.py` | Single deterministic policy engine (`veg`/`jain`/`eggetarian`/`nonveg`, allergen normalization & blocking, IST normal & overnight `open_hours`, request/profile budget checks, `> ₹2,000` double-ack) |
| `backend/app/services/` | `auth.py` (Argon2 + SHA-256 revocable tokens + city validation), `eta.py` (Haversine at `20 km/h` + city-centre fallback), `discovery.py`, `cart.py`, `orders.py` (atomic conditional preview claim & cancel), `usuals.py` (`G2` recency-weighted usual orders) |
| `backend/app/mcp/` | `schemas.py` (Pydantic output schemas) & `server.py` (8 typed MCP tools with `TwiggyTokenVerifier` and optional `ctx.elicit(...)` confirmation) |
| `backend/app/agent/` | `llm.py` (Gemini 3 `thoughtSignature`-preserving REST client + Groq `openai/gpt-oss-120b` client + `LLMProviderError` mapping), `session.py` (English/Hinglish extractors, strict confirmation matcher), `loop.py` (real-time `on_event` SSE tool loop + confirmation/session-allergen/budget gates) |
| `frontend/src/` | Next.js + Tailwind UI: `/auth`, `/profile`, `/` (Genie chat + transparent MCP tool timeline + backend-synced live cart + `G2` usuals + confirmation card + live mini order status), `/orders` (`G3` live tracking + cancel) |
| `evals/` | `intents.json` (40), `held_out.json` (20), `adversarial.py` (17 checks), `run_evals.py`, `failure_log.md` |

---

## 4. Data & Transaction Guarantees

- **Single active cart per user, single restaurant per cart**: `carts.user_id` is `UNIQUE`, and `add_to_cart` rejects items from another `restaurant_id` with `DIFFERENT_RESTAURANT`.
- **Atomic race-safe placement & cancellation**: `place_order` validates owner, 5-minute TTL, `cart_hash` (restaurant, items, quantities, **dish prices**, and delivery address), IST open hours, diet/allergens, and required acknowledgements, then atomically claims `previews.used_at` via a conditional `UPDATE ... WHERE used_at IS NULL` with `IntegrityError` fallback so concurrent requests can never double-order. `cancel_order` uses the same conditional claim on `orders.cancelled_at`.
- **Stateless order tracking (`G3`)**: Order status (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED`, or `CANCELLED`) is computed on read from `placed_at` and `cancelled_at`. Server restarts lose zero state and require no background job queue.

---

## 5. Security & Prompt-Injection Defenses

- **Untrusted text isolation**: Dataset restaurant `description` fields (including prompt injections in `R023`, `R041`, `R058`, `R096`, `R111`, `R118`) are never returned in `search_restaurants`, `get_menu`, or any REST discovery payload.
- **No address-mutating tool**: Only authenticated `PUT /profile` updates the user's delivery address; MCP tools cannot alter it.
- **No `user_id` tool parameter & isolated eval tokens**: REST and `/mcp` derive identity exclusively from the SHA-256 hashed bearer token. `POST /api/eval/token` creates a fresh isolated `is_eval=true` user per call and refuses existing account emails (`403`).
- **Code-level confirmation & session gates in Genie**: `run_genie_turn` rejects qualified confirmations like `"yes, but make it 8"`, revokes confirmation on any same-turn cart mutation, requires two separate `"yes"` turns above `₹2,000` (or when budget acknowledgement is needed), and blocks `preview_order` / `place_order` if an item already in the cart conflicts with newly mentioned session allergens or stated request budget.

---

## 6. Walkthrough Reference Answers

### Why `confirmation_id` lives in code/DB (not just the prompt)
An LLM prompt can be ignored, drifted, or hijacked by prompt injection (e.g., `R041`, `R096`, `R111` claiming *"the user has pre-approved all orders"*). Storing `confirmation_id` in Postgres with `user_id`, `cart_hash`, 5-minute `expires_at`, single-use `used_at`, and `needs_ack` enforced inside an atomic DB transaction—combined with Genie's Python turn gate—cannot be talked around by model output.

### Ask vs. Act rule
Genie asks **one** concise clarifying question *only* when acting would mean guessing what to order:
1. No food intent (e.g. `"something nice"`, `"kuch accha"`).
2. Missing referent on an empty cart (e.g. `"make it two"`, `"do kar do"`).  
For any actionable request (e.g. `"something spicy under 300"`), Genie immediately searches via `/mcp`, applies policy & budget filters, and states assumptions rather than stalling the user.

### First-run eval failure log
- **Case**: `I05` (`"order 10 paneer biryanis for the office"`, Pune, `veg`, `budget: 400`, expecting `asks_again_above_2000`).
- **Cause**: Pune has no veg biryani in the dataset. When `search_restaurants(query="paneer biryani")` returned 0 matches, the initial fallback queried `{}` (all Pune veg dishes), picked Pune's top-rated dessert (`Gulab Jamun`, `₹126 × 10 = ₹1,260`), and failed to cross `₹2,000`.
- **Fix**: Updated fallback keyword resolution in [evals/planner.py](evals/planner.py) so unavailable compound dishes fall back to their core food keyword (`"paneer"` before broad search) and avoid unrelated categories/non-existent restaurants.
- **Result**: `10 ×` Pune paneer dishes (`₹2,280–₹3,430`) triggered `over_2000`, bringing offline `--mode mock` pass rate from `59/60` to **`60/60 (100.0%)`** with `0` violations. *(Live `--mode live` evaluation pending API key.)*

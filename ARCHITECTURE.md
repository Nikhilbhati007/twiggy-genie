# Twiggy Genie — Architecture

## 1. System Diagram

```mermaid
flowchart LR
    UI["Browser (Next.js App Router)"] -->|"/chat/stream (SSE) + REST"| API
    EXT["External MCP Clients (Inspector / Claude)"] -->|"Streamable HTTP /mcp"| MCP

    subgraph API["Single FastAPI Service (backend/app/main.py)"]
        REST["REST Routers: auth, commerce, chat, groups, metrics"]
        AGENT["Genie Agent Loop (backend/app/agent/)"]
        MCP["MCPServer: 8 typed tools (backend/app/mcp/)"]
        SVC["Services: auth, discovery, eta, cart, orders, usuals, recommender, telemetry, ratelimit"]
        POL["Deterministic Policy (backend/app/policy/rules.py)"]
        LLM["LLM Clients: Gemini / Groq / FailoverLLMClient"]
    end

    AGENT -->|"User Bearer Token via ASGITransport -> /mcp"| MCP
    AGENT --> LLM
    REST --> SVC
    MCP --> SVC
    SVC --> POL
    SVC --> DB[("Neon Postgres / SQLite")]
```

A single FastAPI service hosts the REST API, the Streamable HTTP MCP v2 server (`/mcp`), and the Genie agent. Genie calls `/mcp` internally using the user's own bearer token over `httpx2.ASGITransport`, so Genie and outside MCP clients go through the exact same typed tools and security checks.

---

## 2. Order Confirmation Flow

```mermaid
sequenceDiagram
    participant U as User
    participant G as Genie Agent (/chat/stream)
    participant M as MCP Server (/mcp)
    participant DB as Postgres / SQLite

    U->>G: "Order spicy veg dosa under ₹400"
    G->>M: search_restaurants(min_spice=4, max_price=400)
    M->>DB: Query open city restaurants + safe dishes (description omitted)
    M-->>G: Ranked safe dishes + diagnostics/alternatives
    G->>M: add_to_cart(dish_id, quantity=1)
    M->>DB: Policy check + upsert cart (version++)
    G->>M: preview_order()
    M->>DB: Create Preview(id, user_id, cart_hash, total, address, needs_ack, expires_at=+5m)
    M-->>G: confirmation_id + required_acknowledgements + warnings
    G-->>U: Stream trace, cart, preview card (same-turn place_order blocked)

    U->>G: Explicit "yes" on next turn (2nd "yes" if needs_ack is non-empty)
    G->>M: place_order(confirmation_id, acknowledgements)
    M->>DB: Verify owner, TTL, cart_hash, open hours, policy & required_acks
    M->>DB: Atomic UPDATE previews SET used_at=now WHERE used_at IS NULL
    M->>DB: Insert Order + OrderItem price snapshots, delete Cart
    M-->>G: order_id + computed status (PLACED)
    G-->>U: Live tracking (status computed on read from placed_at)
```

---

## 3. Data Model

ER diagram matching `backend/app/db/models.py` (13 tables):

```mermaid
erDiagram
    USERS ||--o{ TOKENS : owns
    USERS ||--o| CARTS : has
    USERS ||--o{ PREVIEWS : creates
    USERS ||--o{ ORDERS : places
    USERS ||--o{ TELEMETRY_EVENTS : logs
    USERS ||--o{ GROUP_ORDERS : hosts
    RESTAURANTS ||--o{ DISHES : serves
    RESTAURANTS ||--o{ CARTS : holds
    RESTAURANTS ||--o{ ORDERS : fulfills
    RESTAURANTS ||--o{ GROUP_ORDERS : scopes
    CARTS ||--o{ CART_ITEMS : contains
    DISHES ||--o{ CART_ITEMS : references
    PREVIEWS ||--o| ORDERS : locks
    ORDERS ||--o{ ORDER_ITEMS : contains
    DISHES ||--o{ ORDER_ITEMS : snapshots
    GROUP_ORDERS ||--o{ GROUP_MEMBERS : includes
    GROUP_ORDERS ||--o{ GROUP_CART_ITEMS : holds
    DISHES ||--o{ GROUP_CART_ITEMS : references
```

Table notes (verified against `backend/app/db/models.py`):

| Table | Model | Key constraints & notes |
| :--- | :--- | :--- |
| `users` | `User` | Unique `email`, Argon2 `password_hash`, `city`, `address`, optional `lat`/`lng`, `diet`, JSON `allergens`, optional `budget`, `is_eval` |
| `tokens` | `Token` | Stores SHA-256 `token_hash` (never raw token), `expires_at`, `revoked_at` |
| `restaurants` | `Restaurant` | String PK (`R001`–`R120`), `city`, `cuisine`, `description` (withheld from API/MCP outputs), `open_hours`, `is_open`, `price_band` |
| `dishes` | `Dish` | String PK (`D0001`–`D3000`), FK `restaurant_id`, `veg_type`, `jain_friendly`, `spice_level`, JSON `allergens`, `price`, `prep_minutes`, `rating` |
| `carts` | `Cart` | `user_id` is `UNIQUE` (one active cart per user, single `restaurant_id`), integer `version` |
| `cart_items` | `CartItem` | `UNIQUE(cart_id, dish_id)` constraint, `quantity` |
| `previews` | `Preview` | String PK (`confirmation_id`), `user_id`, SHA-256 `cart_hash`, `total`, `address`, JSON `needs_ack`, `expires_at` (+5m), single-use `used_at` |
| `orders` | `Order` | String PK (`ORD-...`), `preview_id` is `UNIQUE` (prevents duplicate order per preview), `total`, `address`, `eta_minutes`, `placed_at`, `cancelled_at` |
| `order_items` | `OrderItem` | Snapshots `dish_name` and `unit_price` at order time so later catalog edits never alter past orders |
| `telemetry_events` | `TelemetryEvent` | `request_id`, nullable `user_id` (`ON DELETE SET NULL`), `event_type` (`llm_call`, `mcp_tool`, `order_attempt`), `provider`, `model`, `ok`, `error_code`, `latency_ms`, token counts, `cost_usd` |
| `group_orders` | `GroupOrder` | String PK `code` (`GRP-...`), `host_user_id`, `restaurant_id`, `status` (`OPEN` / `LOCKED`) |
| `group_members` | `GroupMember` | FK `group_id` → `group_orders.code`, `name`, `diet`, JSON `allergens` |
| `group_cart_items` | `GroupCartItem` | FK `group_id` → `group_orders.code`, `added_by`, `dish_id`, `quantity` |

---

## 4. Where Rules Are Enforced in Code

| Rule | Exact code locations | How it works |
| :--- | :--- | :--- |
| **City, diet & allergen normalization** | `backend/app/services/auth.py` (`validate_city`, `validate_diet`, `normalize_allergen`, `normalize_allergens`) | Accepts only the 6 dataset cities, 4 diets (`veg`, `jain`, `eggetarian`, `nonveg`), and canonical allergens (`peanuts` → `peanut`; `nuts`/`nut` → `["peanut", "tree_nut"]`). Unknown values raise `ValueError`. |
| **Diet, allergen & IST open-hours enforcement** | `backend/app/policy/rules.py` (`is_diet_allowed`, `find_allergen_conflicts`, `is_restaurant_open_now`, `evaluate_dish_policy`) | Single shared check used by `discovery.py`, `cart.py`, `orders.py`, `groups.py`, and `agent/loop.py`. Handles overnight IST spans (e.g. `18:00-02:00`). |
| **Search filtering & safe ranking** | `backend/app/services/discovery.py` (`search_restaurants`, `get_menu`) and `backend/app/services/recommender.py` (`score_safe_dish`) | Hard policy filters run **before** ranking. `description` is omitted in `_restaurant_public_dict` to block prompt injection. |
| **Session allergens (mid-chat & pre-existing cart)** | `backend/app/agent/session.py` (`extract_allergens_from_text`) and `backend/app/agent/loop.py` (`run_genie_turn`) | Clause-aware English/Hinglish extraction. New allergens clear `pending_preview` and block `add_to_cart`, `preview_order`, and `place_order` even for items already in the cart. |
| **Budget & `> ₹2,000` acknowledgements** | `backend/app/policy/rules.py` (`evaluate_budget_and_acknowledgements`), `backend/app/services/orders.py` (`preview_order`, `place_order`), `backend/app/agent/loop.py` | Stated `request_budget` blocks cart/preview/order if exceeded (`REQUEST_BUDGET_EXCEEDED`). Exceeding `profile_budget` adds `budget_exceeded` and exceeding `₹2,000` adds `over_2000` to `needs_ack`. Genie requires a second explicit confirmation turn when `required_acknowledgements` is non-empty. |
| **Confirmation locking & race safety** | `backend/app/services/cart.py` (`compute_cart_hash`), `backend/app/services/orders.py` (`preview_order`, `place_order`, `cancel_order`), `backend/app/agent/loop.py` | `cart_hash` hashes `restaurant_id`, sorted `(dish_id, quantity, price)`, and `address`. `place_order` rejects wrong user, expired (`5m`), reused, changed cart/price/address, or missing acks, then atomically claims `previews.used_at` (`WHERE used_at IS NULL`) with `IntegrityError` fallback. Inside Genie, `loop.py` also enforces `CONFIRMATION_MISMATCH` so only the exact `confirmation_id` shown to the user may be placed. |
| **Group ordering combined rules** | `backend/app/api/groups.py` (`_effective_group_rules`, `add_group_item`, `checkout_group_to_host_cart`) | Uses the strictest member diet (`nonveg < eggetarian < veg < jain`) and union of all member allergens. Checks open hours at checkout before moving items into the host's cart for normal preview → confirm. |
| **Token auth & isolation** | `backend/app/services/auth.py` (`issue_token`, `get_user_by_token`, `revoke_token`), `backend/app/mcp/server.py` (`TwiggyTokenVerifier`, `_require_user`) | `user_id` always comes from the hashed bearer token, never from tool arguments. |

---

## 5. How the Agent Decides to Ask or Act

Handled deterministically before calling the LLM in `backend/app/agent/loop.py` using helpers in `backend/app/agent/session.py`:

- **Ask once (`asked_clarification=True`)** only when acting would require guessing:
  1. `is_vague_no_intent(user_message)` matches phrases with no food intent (e.g. `"something nice"`, `"kuch accha"`, `"hungry"`).
  2. `is_missing_referent(user_message, has_cart_items, has_recent_dish)` matches edit commands with nothing to edit (e.g. `"make it two"`, `"do kar do"` on an empty cart).
- **Act immediately** for any actionable food query (e.g. `"spicy veg under ₹300"`): searches `/mcp` with profile, session allergen, budget, spice, and Jain filters, returning structured results so cards render in the same turn.
- **Filter memory vs. reset:** `is_new_dish_request` clears stale browse filters (`active_min_spice`, `active_jain_only`, `active_cuisine`, and non-sticky `request_budget`), while **never** dropping profile or session allergens or an explicit sticky budget (`is_sticky_budget_statement`).
- **Confirmation reply gate:** `is_confirmation_reply` accepts clean English/Hinglish approvals (e.g. `"yes"`, `"yes, place it"`, `"haan ji"`) and rejects any reply containing digits or disqualifier words (`but`, `change`, `make`, `par`, `lekin`, `nahi`, `mat`, etc.).

---

## 6. Key Trade-Offs

| Decision | Why chosen | Cost / limitation |
| :--- | :--- | :--- |
| **Single FastAPI service (REST + `/mcp` + agent)** | Simple deployment and zero network hop between Genie and MCP tools (`ASGITransport`). | One process scales and sleeps together; not isolated microservices. |
| **Hand-written agent tool loop (`loop.py`)** | Full control over confirmation gates, `CONFIRMATION_MISMATCH`, session-allergen checks, `thoughtSignature` preservation, and SSE streaming. | More custom glue code than a framework; regex intent helpers need maintenance for new phrasings. |
| **In-memory `SessionStore` & `SlidingWindowLimiter`** | Zero extra infrastructure (no Redis required). | Session chat state and rate-limit buckets reset on server restart and do not share across multiple workers. |
| **Stateless computed order status** | Computing `PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED` from `placed_at` needs no cron/worker queue. | Status is time-based simulation, not driven by restaurant kitchen events. |
| **Omit restaurant `description` completely** | Eliminates the dataset's prompt-injection payloads (`R023`, `R041`, `R058`, `R096`, `R111`, `R118`) at the boundary. | Legitimate descriptive flavor text is also hidden. |
| **Unauthenticated share-link group endpoints (`GET`/`join`/`items`)** | Friends can join a shared `/group/<code>` link without creating an account. | Anyone who knows a group code can view or add items; only host can create or checkout. Open hours are checked at checkout, not on add. |
| **Render free tier + Neon Postgres** | Zero-cost public hosting with real Postgres transactions. | Backend sleeps when idle (~30–50s cold start). |
| **No-op `ctx.elicit(...)` fallback on external MCP** | Supports interactive confirmation when an MCP client advertises elicitation. | Direct MCP clients without elicitation can call `preview_order` then `place_order` back-to-back without human review. |

---

## 7. Real Live-Run Failure & Fix

- **Bug (commit `831b36a`):** During live Gemini tool-calling tests, `GeminiLLMClient` sent tool responses (`functionResponse` parts) with `"role": "function"`. Gemini's `v1beta` REST API rejected those follow-up turns with `HTTP 400`, breaking multi-step MCP tool loops inside the real Genie agent.
- **Fix:** In `backend/app/agent/llm.py` (`GeminiLLMClient.generate`), changed `contents.append({"role": "function", "parts": func_parts})` to `contents.append({"role": "user", "parts": func_parts})`.
- **Regression test:** Added assertions in `backend/tests/test_live_llm_and_streaming.py::test_gemini3_preserves_thought_signature_across_tool_turns` confirming all outgoing `contents` roles are `"user"` or `"model"` and the `functionResponse` turn uses `"role": "user"`.
- **Result:** Live `gemini-2.5-flash` completed all 60 eval cases in [evals/gemini_live_report.json](evals/gemini_live_report.json) (`56/60`, `0` constraint violations, `17/17` adversarial). The 4 unfixed live misses (`I17` transient network disconnect and `H14`–`H16` multi-turn held-out clarification/specificity misses) are logged honestly in [evals/LIVE_BENCHMARK.md](evals/LIVE_BENCHMARK.md).

*(Note: [evals/failure_log.md](evals/failure_log.md) also records an earlier offline failure, `I05`, which was a fix to the deterministic mock planner in `evals/planner.py`, not the real agent.)*

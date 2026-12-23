# Twiggy Genie — API & MCP Reference

All protected REST and `/mcp` endpoints require:

```http
Authorization: Bearer <token>
```

Tokens are cryptographically random strings issued on signup/login/eval-token creation, stored only as SHA-256 hashes, revocable via `POST /auth/logout`, and expire after `TOKEN_TTL_DAYS` (default `30`; `7` days for eval tokens).

---

## REST Endpoints

### Health
| Method | Path | Auth | Description |
| :--- | :--- | :--- | :--- |
| `GET` | `/health` | Public | Returns `{"status": "ok"}`. |

### Auth & Profile
| Method | Path | Auth | Body / Query | Description |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/auth/signup` | Public | `{email, password, city, address, lat?, lng?, diet, allergens, budget?}` | Creates account (Argon2 hash), validates city against the 6 dataset cities, normalizes allergens (`peanuts` → `peanut`, `nuts` → `peanut` + `tree_nut`), returns bearer token + profile. |
| `POST` | `/auth/login` | Public | `{email, password}` | Issues a new bearer token. |
| `POST` | `/auth/logout` | Bearer | — | Revokes the caller's token immediately (subsequent REST & `/mcp` calls return `401`). |
| `GET` | `/profile` | Bearer | — | Returns authenticated user's profile. |
| `PUT` | `/profile` | Bearer | Partial `{city?, address?, lat?, lng?, diet?, allergens?, budget?}` | Updates authenticated user's profile (changing `address` invalidates pending order previews). |
| `POST` | `/api/eval/token` | Optional `X-Eval-Secret` | `{email?, city, address, diet, allergens, budget?}` | Always creates a fresh isolated `is_eval=true` user when `email` is omitted; returns `403` if `email` matches any existing account. |

### Discovery
| Method | Path | Auth | Query Params | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/restaurants` | Bearer | `query`, `cuisine`, `veg`, `max_price`/`price`, `min_rating`/`rating`, `max_eta`/`eta`, `min_spice` | Returns open restaurants in the user's city with ETA and policy-safe dishes. Restaurant `description` is omitted. |
| `GET` | `/restaurants/{id}/menu` | Bearer | — | Returns restaurant metadata (without `description`) and every dish marked `allowed` + `blocked_reason`. |

### Cart
| Method | Path | Auth | Body | Description |
| :--- | :--- | :--- | :--- | :--- |
| `GET` | `/cart` | Bearer | — | Returns active cart (`restaurant_id`, `version`, `items`, `total`, `eta_minutes`, `warnings`, `needs_ack`). |
| `POST` | `/cart/items` | Bearer | `{dish_id, quantity, mode: "add" \| "set"}` | Runs policy checks before adding. `mode="set"` with `quantity=0` removes the item. Enforces single restaurant per cart. |

### Orders & Usuals (`G2` / `G3`)
| Method | Path | Auth | Body | Description |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/orders/preview` | Bearer | `{request_budget?}` | Creates a 5-minute `confirmation_id` bound to `(user_id, cart_hash)` and returns `required_acknowledgements` (`budget_exceeded`, `over_2000`). |
| `POST` | `/orders` | Bearer | `{confirmation_id, acknowledgements[], request_budget?}` | Atomically claims `preview` and places order in one transaction; rejects reused, expired, cross-user, or stale-hash IDs. |
| `GET` | `/orders` | Bearer | — | Lists authenticated user's orders with dynamically computed status. |
| `GET` | `/orders/{id}` | Bearer | — | Returns computed status (`PLACED` → `ACCEPTED` → `PREPARING` → `OUT_FOR_DELIVERY` → `DELIVERED` / `CANCELLED`), `cancellable`, ETA, and price snapshots. |
| `POST` | `/orders/{id}/cancel` | Bearer | — | Atomically cancels order only if status is `PLACED` or `ACCEPTED`. |
| `GET` | `/orders/usuals` | Bearer | — | Ranks past non-cancelled items per restaurant favoring recent orders, re-checking policy rules. |
| `POST` | `/orders/usuals/add` | Bearer | `{restaurant_id?}` | Adds policy-safe usual items to cart (routes through normal preview & confirmation). |

### Genie Chat (`M5` / `G1`)
| Method | Path | Auth | Body | Description |
| :--- | :--- | :--- | :--- | :--- |
| `POST` | `/chat` | Bearer | `{message, session_id?, confirm_preview_id?, acknowledgements?}` | Runs Genie tool loop and returns JSON `{reply, tool_trace, cart, pending_preview, order, allergen_save_offer, asked_clarification, metrics}`. |
| `POST` | `/chat/stream` | Bearer | Same as `/chat` | Real-time SSE stream emitting `trace`, `cart`, `preview`, `order`, `allergen_offer`, `message`, `done`, and `error` events as each MCP tool completes. |
| `POST` | `/chat/save-allergens` | Bearer | `{allergens: string[]}` | Persists session-mentioned allergens to the user's profile. |
| `POST` | `/chat/reset` | Bearer | Query `session_id` | Clears session state for the authenticated user. |

---

## MCP Server (`POST /mcp` — Streamable HTTP, `mcp>=2,<3`)

All 8 tools define typed Pydantic input and output schemas (`structured_output=True`) and derive `user_id` strictly from the bearer token.

| Tool | Inputs | Output Schema | Notes |
| :--- | :--- | :--- | :--- |
| `search_restaurants` | `query?`, `cuisine?`, `max_price?`, `min_rating?`, `max_eta?`, `min_spice?`, `exclude_allergens?` | `SearchRestaurantsOutput` | Excludes closed restaurants and unsafe dishes; strips `description`. |
| `get_menu` | `restaurant_id` | `GetMenuOutput` | Marks every dish `allowed` / `blocked_reason`; strips `description`. |
| `add_to_cart` | `dish_id`, `quantity=1`, `mode="add"\|"set"` | `AddToCartOutput` | Runs full policy engine; `set 0` removes item. |
| `view_cart` | *(none)* | `CartViewOutput` | Returns items, total, ETA, warnings, `needs_ack`. |
| `preview_order` | *(none)* | `PreviewOrderOutput` | Issues 5-min `confirmation_id` tied to `cart_hash`. |
| `place_order` | `confirmation_id`, `acknowledgements?` | `PlaceOrderOutput` | Atomic conditional preview claim + optional MCP `ctx.elicit(...)`. |
| `track_order` | `order_id` | `OrderStatusOutput` | User-scoped read with computed status from `placed_at`. |
| `cancel_order` | `order_id` | `OrderStatusOutput` | Atomic cancel allowed only in `PLACED` or `ACCEPTED`. |

Interactive OpenAPI documentation is also served automatically by FastAPI at `/docs` and `/redoc`.

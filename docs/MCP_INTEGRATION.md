# External MCP Integration Guide

Twiggy Genie exposes a **stateless Streamable HTTP MCP server** at `/mcp` (`mcp>=2,<3`) with **8 typed tools** (Pydantic input & output schemas, `structured_output=True`). Any MCP-compatible client can browse restaurants, manage carts, preview orders, and track/cancel orders using a user's Bearer token — completely independent of the Twiggy Genie web frontend.

---

## 1. Endpoint & Authentication

- **Local URL**: `http://127.0.0.1:8000/mcp`
- **Production URL**: `https://twiggy-genie-backend-udxk.onrender.com/mcp`
- **Transport**: Streamable HTTP (stateless JSON-RPC — connect via an MCP client, not a browser tab)
- **Header**: `Authorization: Bearer <TOKEN>`

Mint an isolated test token (no existing account required):

```bash
curl -X POST https://twiggy-genie-backend-udxk.onrender.com/api/eval/token \
  -H "Content-Type: application/json" \
  -d '{
    "city": "Bengaluru",
    "address": "100 Feet Road, Indiranagar",
    "diet": "veg",
    "allergens": ["peanut"],
    "budget": 600
  }'
```

*(Or call `POST /auth/demo` for a sandbox account with 2 simulated past orders.)*

---

## 2. All 8 MCP Tools

| Tool | Purpose | Safety Notes |
| :--- | :--- | :--- |
| `search_restaurants` | Search open restaurants & safe dishes in the user's city | Accepts optional `query`, `cuisine` (single string — never `"vegetarian"` or list), `max_price`, `min_rating`, `max_eta`, `min_spice` (1–5), `exclude_allergens`, `jain_only`. Omits restaurant `description` to block prompt injection. |
| `get_menu` | Load full menu for a restaurant with `allowed` / `blocked_reason` per dish | Enforces diet, allergens, and IST open hours. |
| `add_to_cart` | Add, update, or remove cart items (`mode="set"`, `quantity=0` removes) | Rejects disallowed dishes & closed restaurants server-side. |
| `view_cart` | Inspect current cart items, total, ETA, warnings & `needs_ack` | Computed fresh from DB prices. |
| `preview_order` | Create a 5-minute `confirmation_id` locked to `(user_id, cart_hash, address)` | Returns `required_acknowledgements` (`budget_exceeded`, `over_2000`). |
| `place_order` | Atomically claim `confirmation_id` and create order | Enforces owner, expiry, reuse, hash/price match, open hours, and policy. Uses MCP `ctx.elicit(...)` when the client advertises elicitation support. |
| `track_order` | Compute live order status (`PLACED` → `DELIVERED` / `CANCELLED`) | Strictly user-scoped. |
| `cancel_order` | Atomically cancel an order in `PLACED` or `ACCEPTED` | Strictly user-scoped. |

---

## 3. MCP Inspector

```bash
npx @modelcontextprotocol/inspector
```

1. Select transport **Streamable HTTP**.
2. Enter URL: `https://twiggy-genie-backend-udxk.onrender.com/mcp` (or `http://127.0.0.1:8000/mcp` locally).
3. Add Header: `Authorization: Bearer <TOKEN>`.
4. Click **Connect** → inspect all 8 tools and their input/output schemas under **Tools**.

---

## 4. Claude Desktop Configuration

Using `mcp-remote` to connect Claude Desktop to the Streamable HTTP endpoint:

```json
{
  "mcpServers": {
    "twiggy-genie": {
      "command": "npx",
      "args": [
        "-y",
        "mcp-remote",
        "https://twiggy-genie-backend-udxk.onrender.com/mcp",
        "--header",
        "Authorization:Bearer <TOKEN>"
      ]
    }
  }
}
```

*(Replace the URL with your deployed HTTPS backend URL in production, and rotate tokens regularly via `POST /auth/logout`.)*

---

## 5. Automated Smoke Check

Verify all 8 tools, auth rejection (`401`), and token revocation against any local or deployed backend:

```powershell
backend\.venv\Scripts\python.exe backend\scripts\verify_mcp_remote.py --base-url https://twiggy-genie-backend-udxk.onrender.com
```

> **Trust boundary note**: Inside Genie's web app, Python blocks `place_order` until a subsequent human confirmation turn (two turns above `₹2,000`). For direct external MCP clients, a valid `confirmation_id` proves `preview_order` happened; where the client advertises MCP `elicitation`, `place_order` asks interactively via `ctx.elicit(...)`.

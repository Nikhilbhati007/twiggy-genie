"""End-to-end smoke verifier for local or public /mcp Streamable HTTP endpoint."""

import argparse
import json
import sys
import anyio
import httpx
import httpx2
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client


async def run_smoke(base_url: str, eval_secret: str | None) -> None:
    base = base_url.rstrip("/")
    headers = {"X-Eval-Secret": eval_secret} if eval_secret else {}
    is_local = base.startswith("http://127.0.0.1") or base.startswith("http://localhost")

    async with httpx.AsyncClient(timeout=30.0, trust_env=not is_local) as rest:
        health = await rest.get(f"{base}/health")
        health.raise_for_status()
        print("health:", health.json())

        tok_res = await rest.post(
            f"{base}/api/eval/token",
            headers=headers,
            json={
                "email": "mcp-smoke@twiggy.local",
                "city": "Bengaluru",
                "address": "MG Road Smoke Test",
                "diet": "veg",
                "allergens": ["peanut"],
                "budget": 1500,
            },
        )
        tok_res.raise_for_status()
        token = tok_res.json()["token"]

    async with httpx2.AsyncClient(
        headers={"Authorization": f"Bearer {token}"},
        timeout=30.0,
        trust_env=not is_local,
    ) as mcp_http:
        async with streamable_http_client(f"{base}/mcp", http_client=mcp_http) as (read_s, write_s):
            async with ClientSession(read_s, write_s) as session:
                await session.initialize()
                tools = await session.list_tools()
                print(f"Connected to {base}/mcp; tools={[t.name for t in tools.tools]}")

                search = await session.call_tool("search_restaurants", {"min_spice": 4, "max_price": 400})
                s_data = json.loads(search.content[0].text)
                if not s_data.get("restaurants"):
                    # Fallback without spice/time-restricted filter if tested late at night IST
                    search = await session.call_tool("search_restaurants", {"max_price": 500})
                    s_data = json.loads(search.content[0].text)
                if not s_data.get("restaurants"):
                    raise RuntimeError("No open safe restaurants found at current IST time")
                dish_id = s_data["restaurants"][0]["dishes"][0]["id"]

                add_res = await session.call_tool("add_to_cart", {"dish_id": dish_id, "quantity": 1})
                add_data = json.loads(add_res.content[0].text)
                if not add_data.get("ok"):
                    raise RuntimeError(f"add_to_cart failed: {add_data}")
                print("add_to_cart:", add_data["ok"], "total:", add_data["cart"]["total"])

                prev_res = await session.call_tool("preview_order", {})
                prev_data = json.loads(prev_res.content[0].text)
                if not prev_data.get("ok"):
                    raise RuntimeError(f"preview_order failed: {prev_data}")
                print("preview_order:", prev_data["confirmation_id"])

                place_res = await session.call_tool(
                    "place_order",
                    {
                        "confirmation_id": prev_data["confirmation_id"],
                        "acknowledgements": prev_data.get("required_acknowledgements", []),
                    },
                )
                place_data = json.loads(place_res.content[0].text)
                if not place_data.get("ok"):
                    raise RuntimeError(f"place_order failed: {place_data}")

                order_id = place_data["order_id"]
                print("place_order:", order_id, place_data["status"])

                track_res = await session.call_tool("track_order", {"order_id": order_id})
                print("track_order:", json.loads(track_res.content[0].text).get("status"))

                cancel_res = await session.call_tool("cancel_order", {"order_id": order_id})
                print("cancel_order:", json.loads(cancel_res.content[0].text).get("status"))


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="http://127.0.0.1:8000")
    parser.add_argument("--eval-secret", default=None)
    args = parser.parse_args()
    try:
        anyio.run(run_smoke, args.base_url, args.eval_secret)
    except Exception as exc:
        print(f"Smoke verification failed: {exc}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()

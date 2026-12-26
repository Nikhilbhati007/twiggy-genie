"""Stdlib-only smoke test for the deployed Twiggy Genie backend and /mcp endpoint.

Run:
    python backend/scripts/check_live.py
    python backend/scripts/check_live.py --base-url https://twiggy-genie-backend-udxk.onrender.com
"""

import argparse
import json
import sys
import urllib.error
import urllib.request


def call(base: str, path: str, body=None, token=None):
    headers = {"Content-Type": "application/json", "Accept": "application/json, text/event-stream"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    req = urllib.request.Request(
        base.rstrip("/") + path,
        json.dumps(body).encode() if body is not None else None,
        headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=120) as r:
            return r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        return e.code, e.read().decode()
    except Exception as e:
        return 0, str(e)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", default="https://twiggy-genie-backend-udxk.onrender.com")
    args = parser.parse_args()

    failed = False

    def show(name: str, ok: bool, detail: str = "") -> None:
        nonlocal failed
        print("PASS" if ok else "FAIL", name, "" if ok else detail[:300])
        if not ok:
            failed = True

    profile = {"diet": "veg", "allergens": ["peanut"], "city": "Bengaluru", "budget": 500}
    s1, a = call(args.base_url, "/api/eval/token", profile)
    s2, b = call(args.base_url, "/api/eval/token", profile)
    show("eval token", s1 == 200 and s2 == 200, a)
    if s1 == 200 and s2 == 200:
        token, other = json.loads(a)["token"], json.loads(b)["token"]
        show("two calls give different tokens", token != other)
        rpc = {"jsonrpc": "2.0", "id": 1, "method": "tools/list", "params": {}}
        s, out = call(args.base_url, "/mcp", rpc, token)
        names = [
            "search_restaurants",
            "get_menu",
            "add_to_cart",
            "view_cart",
            "preview_order",
            "place_order",
            "track_order",
            "cancel_order",
        ]
        show("MCP lists all 8 tools", s == 200 and all(n in out for n in names), f"{s} {out}")
        s, out = call(args.base_url, "/mcp", rpc, "fake-token")
        show("MCP rejects a fake token", s == 401, f"{s} {out}")
        bad = {
            "jsonrpc": "2.0",
            "id": 2,
            "method": "tools/call",
            "params": {"name": "place_order", "arguments": {"confirmation_id": "made-up"}},
        }
        s, out = call(args.base_url, "/mcp", bad, token)
        show(
            "made-up confirmation id is refused",
            s == 200 and '"order_id":"' not in out.replace(" ", "") and ("false" in out or "isError" in out),
            f"{s} {out}",
        )

    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()

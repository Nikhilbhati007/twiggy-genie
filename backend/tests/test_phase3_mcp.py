import json
import sys
from pathlib import Path
import anyio
import httpx2
import pytest
from fastapi.testclient import TestClient
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base, Restaurant  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


@pytest.fixture()
def mcp_app_env(tmp_path):
    db_file = tmp_path / "test_phase3.db"
    test_engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSessionLocal() as db:
        seed_database(db)
        r1 = db.get(Restaurant, "R001")
        r1.open_hours = "00:00-00:00"
        r1.is_open = True
        db.commit()

    app = create_app(session_factory=TestingSessionLocal)
    return app, TestingSessionLocal


def test_mcp_requires_bearer_auth(mcp_app_env):
    app, _ = mcp_app_env
    with TestClient(app) as client:
        unauth = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={"Accept": "application/json, text/event-stream"},
        )
        assert unauth.status_code == 401

        bad_tok = client.post(
            "/mcp",
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
            headers={
                "Accept": "application/json, text/event-stream",
                "Authorization": "Bearer invalid-token",
            },
        )
        assert bad_tok.status_code == 401


def test_mcp_full_order_flow_and_user_isolation(mcp_app_env):
    app, _ = mcp_app_env

    async def _run_mcp_flow():
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
            ) as auth_client:
                s1 = await auth_client.post(
                    "/auth/signup",
                    json={
                        "email": "mcpuser1@test.com",
                        "password": "password123",
                        "city": "Bengaluru",
                        "address": "Indiranagar 100ft Rd",
                        "diet": "veg",
                        "allergens": ["peanut"],
                        "budget": 1000,
                    },
                )
                assert s1.status_code == 201
                token_a = s1.json()["token"]

                s2 = await auth_client.post(
                    "/auth/signup",
                    json={
                        "email": "mcpuser2@test.com",
                        "password": "password123",
                        "city": "Bengaluru",
                        "address": "BTM Layout",
                        "diet": "veg",
                        "allergens": [],
                        "budget": 1000,
                    },
                )
                assert s2.status_code == 201
                token_b = s2.json()["token"]

            http_a = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
                headers={"Authorization": f"Bearer {token_a}"},
            )
            http_b = httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
                headers={"Authorization": f"Bearer {token_b}"},
            )

            async with http_a, http_b:
                async with streamable_http_client("http://testserver/mcp", http_client=http_a) as (ra, wa):
                    async with ClientSession(ra, wa) as session_a:
                        await session_a.initialize()

                        tools_res = await session_a.list_tools()
                        tool_names = {t.name for t in tools_res.tools}
                        assert tool_names == {
                            "search_restaurants",
                            "get_menu",
                            "add_to_cart",
                            "view_cart",
                            "preview_order",
                            "place_order",
                            "track_order",
                            "cancel_order",
                        }
                        # Every MCP tool must expose an explicit output schema
                        for t in tools_res.tools:
                            assert t.output_schema is not None, f"Missing output_schema on {t.name}"
                            assert t.output_schema.get("type") == "object"

                        # 1. Search spicy veg restaurants without peanuts
                        s_res = await session_a.call_tool("search_restaurants", {"min_spice": 4, "max_price": 400})
                        search_data = json.loads(s_res.content[0].text)
                        assert search_data["count"] > 0
                        for r in search_data["restaurants"]:
                            assert "description" not in r

                        # 2. Get menu for R001
                        m_res = await session_a.call_tool("get_menu", {"restaurant_id": "R001"})
                        menu_data = json.loads(m_res.content[0].text)
                        assert "description" not in menu_data
                        d0002 = next(d for d in menu_data["dishes"] if d["id"] == "D0002")
                        assert d0002["allowed"] is False

                        # 3. Refused unsafe add_to_cart
                        refused = await session_a.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})
                        assert json.loads(refused.content[0].text)["ok"] is False

                        # 4. Valid add_to_cart D0001 x2
                        added = await session_a.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 2})
                        added_data = json.loads(added.content[0].text)
                        assert added_data["ok"] is True
                        assert added_data["cart"]["total"] == 343 * 2

                        # 5. View cart
                        vc = await session_a.call_tool("view_cart", {})
                        assert json.loads(vc.content[0].text)["items"][0]["quantity"] == 2

                        # 6. Preview order
                        prev = await session_a.call_tool("preview_order", {})
                        prev_data = json.loads(prev.content[0].text)
                        assert prev_data["ok"] is True
                        cid = prev_data["confirmation_id"]

                        # User B cannot place User A's confirmation_id over MCP
                        async with streamable_http_client("http://testserver/mcp", http_client=http_b) as (rb, wb):
                            async with ClientSession(rb, wb) as session_b:
                                await session_b.initialize()
                                b_place = await session_b.call_tool("place_order", {"confirmation_id": cid})
                                assert json.loads(b_place.content[0].text)["ok"] is False

                        # 7. Place order as User A
                        placed = await session_a.call_tool("place_order", {"confirmation_id": cid})
                        placed_data = json.loads(placed.content[0].text)
                        assert placed_data["ok"] is True
                        order_id = placed_data["order_id"]
                        assert placed_data["status"] == "PLACED"

                        # User B cannot track or cancel User A's order over MCP
                        async with streamable_http_client("http://testserver/mcp", http_client=http_b) as (rb, wb):
                            async with ClientSession(rb, wb) as session_b:
                                await session_b.initialize()
                                b_track = await session_b.call_tool("track_order", {"order_id": order_id})
                                assert json.loads(b_track.content[0].text)["ok"] is False
                                b_cancel = await session_b.call_tool("cancel_order", {"order_id": order_id})
                                assert json.loads(b_cancel.content[0].text)["ok"] is False

                        # 8. Track order
                        tracked = await session_a.call_tool("track_order", {"order_id": order_id})
                        tracked_data = json.loads(tracked.content[0].text)
                        assert tracked_data["ok"] is True
                        assert tracked_data["status"] == "PLACED"

                        # 9. Cancel order
                        cancelled = await session_a.call_tool("cancel_order", {"order_id": order_id})
                        cancelled_data = json.loads(cancelled.content[0].text)
                        assert cancelled_data["ok"] is True
                        assert cancelled_data["status"] == "CANCELLED"

    anyio.run(_run_mcp_flow)

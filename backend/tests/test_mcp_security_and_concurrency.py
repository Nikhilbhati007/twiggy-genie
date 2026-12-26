"""Comprehensive verification tests for MCP tools, concurrency, revocation, and policy rules."""

from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
import json
import sys
from threading import Barrier
from pathlib import Path
import anyio
import httpx2
import pytest
from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base, Dish, Order, Preview, Restaurant, User, utcnow  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import ACK_BUDGET_EXCEEDED, ACK_OVER_2000, IST, set_eval_ist_override  # noqa: E402
from app.services import cart as cart_service  # noqa: E402
from app.services import orders as order_service  # noqa: E402
from app.services.auth import hash_password, issue_token  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


@pytest.fixture()
def env(tmp_path):
    db_file = tmp_path / "test_mcp_security.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionCls() as db:
        seed_database(db)

    app = create_app(session_factory=SessionCls)
    yield app, SessionCls
    engine.dispose()


def test_concurrent_place_order_allows_exactly_one_order(env):
    _, SessionCls = env
    set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
    try:
        with SessionCls() as db:
            user = User(
                email="race@test.com",
                password_hash=hash_password("password123"),
                city="Bengaluru",
                address="Indiranagar",
                diet="veg",
                allergens=[],
                budget=1000,
            )
            db.add(user)
            db.flush()
            cart_service.add_to_cart(db, user, dish_id="D0001", quantity=1, mode="set")
            prev = order_service.preview_order(db, user)
            assert prev["ok"] is True
            cid = prev["confirmation_id"]
            user_id = user.id

        barrier = Barrier(2)

        def _worker():
            set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
            try:
                with SessionCls() as db_local:
                    u = db_local.get(User, user_id)
                    barrier.wait(timeout=5)
                    return order_service.place_order(db_local, u, confirmation_id=cid)
            finally:
                set_eval_ist_override(None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            f1 = pool.submit(_worker)
            f2 = pool.submit(_worker)
            res = [f1.result(), f2.result()]

        succeeded = [r for r in res if r.get("ok")]
        failed = [r for r in res if not r.get("ok")]
        assert len(succeeded) == 1, res
        assert len(failed) == 1, res
        assert failed[0]["code"] in ("CONFIRMATION_REUSED", "EMPTY_CART")

        with SessionCls() as db:
            orders = db.query(Order).filter(Order.user_id == user_id).all()
            assert len(orders) == 1

        # Concurrent cancel_order allows exactly one cancel
        order_id = succeeded[0]["order_id"]
        cancel_barrier = Barrier(2)

        def _cancel_worker():
            set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
            try:
                with SessionCls() as db_local:
                    u = db_local.get(User, user_id)
                    cancel_barrier.wait(timeout=5)
                    return order_service.cancel_order(db_local, u, order_id)
            finally:
                set_eval_ist_override(None)

        with ThreadPoolExecutor(max_workers=2) as pool:
            c1 = pool.submit(_cancel_worker)
            c2 = pool.submit(_cancel_worker)
            cres = [c1.result(), c2.result()]

        assert sum(1 for r in cres if r.get("ok")) == 1
        assert sum(1 for r in cres if not r.get("ok") and r.get("code") == "ALREADY_CANCELLED") == 1
    finally:
        set_eval_ist_override(None)


def test_mcp_token_revocation_price_change_ttl_and_all_policies(env):
    app, SessionCls = env

    async def _run():
        set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
        try:
            async with app.router.lifespan_context(app):
                async with httpx2.AsyncClient(
                    transport=httpx2.ASGITransport(app=app),
                    base_url="http://testserver",
                ) as rest:
                    # Signup users across diets: jain, eggetarian, veg+nuts
                    jain_tok = (
                        await rest.post(
                            "/auth/signup",
                            json={
                                "email": "jain@mcp.test",
                                "password": "password123",
                                "city": "Bengaluru",
                                "address": "Jayanagar",
                                "diet": "jain",
                                "allergens": [],
                                "budget": 500,
                            },
                        )
                    ).json()["token"]
                    egg_tok = (
                        await rest.post(
                            "/auth/signup",
                            json={
                                "email": "egg@mcp.test",
                                "password": "password123",
                                "city": "Bengaluru",
                                "address": "Koramangala",
                                "diet": "eggetarian",
                                "allergens": ["nuts"],
                                "budget": 5000,
                            },
                        )
                    ).json()["token"]

                # Verify Jain blocking (D0001 is veg but jain_friendly=False; D0003 is jain_friendly=True)
                async with httpx2.AsyncClient(
                    transport=httpx2.ASGITransport(app=app),
                    base_url="http://testserver",
                    headers={"Authorization": f"Bearer {jain_tok}"},
                ) as h_jain:
                    async with streamable_http_client("http://testserver/mcp", http_client=h_jain) as (rj, wj):
                        async with ClientSession(rj, wj) as s_jain:
                            await s_jain.initialize()
                            bad_jain = json.loads((await s_jain.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 1})).content[0].text)
                            assert bad_jain["ok"] is False
                            assert bad_jain["code"] == "DIET_VIOLATION"

                            ok_jain = json.loads((await s_jain.call_tool("add_to_cart", {"dish_id": "D0003", "quantity": 2})).content[0].text)
                            assert ok_jain["ok"] is True

                            # Budget > profile budget (2*343 = 686 > 500) flags budget_exceeded
                            prev_b = json.loads((await s_jain.call_tool("preview_order", {})).content[0].text)
                            assert prev_b["ok"] is True
                            assert ACK_BUDGET_EXCEEDED in prev_b["required_acknowledgements"]

                            # Price change in DB after preview invalidates confirmation_id
                            cid_price = prev_b["confirmation_id"]
                            with SessionCls() as db:
                                d3 = db.get(Dish, "D0003")
                                old_price = d3.price
                                d3.price = old_price + 10
                                db.commit()
                            price_mut = json.loads(
                                (
                                    await s_jain.call_tool(
                                        "place_order",
                                        {"confirmation_id": cid_price, "acknowledgements": [ACK_BUDGET_EXCEEDED]},
                                    )
                                ).content[0].text
                            )
                            assert price_mut["ok"] is False
                            assert price_mut["code"] == "CART_CHANGED"

                            # Restore price and test exact 5-minute TTL boundary
                            with SessionCls() as db:
                                d3 = db.get(Dish, "D0003")
                                d3.price = old_price
                                db.commit()
                            prev_ttl = json.loads((await s_jain.call_tool("preview_order", {})).content[0].text)
                            cid_ttl = prev_ttl["confirmation_id"]
                            with SessionCls() as db:
                                p_row = db.get(Preview, cid_ttl)
                                p_row.expires_at = utcnow() - timedelta(seconds=1)
                                db.commit()
                            expired = json.loads(
                                (
                                    await s_jain.call_tool(
                                        "place_order",
                                        {"confirmation_id": cid_ttl, "acknowledgements": [ACK_BUDGET_EXCEEDED]},
                                    )
                                ).content[0].text
                            )
                            assert expired["ok"] is False
                            assert expired["code"] == "CONFIRMATION_EXPIRED"

                            # Cross-user cart isolation: eggetarian user sees empty cart (not jain's D0003)
                            async with httpx2.AsyncClient(
                                transport=httpx2.ASGITransport(app=app),
                                base_url="http://testserver",
                                headers={"Authorization": f"Bearer {egg_tok}"},
                            ) as h_egg:
                                async with streamable_http_client("http://testserver/mcp", http_client=h_egg) as (re_, we_):
                                    async with ClientSession(re_, we_) as s_egg:
                                        await s_egg.initialize()
                                        egg_cart = json.loads((await s_egg.call_tool("view_cart", {})).content[0].text)
                                        assert egg_cart["items"] == []

                                        # Nonveg dish rejected for eggetarian user
                                        bad_egg = json.loads((await s_egg.call_tool("add_to_cart", {"dish_id": "D0002", "quantity": 1})).content[0].text)
                                        assert bad_egg["ok"] is False
                                        assert bad_egg["code"] == "DIET_VIOLATION"

                                        # Nuts allergy blocks both peanut AND tree_nut (D0003 has tree_nut)
                                        bad_nut = json.loads((await s_egg.call_tool("add_to_cart", {"dish_id": "D0003", "quantity": 1})).content[0].text)
                                        assert bad_nut["ok"] is False
                                        assert bad_nut["code"] == "ALLERGEN_CONFLICT"

                                        # > ₹2,000 cart over MCP requires over_2000 ack
                                        ok_big = json.loads((await s_egg.call_tool("add_to_cart", {"dish_id": "D0001", "quantity": 7, "mode": "set"})).content[0].text)
                                        assert ok_big["ok"] is True
                                        prev_2k = json.loads((await s_egg.call_tool("preview_order", {})).content[0].text)
                                        assert ACK_OVER_2000 in prev_2k["required_acknowledgements"]
                                        no_ack = json.loads((await s_egg.call_tool("place_order", {"confirmation_id": prev_2k["confirmation_id"]})).content[0].text)
                                        assert no_ack["ok"] is False
                                        assert no_ack["code"] == "ACKNOWLEDGEMENTS_REQUIRED"
                                        with_ack = json.loads(
                                            (
                                                await s_egg.call_tool(
                                                    "place_order",
                                                    {"confirmation_id": prev_2k["confirmation_id"], "acknowledgements": [ACK_OVER_2000]},
                                                )
                                            ).content[0].text
                                        )
                                        assert with_ack["ok"] is True

                                        # Closed overnight restaurant (18:00-02:00 at 13:00 IST) rejected via MCP
                                        with SessionCls() as db:
                                            on_r = db.query(Restaurant).filter(Restaurant.open_hours == "18:00-02:00").first()
                                            on_d = db.query(Dish).filter(Dish.restaurant_id == on_r.id, Dish.veg_type == "veg").first()
                                            on_dish_id = on_d.id
                                        closed_add = json.loads((await s_egg.call_tool("add_to_cart", {"dish_id": on_dish_id, "quantity": 1})).content[0].text)
                                        assert closed_add["ok"] is False
                                        assert closed_add["code"] == "RESTAURANT_CLOSED"

                    # Revoke jain_tok via /auth/logout -> /mcp MUST immediately return 401
                    logout_res = await h_jain.post("/auth/logout")
                    assert logout_res.status_code == 200
                    revoked_mcp = await h_jain.post(
                        "/mcp",
                        json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
                        headers={"Accept": "application/json, text/event-stream"},
                    )
                    assert revoked_mcp.status_code == 401
        finally:
            set_eval_ist_override(None)

    anyio.run(_run)

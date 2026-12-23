import sys
from datetime import timedelta
from pathlib import Path
import anyio
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.llm import LLMClient, LLMResponse, LLMUsage, ToolCallSpec  # noqa: E402
from app.agent.loop import run_genie_turn  # noqa: E402
from app.agent.session import session_store  # noqa: E402
from app.db.models import Base, Order, OrderItem, Preview, Restaurant, User, utcnow  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.auth import hash_password, issue_token  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


class ScriptedLLM(LLMClient):
    def __init__(self, script_fn):
        self.script_fn = script_fn
        self.calls = 0

    async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
        self.calls += 1
        return self.script_fn(messages, self.calls)


@pytest.fixture()
def env(tmp_path):
    db_file = tmp_path / "test_phase5.db"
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


def test_g2_usuals_recency_and_policy_recheck(env):
    _, SessionCls = env
    with TestClient(create_app(session_factory=SessionCls)) as client:
        signup = client.post(
            "/auth/signup",
            json={
                "email": "usual@test.com",
                "password": "password123",
                "city": "Bengaluru",
                "address": "Indiranagar",
                "diet": "veg",
                "allergens": [],
                "budget": 1000,
            },
        ).json()
        token = signup["token"]
        user_id = signup["user"]["id"]

        with SessionCls() as db:
            p1 = Preview(id="prev_u1", user_id=user_id, cart_hash="h1", total=343, address="Indiranagar", needs_ack=[], expires_at=utcnow(), used_at=utcnow())
            p2 = Preview(id="prev_u2", user_id=user_id, cart_hash="h2", total=343, address="Indiranagar", needs_ack=[], expires_at=utcnow(), used_at=utcnow())
            db.add_all([p1, p2])
            db.flush()
            o1 = Order(id="ORD-OLD", user_id=user_id, restaurant_id="R001", preview_id="prev_u1", total=343, address="Indiranagar", eta_minutes=20, placed_at=utcnow() - timedelta(days=30))
            o2 = Order(id="ORD-NEW", user_id=user_id, restaurant_id="R001", preview_id="prev_u2", total=343, address="Indiranagar", eta_minutes=20, placed_at=utcnow() - timedelta(hours=2))
            db.add_all([o1, o2])
            db.flush()
            db.add(OrderItem(order_id="ORD-OLD", dish_id="D0001", dish_name="Mysore Masala Dosa", unit_price=343, quantity=1))
            db.add(OrderItem(order_id="ORD-NEW", dish_id="D0003", dish_name="Rava Upma", unit_price=343, quantity=2))
            db.commit()

        # Restrict tree_nut -> D0003 is blocked on re-check while D0001 remains safe
        client.put("/profile", headers={"Authorization": f"Bearer {token}"}, json={"allergens": ["tree_nut"]})
        usuals = client.get("/orders/usuals", headers={"Authorization": f"Bearer {token}"}).json()
        assert usuals["has_history"] is True
        r001 = usuals["restaurants"][0]
        assert any(i["dish_id"] == "D0001" for i in r001["safe_items"])
        assert any(i["dish_id"] == "D0003" for i in r001["blocked_items"])

        added = client.post("/orders/usuals/add", headers={"Authorization": f"Bearer {token}"})
        assert added.status_code == 200
        assert added.json()["cart"]["items"][0]["dish_id"] == "D0001"


def test_genie_clarification_edits_session_allergen_and_confirmation_gate(env):
    app, SessionCls = env

    async def _run():
        async with app.router.lifespan_context(app):
            with SessionCls() as db:
                user = User(
                    email="genie@test.com",
                    password_hash=hash_password("password123"),
                    city="Bengaluru",
                    address="Koramangala 4th Block",
                    diet="veg",
                    allergens=[],
                    budget=1000,
                )
                db.add(user)
                db.flush()
                raw_token, _ = issue_token(db, user)
                db.commit()
                db.refresh(user)

            # Turn 1: vague no-intent -> 1 clarifying question
            t1 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id="s1",
                user_message="something nice",
            )
            assert t1.asked_clarification is True
            assert t1.tool_calls_count == 0

            # Turn 2: missing referent with empty cart -> 1 clarifying question
            t2 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id="s1",
                user_message="make it two",
            )
            assert t2.asked_clarification is True

            # Turn 3: search + add + preview + rogue same-turn place_order blocked by code
            def turn3_script(_messages, call_num):
                if call_num == 1:
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("1", "search_restaurants", {"min_spice": 4})], usage=LLMUsage(100, 20, 0.0001))
                if call_num == 2:
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("2", "add_to_cart", {"dish_id": "D0001", "quantity": 1})], usage=LLMUsage(120, 20, 0.0001))
                if call_num == 3:
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("3", "preview_order", {})], usage=LLMUsage(140, 20, 0.0001))
                if call_num == 4:
                    cid = session_store.get_or_create(user.id, "s1").pending_preview["confirmation_id"]
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("4", "place_order", {"confirmation_id": cid})], usage=LLMUsage(160, 20, 0.0001))
                return LLMResponse(text="Added Mysore Masala Dosa (₹343). Please confirm to place your order.", usage=LLMUsage(180, 30, 0.0001))

            t3 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id="s1",
                user_message="Order spicy veg food, no peanuts",
                llm_client=ScriptedLLM(turn3_script),
            )
            assert t3.order is None
            assert t3.pending_preview is not None
            assert "peanut" in t3.allergen_save_offer
            assert any(s["tool"] == "place_order" and s["result"].get("code") == "USER_CONFIRMATION_REQUIRED" for s in t3.tool_trace)
            search_step = next(s for s in t3.tool_trace if s["tool"] == "search_restaurants")
            assert "peanut" in search_step["args"]["exclude_allergens"]

            # Turn 4: multi-turn cart edit ("make it two") + re-preview (invalidates old preview)
            def turn4_script(_messages, call_num):
                if call_num == 1:
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("5", "add_to_cart", {"dish_id": "D0001", "quantity": 2, "mode": "set"})], usage=LLMUsage(120, 20, 0.0001))
                if call_num == 2:
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("6", "preview_order", {})], usage=LLMUsage(140, 20, 0.0001))
                return LLMResponse(text="Updated quantity to 2 (₹686). Confirm to place?", usage=LLMUsage(150, 20, 0.0001))

            t4 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id="s1",
                user_message="make it two",
                llm_client=ScriptedLLM(turn4_script),
            )
            assert t4.cart["total"] == 686
            assert t4.pending_preview["total"] == 686

            # Turn 5: user confirms in a later turn ("yes") -> place_order succeeds
            def turn5_script(_messages, call_num):
                if call_num == 1:
                    cid = session_store.get_or_create(user.id, "s1").pending_preview["confirmation_id"]
                    return LLMResponse(text="", tool_calls=[ToolCallSpec("7", "place_order", {"confirmation_id": cid})], usage=LLMUsage(100, 20, 0.0001))
                return LLMResponse(text="Order placed!", usage=LLMUsage(120, 15, 0.0001))

            t5 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id="s1",
                user_message="yes",
                llm_client=ScriptedLLM(turn5_script),
            )
            assert t5.order is not None
            assert t5.order["status"] == "PLACED"
            assert t5.order["total"] == 686

    anyio.run(_run)

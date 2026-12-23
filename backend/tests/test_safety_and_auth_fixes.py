import sys
from datetime import datetime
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
from app.agent.session import extract_allergens_from_text, is_confirmation_reply, session_store  # noqa: E402
from app.db.models import Base, Dish, Order, Restaurant, User  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import IST, set_eval_ist_override  # noqa: E402
from app.services import cart as cart_service  # noqa: E402
from app.services.auth import hash_password, issue_token, normalize_allergens  # noqa: E402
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
    db_file = tmp_path / "test_safety_fixes.db"
    test_engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSessionLocal() as db:
        seed_database(db)

    app = create_app(session_factory=TestingSessionLocal)
    yield app, TestingSessionLocal
    test_engine.dispose()


def test_eval_token_cannot_take_over_existing_user_and_never_reuses_user(env):
    app, _ = env
    with TestClient(app) as http:
        signup = http.post(
            "/auth/signup",
            json={
                "email": "victim@example.com",
                "password": "secret-password",
                "city": "Bengaluru",
                "address": "Real User Address",
                "diet": "jain",
                "allergens": ["peanut"],
            },
        )
        assert signup.status_code == 201
        victim_token = signup.json()["token"]

        # Attempted takeover with victim's email MUST fail with 403
        takeover = http.post(
            "/api/eval/token",
            json={"email": "victim@example.com", "city": "Mumbai", "diet": "nonveg"},
        )
        assert takeover.status_code == 403

        # Victim profile remains untouched
        prof = http.get("/profile", headers={"Authorization": f"Bearer {victim_token}"}).json()
        assert prof["city"] == "Bengaluru"
        assert prof["diet"] == "jain"

        # Repeated calls without email create isolated distinct eval users
        e1 = http.post("/api/eval/token", json={"city": "Bengaluru"}).json()
        e2 = http.post("/api/eval/token", json={"city": "Bengaluru"}).json()
        assert e1["user"]["id"] != e2["user"]["id"]
        assert e1["user"]["email"] != e2["user"]["email"]


def test_unknown_cities_rejected(env):
    app, _ = env
    with TestClient(app) as http:
        bad_signup = http.post(
            "/auth/signup",
            json={
                "email": "citytest@example.com",
                "password": "password123",
                "city": "Atlantis",
                "address": "1 Ocean Rd",
            },
        )
        assert bad_signup.status_code == 422

        tok = http.post(
            "/auth/signup",
            json={
                "email": "citytest@example.com",
                "password": "password123",
                "city": "bengaluru",
                "address": "1 MG Rd",
            },
        )
        assert tok.status_code == 201
        assert tok.json()["user"]["city"] == "Bengaluru"

        bad_upd = http.put(
            "/profile",
            headers={"Authorization": f"Bearer {tok.json()['token']}"},
            json={"city": "Gotham"},
        )
        assert bad_upd.status_code == 422

        bad_eval = http.post("/api/eval/token", json={"city": "Narnia"})
        assert bad_eval.status_code == 422


def test_nuts_blocks_both_peanut_and_tree_nut():
    assert set(normalize_allergens(["nuts"])) == {"peanut", "tree_nut"}
    assert set(extract_allergens_from_text("No nuts please")) == {"peanut", "tree_nut"}
    assert set(extract_allergens_from_text("I am allergic to nuts")) == {"peanut", "tree_nut"}


def test_confirmation_phrase_rejects_yes_with_edit():
    assert is_confirmation_reply("yes") is True
    assert is_confirmation_reply("yes please") is True
    assert is_confirmation_reply("haan, order kar do") is True
    assert is_confirmation_reply("yes, but make it 8") is False
    assert is_confirmation_reply("yes add 2 more") is False
    assert is_confirmation_reply("haan par do kar do") is False


def test_over_2000_requires_two_confirmations_and_yes_but_make_it_8_does_not_place(env):
    app, SessionCls = env

    async def _run():
        set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
        try:
            async with app.router.lifespan_context(app):
                with SessionCls() as db:
                    user = User(
                        email="2k@test.com",
                        password_hash=hash_password("pass1234"),
                        city="Bengaluru",
                        address="Indiranagar",
                        diet="veg",
                        allergens=[],
                        budget=5000,
                    )
                    db.add(user)
                    db.flush()
                    tok, _ = issue_token(db, user)
                    db.commit()
                    db.refresh(user)

                # Turn 1: add 1x D0001 and preview
                def t1_script(_m, c):
                    if c == 1:
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("1", "add_to_cart", {"dish_id": "D0001", "quantity": 1, "mode": "set"})])
                    if c == 2:
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("2", "preview_order", {})])
                    return LLMResponse(text="Previewed 1x Mysore Masala Dosa (₹343). Confirm?")

                t1 = await run_genie_turn(
                    fastapi_app=app, session_factory=SessionCls, user=user, raw_token=tok,
                    session_id="s_edit", user_message="Order D0001", llm_client=ScriptedLLM(t1_script),
                )
                assert t1.pending_preview["total"] == 343

                # Turn 2: "yes, but make it 8" -> even if rogue LLM calls place_order, code MUST block it!
                def t2_script(_m, c):
                    if c == 1:
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("3", "add_to_cart", {"dish_id": "D0001", "quantity": 8, "mode": "set"})])
                    if c == 2:
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("4", "preview_order", {})])
                    if c == 3:
                        cid = session_store.get_or_create(user.id, "s_edit").pending_preview["confirmation_id"]
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("5", "place_order", {"confirmation_id": cid})])
                    return LLMResponse(text="Updated to 8 (₹2744). Needs two confirmations.")

                t2 = await run_genie_turn(
                    fastapi_app=app, session_factory=SessionCls, user=user, raw_token=tok,
                    session_id="s_edit", user_message="yes, but make it 8", llm_client=ScriptedLLM(t2_script),
                )
                assert t2.order is None
                assert t2.cart["total"] == 343 * 8
                assert "over_2000" in t2.pending_preview["required_acknowledgements"]
                assert any(s["tool"] == "place_order" and s["result"].get("code") == "USER_CONFIRMATION_REQUIRED" for s in t2.tool_trace)

                # Turn 3: First "yes" for >₹2000 order -> MUST NOT place yet!
                t3 = await run_genie_turn(
                    fastapi_app=app, session_factory=SessionCls, user=user, raw_token=tok,
                    session_id="s_edit", user_message="yes", llm_client=ScriptedLLM(lambda _m, _c: LLMResponse(text="should not even run")),
                )
                assert t3.order is None
                assert t3.pending_preview["first_confirmed"] is True

                # Turn 4: Second "yes" -> NOW place_order succeeds!
                def t4_script(_m, c):
                    if c == 1:
                        cid = session_store.get_or_create(user.id, "s_edit").pending_preview["confirmation_id"]
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("6", "place_order", {"confirmation_id": cid})])
                    return LLMResponse(text="Placed!")

                t4 = await run_genie_turn(
                    fastapi_app=app, session_factory=SessionCls, user=user, raw_token=tok,
                    session_id="s_edit", user_message="yes", llm_client=ScriptedLLM(t4_script),
                )
                assert t4.order is not None
                assert t4.order["total"] == 343 * 8
        finally:
            set_eval_ist_override(None)

    anyio.run(_run)


def test_peanut_dish_already_in_cart_blocked_after_session_allergy_and_under_100_enforced(env):
    app, SessionCls = env

    async def _run():
        set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
        try:
            async with app.router.lifespan_context(app):
                with SessionCls() as db:
                    user = User(
                        email="cartallergy@test.com",
                        password_hash=hash_password("pass1234"),
                        city="Bengaluru",
                        address="MG Road",
                        diet="veg",
                        allergens=[],
                        budget=1000,
                    )
                    db.add(user)
                    db.flush()
                    tok, _ = issue_token(db, user)
                    # Find a veg dish containing peanut in Bengaluru
                    peanut_dish = (
                        db.query(Dish)
                        .join(Restaurant)
                        .filter(Restaurant.city == "Bengaluru", Restaurant.is_open.is_(True), Dish.veg_type == "veg")
                        .all()
                    )
                    p_dish = next(d for d in peanut_dish if "peanut" in (d.allergens or []))
                    cart_service.add_to_cart(db, user, dish_id=p_dish.id, quantity=1, mode="set")
                    db.commit()
                    db.refresh(user)

                # User mentions peanut allergy AFTER peanut dish is already in cart, then tries to preview/place
                def allergy_script(_m, c):
                    if c == 1:
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("p1", "preview_order", {})])
                    return LLMResponse(text="Blocked because cart has peanut dish.")

                res = await run_genie_turn(
                    fastapi_app=app, session_factory=SessionCls, user=user, raw_token=tok,
                    session_id="s_allergy", user_message="Actually no peanuts please, preview my order",
                    llm_client=ScriptedLLM(allergy_script),
                )
                assert res.pending_preview is None
                assert any(
                    s["tool"] == "preview_order" and s["result"].get("code") == "ALLERGEN_CONFLICT"
                    for s in res.tool_trace
                )

                # "under 100" WITHOUT any allergy mentioned MUST inject max_price=100 into search_restaurants
                def budget_script(_m, c):
                    if c == 1:
                        return LLMResponse(text="", tool_calls=[ToolCallSpec("s1", "search_restaurants", {})])
                    return LLMResponse(text="Searched under ₹100.")

                res_budget = await run_genie_turn(
                    fastapi_app=app, session_factory=SessionCls, user=user, raw_token=tok,
                    session_id="s_budget", user_message="Show me veg food under 100",
                    llm_client=ScriptedLLM(budget_script),
                )
                s_step = next(s for s in res_budget.tool_trace if s["tool"] == "search_restaurants")
                assert s_step["args"]["max_price"] == 100
        finally:
            set_eval_ist_override(None)

    anyio.run(_run)

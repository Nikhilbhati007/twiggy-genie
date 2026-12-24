from datetime import datetime
import sys
from pathlib import Path
import anyio
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.llm import LLMClient, LLMResponse, LLMUsage, ToolCallSpec  # noqa: E402
from app.agent.loop import run_genie_turn  # noqa: E402
from app.agent.session import is_new_dish_request, session_store  # noqa: E402
from app.db.models import Base, User  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import IST, set_eval_ist_override  # noqa: E402
from app.services import discovery as discovery_service  # noqa: E402
from app.services.auth import hash_password, issue_token  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_discovery_returns_diagnostics_closed_and_over_budget_alternatives(tmp_path):
    db_file = tmp_path / "rec_flow.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)
        user = User(
            email="chole@test.com",
            password_hash=hash_password("pass1234"),
            city="Bengaluru",
            address="Indiranagar",
            diet="veg",
            allergens=["peanut"],
            budget=600,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        # 1. Exact daytime spicy veg under 300 returns real restaurant & dish IDs
        day_spicy = discovery_service.search_restaurants(
            db, user, max_price=300, min_spice=4, now_ist=datetime(2026, 12, 24, 13, 0, tzinfo=IST)
        )
        assert day_spicy["count"] > 0
        assert day_spicy["empty_reason"] is None
        first_rest = day_spicy["restaurants"][0]
        assert first_rest["id"].startswith("R")
        assert first_rest["is_open_now"] is True
        assert first_rest["dishes"][0]["id"].startswith("D")
        assert first_rest["dishes"][0]["price"] <= 300
        assert first_rest["dishes"][0]["spice_level"] >= 4
        assert "peanut" not in first_rest["dishes"][0]["allergens"]

        # 2. Late-night (23:45 IST) clearly explains closed_now and returns closed alternatives
        night_chole = discovery_service.search_restaurants(
            db, user, query="chole bhature", now_ist=datetime(2026, 12, 24, 23, 45, tzinfo=IST)
        )
        assert night_chole["count"] == 0
        assert night_chole["empty_reason"] == "closed_now"
        assert "closed" in (night_chole["explanation"] or "").lower()
        assert len(night_chole["alternatives"]) > 0
        assert night_chole["alternatives"][0]["is_open_now"] is False
        assert night_chole["alternatives"][0]["open_hours"] == "10:00-23:00"

        # 3. Daytime chole bhature under overly strict ₹100 returns budget_too_low + flagged alternatives
        over_budget = discovery_service.search_restaurants(
            db, user, query="chole bhature", max_price=100, now_ist=datetime(2026, 12, 24, 13, 0, tzinfo=IST)
        )
        assert over_budget["count"] == 0
        assert over_budget["empty_reason"] == "budget_too_low"
        assert len(over_budget["alternatives"]) > 0
        assert over_budget["alternatives"][0]["exceeds_budget"] is True
        assert over_budget["alternatives"][0]["dishes"][0]["exceeds_budget"] is True
        assert over_budget["alternatives"][0]["dishes"][0]["price"] > 100
    engine.dispose()


def test_fresh_dish_request_resets_stale_filters_without_dropping_allergens(tmp_path):
    assert is_new_dish_request("I want chole bhature") is True
    assert is_new_dish_request("Make it Jain-friendly") is False
    assert is_new_dish_request("find something cheaper") is False

    db_file = tmp_path / "rec_reset.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)
        user = User(
            email="reset@test.com",
            password_hash=hash_password("pass1234"),
            city="Bengaluru",
            address="Indiranagar",
            diet="veg",
            allergens=[],
        )
        db.add(user)
        db.flush()
        raw_token, _ = issue_token(db, user)
        db.commit()
        db.refresh(user)

    class SearchLLM(LLMClient):
        def __init__(self):
            self.calls = 0

        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            self.calls += 1
            if self.calls == 1:
                return LLMResponse("", [ToolCallSpec("c1", "search_restaurants", {})], LLMUsage(10, 5, 0.0))
            if self.calls == 2:
                return LLMResponse("Shown spicy options.", usage=LLMUsage(10, 5, 0.0))
            if self.calls == 3:
                return LLMResponse("", [ToolCallSpec("c2", "search_restaurants", {"query": "chole bhature"})], LLMUsage(10, 5, 0.0))
            return LLMResponse("Here is chole bhature.", usage=LLMUsage(10, 5, 0.0))

    app = create_app(session_factory=SessionCls)
    sess_id = "rec_reset_1"
    session_store.reset(user.id, sess_id)
    set_eval_ist_override(datetime(2026, 12, 24, 13, 0, tzinfo=IST))

    async def _run():
        async with app.router.lifespan_context(app):
            llm = SearchLLM()
            t1 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id=sess_id,
                user_message="Find spicy vegetarian food under ₹300, no dairy",
                llm_client=llm,
            )
            assert t1.tool_trace[0]["args"]["max_price"] == 300
            assert t1.tool_trace[0]["args"]["min_spice"] == 4
            assert "dairy" in t1.tool_trace[0]["args"]["exclude_allergens"]

            t2 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id=sess_id,
                user_message="I want chole bhature",
                llm_client=llm,
            )
            args2 = t2.tool_trace[0]["args"]
            # Stale budget/spice MUST NOT leak onto a brand-new dish request
            assert "max_price" not in args2
            assert "min_spice" not in args2
            # Session allergen MUST remain strictly enforced!
            assert "dairy" in args2["exclude_allergens"]
            assert t2.tool_trace[0]["result"]["count"] > 0

    try:
        anyio.run(_run)
    finally:
        set_eval_ist_override(None)
        engine.dispose()

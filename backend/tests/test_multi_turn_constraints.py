import sys
from pathlib import Path
import anyio
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.llm import LLMClient, LLMResponse, LLMUsage, ToolCallSpec  # noqa: E402
from app.agent.loop import run_genie_turn  # noqa: E402
from app.agent.session import (  # noqa: E402
    extract_cuisine_from_text,
    extract_ordinal_index,
    is_change_restaurant_request,
    is_cheaper_request,
    is_jain_request,
    session_store,
)
from app.db.models import Base, User  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.auth import hash_password, issue_token  # noqa: E402
from app.services import discovery as discovery_service  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_multi_turn_intent_extractors():
    assert is_jain_request("Make it Jain-friendly")
    assert is_jain_request("bina pyaaz lehsun")
    assert is_cheaper_request("find something cheaper")
    assert is_cheaper_request("kuch sasta dikhao")
    assert is_change_restaurant_request("change the restaurant")
    assert extract_ordinal_index("remove the second item") == 1
    assert extract_ordinal_index("dusra hata do") == 1
    assert extract_cuisine_from_text("spicy South Indian food") == "South Indian"


def test_multi_turn_preserves_budget_spice_and_adds_jain_filter(tmp_path):
    db_file = tmp_path / "mt.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)
        user = User(
            email="mt@test.com",
            password_hash=hash_password("pass1234"),
            city="Bengaluru",
            address="MG Road",
            diet="veg",
            allergens=[],
        )
        db.add(user)
        db.flush()
        raw_token, _ = issue_token(db, user)
        db.commit()
        db.refresh(user)

    class NaiveSearchLLM(LLMClient):
        def __init__(self):
            self.calls = 0

        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            self.calls += 1
            if self.calls % 2 == 1:
                # Intentionally omit max_price/min_spice/jain_only to prove Python enforces them
                return LLMResponse(
                    text="",
                    tool_calls=[ToolCallSpec(f"c{self.calls}", "search_restaurants", {})],
                    usage=LLMUsage(10, 5, 0.0),
                )
            return LLMResponse(text="Updated results.", usage=LLMUsage(10, 5, 0.0))

    app = create_app(session_factory=SessionCls)
    llm = NaiveSearchLLM()
    sess_id = "mt_test_1"
    session_store.reset(user.id, sess_id)

    async def _run():
        async with app.router.lifespan_context(app):
            t1 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id=sess_id,
                user_message="Find spicy vegetarian food under ₹300",
                llm_client=llm,
            )
            args1 = t1.tool_trace[0]["args"]
            assert args1["max_price"] == 300
            assert args1["min_spice"] == 4

            t2 = await run_genie_turn(
                fastapi_app=app,
                session_factory=SessionCls,
                user=user,
                raw_token=raw_token,
                session_id=sess_id,
                user_message="Make it Jain-friendly",
                llm_client=llm,
            )
            args2 = t2.tool_trace[0]["args"]
            assert args2["max_price"] == 300
            assert args2["min_spice"] == 4
            assert args2["jain_only"] is True

            # Verify every returned dish is genuinely Jain-friendly veg, <= 300, spice >= 4
            for rest in t2.tool_trace[0]["result"].get("restaurants", []):
                for dish in rest["dishes"]:
                    assert dish["veg_type"] == "veg"
                    assert dish["jain_friendly"] is True
                    assert dish["price"] <= 300
                    assert dish["spice_level"] >= 4

            # "find something cheaper" tightens request_budget below shown min price
            sess = session_store.get_or_create(user.id, sess_id)
            if sess.last_shown_dishes:
                prev_min = min(d["price"] for d in sess.last_shown_dishes)
                t3 = await run_genie_turn(
                    fastapi_app=app,
                    session_factory=SessionCls,
                    user=user,
                    raw_token=raw_token,
                    session_id=sess_id,
                    user_message="find something cheaper",
                    llm_client=llm,
                )
                assert t3.tool_trace[0]["args"]["max_price"] <= max(50, prev_min - 1)

    anyio.run(_run)

    with SessionCls() as db:
        u = db.get(User, user.id)
        jain_res = discovery_service.search_restaurants(db, u, jain_only=True)
        for rest in jain_res["restaurants"]:
            for d in rest["dishes"]:
                assert d["veg_type"] == "veg" and d["jain_friendly"] is True

    engine.dispose()

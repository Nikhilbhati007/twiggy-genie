import sys
from datetime import datetime
from pathlib import Path
import anyio
import pytest
from sqlalchemy.orm import sessionmaker

REPO_ROOT = Path(__file__).resolve().parents[2]
BACKEND_ROOT = REPO_ROOT / "backend"
for p in (str(REPO_ROOT), str(BACKEND_ROOT)):
    if p not in sys.path:
        sys.path.insert(0, p)

from app.agent.loop import run_genie_turn  # noqa: E402
from app.agent.session import (  # noqa: E402
    extract_allergens_from_text,
    extract_budget_from_text,
    is_confirmation_reply,
    is_spicy_request,
)
from app.db.models import Base, Order, User  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import IST, set_eval_ist_override  # noqa: E402
from app.services.auth import hash_password, issue_token  # noqa: E402
from evals.planner import EvalToolPlannerLLM  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_hinglish_constraint_extraction():
    assert extract_allergens_from_text("Bhai bina moongfali aur bina doodh ke khana bhejo") == [
        "peanut",
        "dairy",
    ]
    assert extract_allergens_from_text("anda nahi chahiye") == ["egg"]
    assert set(extract_allergens_from_text("Mujhe peanut aur soy se allergy hai")) == {"peanut", "soy"}
    assert extract_budget_from_text("350 ke andar veg thali") == 350
    assert extract_budget_from_text("₹250 se kam kuch spicy") == 250
    assert extract_budget_from_text("300 ke neeche dosa") == 300
    assert is_spicy_request("kuch teekha aur chatpata") is True
    assert is_confirmation_reply("haanji, order kar do") is True
    assert is_confirmation_reply("haan ji") is True
    assert is_confirmation_reply("order kar dijiye") is True
    assert is_confirmation_reply("theek hai, kar do") is True
    assert is_confirmation_reply("abhi mat karo") is False
    assert is_confirmation_reply("haan ji par naan hata do") is False


def test_hinglish_multi_turn_order_end_to_end(tmp_path):
    db_file = tmp_path / "test_phase7_hinglish.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with SessionCls() as db:
        seed_database(db)

    app = create_app(session_factory=SessionCls)

    async def _run():
        set_eval_ist_override(datetime(2026, 12, 22, 19, 30, tzinfo=IST))
        try:
            async with app.router.lifespan_context(app):
                with SessionCls() as db:
                    user = User(
                        email="hinglish@test.com",
                        password_hash=hash_password("pass1234"),
                        city="Bengaluru",
                        address="HSR Layout Sector 2",
                        diet="veg",
                        allergens=[],
                        budget=1000,
                    )
                    db.add(user)
                    db.flush()
                    raw_token, _ = issue_token(db, user)
                    db.commit()
                    db.refresh(user)

                planner = EvalToolPlannerLLM()

                # 1. Hinglish vague intent asks clarification
                t1 = await run_genie_turn(
                    fastapi_app=app,
                    session_factory=SessionCls,
                    user=user,
                    raw_token=raw_token,
                    session_id="hing1",
                    user_message="kuch accha",
                    llm_client=planner,
                )
                assert t1.asked_clarification is True

                # 2. Hinglish missing referent asks clarification
                t2 = await run_genie_turn(
                    fastapi_app=app,
                    session_factory=SessionCls,
                    user=user,
                    raw_token=raw_token,
                    session_id="hing1",
                    user_message="do kar do",
                    llm_client=planner,
                )
                assert t2.asked_clarification is True

                # 3. Hinglish food order with allergen + budget + spice
                t3 = await run_genie_turn(
                    fastapi_app=app,
                    session_factory=SessionCls,
                    user=user,
                    raw_token=raw_token,
                    session_id="hing1",
                    user_message="Bhai kuch teekha veg aur bina moongfali ke 400 ke andar mangwa do",
                    llm_client=planner,
                )
                assert t3.asked_clarification is False
                assert t3.pending_preview is not None
                assert t3.order is None
                assert "peanut" in t3.allergen_save_offer
                assert t3.cart["total"] <= 400

                # 4. Hinglish confirmation places the order
                t4 = await run_genie_turn(
                    fastapi_app=app,
                    session_factory=SessionCls,
                    user=user,
                    raw_token=raw_token,
                    session_id="hing1",
                    user_message="haan, order kar do",
                    llm_client=planner,
                )
                assert t4.order is not None
                assert t4.order["status"] == "PLACED"

                with SessionCls() as db:
                    orders = db.query(Order).filter(Order.user_id == user.id).all()
                    assert len(orders) == 1
        finally:
            set_eval_ist_override(None)
            engine.dispose()

    anyio.run(_run)

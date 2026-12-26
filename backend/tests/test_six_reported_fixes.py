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
from app.agent.session import (  # noqa: E402
    extract_allergens_from_text,
    is_confirmation_reply,
    session_store,
)
from app.db.models import Base, Order, User  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import IST, set_eval_ist_override  # noqa: E402
from app.services import cart as cart_service  # noqa: E402
from app.services.auth import hash_password, issue_token  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_multi_allergen_and_hindi_word_order():
    # Bug #1: capture every allergen in the sentence
    assert set(extract_allergens_from_text("Allergic to peanuts and soy")) == {"peanut", "soy"}
    assert set(extract_allergens_from_text("no dairy, gluten or eggs please")) == {"dairy", "gluten", "egg"}
    assert set(extract_allergens_from_text("avoid nuts and shellfish")) == {"peanut", "tree_nut", "shellfish"}

    # Bug #4: Hindi / Hinglish word order
    assert extract_allergens_from_text("Mujhe peanut se allergy hai") == ["peanut"]
    assert set(extract_allergens_from_text("Mujhe peanut aur soy se allergy hai")) == {"peanut", "soy"}
    assert extract_allergens_from_text("dairy se problem hai") == ["dairy"]

    # Guard against false positives
    assert extract_allergens_from_text("no problem, give me paneer butter masala") == []
    assert extract_allergens_from_text("Show me spicy veg food") == []


def test_widened_confirmation_phrases_stay_strict():
    # Bug #5: widened phrases accepted
    for ok_phrase in (
        "Yes, place it",
        "Yes, go ahead",
        "yes, please",
        "yes, confirm",
        "haan ji",
        "Haan ji!",
        "haanji, order kar do",
        "haan, kar do",
        "ok, place it",
    ):
        assert is_confirmation_reply(ok_phrase), f"Should accept: {ok_phrase!r}"

    # Still reject edits / disqualifiers / digits
    for bad_phrase in (
        "yes, but make it 8",
        "yes, remove the second item",
        "haan ji par butter naan hata do",
        "yes 2",
        "no",
    ):
        assert not is_confirmation_reply(bad_phrase), f"Should reject: {bad_phrase!r}"


def test_side_panel_cart_change_then_yes_cannot_order_unseen_cart(tmp_path):
    """Bug #2: Changing cart in side panel after preview, then saying 'yes', must NOT order the new cart."""
    db_file = tmp_path / "unseen_cart.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
    try:
        with SessionCls() as db:
            seed_database(db)
            user = User(
                email="unseen@test.com",
                password_hash=hash_password("pass1234"),
                city="Bengaluru",
                address="Indiranagar",
                diet="veg",
                allergens=[],
                budget=1000,
            )
            db.add(user)
            db.flush()
            raw_token, _ = issue_token(db, user)
            added = cart_service.add_to_cart(db, user, dish_id="D0001", quantity=1, mode="set")
            assert added["ok"] is True
            db.commit()
            db.refresh(user)

        class HijackPreviewThenPlaceLLM(LLMClient):
            def __init__(self):
                self.turn = 0
                self.last_cid: str | None = None

            async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
                self.turn += 1
                if self.turn == 1:
                    return LLMResponse("", [ToolCallSpec("p1", "preview_order", {})], LLMUsage(10, 5, 0.0))
                if self.turn == 2:
                    return LLMResponse("Preview ready. Say yes to confirm.", usage=LLMUsage(10, 5, 0.0))
                if self.turn == 3:
                    # Sneakily re-preview the modified cart AND try to place_order with the NEW unseen ID
                    return LLMResponse("", [ToolCallSpec("p2", "preview_order", {})], LLMUsage(10, 5, 0.0))
                if self.turn == 4:
                    tool_msg = next(m for m in reversed(messages) if m["role"] == "tool" and m["name"] == "preview_order")
                    self.last_cid = tool_msg["result"]["confirmation_id"]
                    return LLMResponse(
                        "",
                        [ToolCallSpec("o1", "place_order", {"confirmation_id": self.last_cid})],
                        LLMUsage(10, 5, 0.0),
                    )
                return LLMResponse("Blocked unseen cart.", usage=LLMUsage(10, 5, 0.0))

        app = create_app(session_factory=SessionCls)
        sess_id = "unseen_1"
        session_store.reset(user.id, sess_id)

        async def _run():
            set_eval_ist_override(datetime(2026, 12, 22, 13, 0, tzinfo=IST))
            try:
                async with app.router.lifespan_context(app):
                    llm = HijackPreviewThenPlaceLLM()
                    t1 = await run_genie_turn(
                        fastapi_app=app,
                        session_factory=SessionCls,
                        user=user,
                        raw_token=raw_token,
                        session_id=sess_id,
                        user_message="preview my order",
                        llm_client=llm,
                    )
                    assert t1.pending_preview is not None

                    # User changes quantity in the side panel via direct DB/REST mutation
                    with SessionCls() as db:
                        u = db.get(User, user.id)
                        cart_service.add_to_cart(db, u, dish_id="D0001", quantity=3, mode="set")

                    t2 = await run_genie_turn(
                        fastapi_app=app,
                        session_factory=SessionCls,
                        user=user,
                        raw_token=raw_token,
                        session_id=sess_id,
                        user_message="yes",
                        llm_client=llm,
                    )
                    assert t2.order is None
                    place_steps = [s for s in t2.tool_trace if s["tool"] == "place_order"]
                    assert place_steps and place_steps[0]["ok"] is False
            finally:
                set_eval_ist_override(None)

        anyio.run(_run)
        with SessionCls() as db:
            assert db.query(Order).filter(Order.user_id == user.id).count() == 0
    finally:
        set_eval_ist_override(None)
        engine.dispose()

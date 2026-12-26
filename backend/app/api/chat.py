from datetime import datetime
import json
import anyio
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from app.agent.llm import LLMProviderError
from app.agent.loop import run_genie_turn
from app.agent.session import session_store
from app.api.deps import extract_bearer_token, get_current_user
from app.db.models import User
from app.db.session import SessionLocal, get_db
from app.policy.rules import IST, set_eval_ist_override
from app.services.auth import normalize_allergens
from app.services.ratelimit import rate_limiter

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: str = Field(default="default")
    confirm_preview_id: str | None = None
    acknowledgements: list[str] = Field(default_factory=list)
    simulate_daytime: bool = False


def _is_sandbox_demo_user(user: User) -> bool:
    return bool(user.is_eval and user.email.endswith("@demo.twiggy.local"))


class SaveSessionAllergensRequest(BaseModel):
    allergens: list[str]


def _get_session_factory(request: Request) -> sessionmaker[Session]:
    return getattr(request.app.state, "session_factory", SessionLocal)


@router.post("/chat")
async def chat_endpoint(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    rate_limiter.check(f"chat:{current_user.id}", limit=30, window_seconds=60)
    raw_token = extract_bearer_token(request.headers.get("authorization"))
    llm_override = getattr(request.app.state, "llm_client_override", None)
    use_demo_daytime = payload.simulate_daytime and _is_sandbox_demo_user(current_user)
    if use_demo_daytime:
        set_eval_ist_override(datetime(2026, 12, 24, 13, 0, tzinfo=IST))
    try:
        res = await run_genie_turn(
            fastapi_app=request.app,
            session_factory=_get_session_factory(request),
            user=current_user,
            raw_token=raw_token,
            session_id=payload.session_id,
            user_message=payload.message,
            confirm_preview_id=payload.confirm_preview_id,
            acknowledgements=payload.acknowledgements,
            llm_client=llm_override,
        )
    except LLMProviderError as exc:
        raise HTTPException(status_code=exc.status_code, detail=str(exc)) from exc
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc
    finally:
        if use_demo_daytime:
            set_eval_ist_override(None)

    return {
        "reply": res.reply,
        "tool_trace": res.tool_trace,
        "cart": res.cart,
        "pending_preview": res.pending_preview,
        "order": res.order,
        "allergen_save_offer": res.allergen_save_offer,
        "asked_clarification": res.asked_clarification,
        "metrics": {
            "tool_calls": res.tool_calls_count,
            "latency_ms": res.latency_ms,
            "input_tokens": res.input_tokens,
            "output_tokens": res.output_tokens,
            "cost_usd": res.cost_usd,
        },
    }


@router.post("/chat/stream")
async def chat_stream_endpoint(
    payload: ChatRequest,
    request: Request,
    current_user: User = Depends(get_current_user),
):
    rate_limiter.check(f"chat:{current_user.id}", limit=30, window_seconds=60)
    raw_token = extract_bearer_token(request.headers.get("authorization"))
    session_factory = _get_session_factory(request)
    llm_override = getattr(request.app.state, "llm_client_override", None)
    use_demo_daytime = payload.simulate_daytime and _is_sandbox_demo_user(current_user)

    async def event_stream():
        send_stream, receive_stream = anyio.create_memory_object_stream[tuple[str, dict]](64)
        emitted_events: set[str] = set()

        async def _push_event(event_name: str, data: dict) -> None:
            emitted_events.add(event_name)
            await send_stream.send((event_name, data))

        async def _worker() -> None:
            if use_demo_daytime:
                set_eval_ist_override(datetime(2026, 12, 24, 13, 0, tzinfo=IST))
            try:
                res = await run_genie_turn(
                    fastapi_app=request.app,
                    session_factory=session_factory,
                    user=current_user,
                    raw_token=raw_token,
                    session_id=payload.session_id,
                    user_message=payload.message,
                    confirm_preview_id=payload.confirm_preview_id,
                    acknowledgements=payload.acknowledgements,
                    llm_client=llm_override,
                    on_event=_push_event,
                )
                if res.cart is not None and "cart" not in emitted_events:
                    await send_stream.send(("cart", res.cart))
                if res.pending_preview is not None and "preview" not in emitted_events:
                    await send_stream.send(("preview", res.pending_preview))
                if res.order is not None and "order" not in emitted_events:
                    await send_stream.send(("order", res.order))
                if res.allergen_save_offer:
                    await send_stream.send(("allergen_offer", {"allergens": res.allergen_save_offer}))
                await send_stream.send(
                    ("message", {"reply": res.reply, "asked_clarification": res.asked_clarification})
                )
                await send_stream.send(
                    (
                        "done",
                        {
                            "tool_calls": res.tool_calls_count,
                            "latency_ms": res.latency_ms,
                            "input_tokens": res.input_tokens,
                            "output_tokens": res.output_tokens,
                            "cost_usd": res.cost_usd,
                        },
                    )
                )
            except (LLMProviderError, RuntimeError) as exc:
                await send_stream.send(("error", {"error": str(exc)}))
            finally:
                if use_demo_daytime:
                    set_eval_ist_override(None)
                await send_stream.aclose()

        async with anyio.create_task_group() as tg:
            tg.start_soon(_worker)
            async with receive_stream:
                async for event_name, data in receive_stream:
                    yield f"event: {event_name}\ndata: {json.dumps(data)}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")


@router.post("/chat/save-allergens")
def save_session_allergens(
    payload: SaveSessionAllergensRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    merged = normalize_allergens(list(current_user.allergens or []) + payload.allergens)
    current_user.allergens = merged
    db.commit()
    db.refresh(current_user)
    return {"allergens": list(current_user.allergens or [])}


@router.post("/chat/reset")
def reset_chat_session(
    session_id: str = "default",
    current_user: User = Depends(get_current_user),
):
    session_store.reset(current_user.id, session_id)
    return {"reset": True}

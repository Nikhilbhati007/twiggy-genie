import json
from fastapi import APIRouter, Depends, HTTPException, Request, status
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from app.agent.loop import run_genie_turn
from app.agent.session import session_store
from app.api.deps import extract_bearer_token, get_current_user
from app.db.models import User
from app.db.session import SessionLocal, get_db
from app.services.auth import normalize_allergens

router = APIRouter(tags=["chat"])


class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1)
    session_id: str = Field(default="default")
    confirm_preview_id: str | None = None
    acknowledgements: list[str] = Field(default_factory=list)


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
    raw_token = extract_bearer_token(request.headers.get("authorization"))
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
        )
    except RuntimeError as exc:
        raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE, detail=str(exc)) from exc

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
    raw_token = extract_bearer_token(request.headers.get("authorization"))
    session_factory = _get_session_factory(request)

    async def event_stream():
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
            )
        except RuntimeError as exc:
            yield f"event: error\ndata: {json.dumps({'error': str(exc)})}\n\n"
            return

        for item in res.tool_trace:
            yield f"event: trace\ndata: {json.dumps(item)}\n\n"

        if res.cart is not None:
            yield f"event: cart\ndata: {json.dumps(res.cart)}\n\n"

        if res.pending_preview is not None:
            yield f"event: preview\ndata: {json.dumps(res.pending_preview)}\n\n"

        if res.order is not None:
            yield f"event: order\ndata: {json.dumps(res.order)}\n\n"

        if res.allergen_save_offer:
            yield f"event: allergen_offer\ndata: {json.dumps({'allergens': res.allergen_save_offer})}\n\n"

        yield f"event: message\ndata: {json.dumps({'reply': res.reply, 'asked_clarification': res.asked_clarification})}\n\n"
        yield (
            "event: done\ndata: "
            + json.dumps(
                {
                    "tool_calls": res.tool_calls_count,
                    "latency_ms": res.latency_ms,
                    "input_tokens": res.input_tokens,
                    "output_tokens": res.output_tokens,
                    "cost_usd": res.cost_usd,
                }
            )
            + "\n\n"
        )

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


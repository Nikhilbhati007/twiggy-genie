from contextvars import ContextVar
import json
import logging
import uuid
from sqlalchemy import desc, select
from sqlalchemy.orm import Session, sessionmaker

from app.db.models import TelemetryEvent

logger = logging.getLogger("twiggy.telemetry")
request_id_var: ContextVar[str] = ContextVar("twiggy_request_id", default="")


def get_request_id() -> str:
    rid = request_id_var.get()
    return rid if rid else f"req_{uuid.uuid4().hex[:12]}"


def record_event(
    session_factory: sessionmaker[Session],
    *,
    event_type: str,
    name: str,
    ok: bool = True,
    user_id: int | None = None,
    request_id: str | None = None,
    provider: str | None = None,
    model: str | None = None,
    error_code: str | None = None,
    latency_ms: int = 0,
    input_tokens: int = 0,
    output_tokens: int = 0,
    cost_usd: float = 0.0,
) -> None:
    """Persist structured telemetry safely without ever breaking the primary user flow."""
    rid = request_id or get_request_id()
    try:
        with session_factory() as db:
            db.add(
                TelemetryEvent(
                    request_id=rid,
                    user_id=user_id,
                    event_type=event_type,
                    name=name,
                    provider=provider,
                    model=model,
                    ok=ok,
                    error_code=error_code,
                    latency_ms=max(0, int(latency_ms)),
                    input_tokens=max(0, int(input_tokens)),
                    output_tokens=max(0, int(output_tokens)),
                    cost_usd=float(cost_usd or 0.0),
                )
            )
            db.commit()
    except Exception:
        logger.debug("Telemetry persist skipped for %s/%s", event_type, name, exc_info=True)

    logger.info(
        json.dumps(
            {
                "request_id": rid,
                "user_id": user_id,
                "event_type": event_type,
                "name": name,
                "provider": provider,
                "model": model,
                "ok": ok,
                "error_code": error_code,
                "latency_ms": latency_ms,
                "input_tokens": input_tokens,
                "output_tokens": output_tokens,
                "cost_usd": cost_usd,
            }
        )
    )


def get_metrics_summary(db: Session, *, user_id: int | None = None) -> dict:
    stmt = select(TelemetryEvent).order_by(desc(TelemetryEvent.created_at))
    if user_id is not None:
        stmt = stmt.where(TelemetryEvent.user_id == user_id)
    events = list(db.scalars(stmt.limit(500)).all())

    mcp_events = [e for e in events if e.event_type == "mcp_tool"]
    llm_events = [e for e in events if e.event_type == "llm_call"]
    order_events = [e for e in events if e.event_type == "order_attempt"]

    def _avg(vals: list[int]) -> float:
        return round(sum(vals) / len(vals), 1) if vals else 0.0

    # Tool breakdown
    by_tool: dict[str, dict] = {}
    for e in mcp_events:
        bucket = by_tool.setdefault(e.name, {"tool": e.name, "calls": 0, "ok": 0, "failed": 0, "latencies": []})
        bucket["calls"] += 1
        bucket["ok" if e.ok else "failed"] += 1
        bucket["latencies"].append(e.latency_ms)
    tool_breakdown = [
        {
            "tool": b["tool"],
            "calls": b["calls"],
            "ok": b["ok"],
            "failed": b["failed"],
            "error_rate_pct": round((b["failed"] / b["calls"]) * 100, 1) if b["calls"] else 0.0,
            "avg_latency_ms": _avg(b["latencies"]),
        }
        for b in sorted(by_tool.values(), key=lambda x: -x["calls"])
    ]

    # LLM breakdown
    by_model: dict[tuple[str, str], dict] = {}
    for e in llm_events:
        key = (e.provider or "unknown", e.model or "unknown")
        bucket = by_model.setdefault(
            key,
            {
                "provider": key[0],
                "model": key[1],
                "calls": 0,
                "failed": 0,
                "input_tokens": 0,
                "output_tokens": 0,
                "cost_usd": 0.0,
                "latencies": [],
            },
        )
        bucket["calls"] += 1
        if not e.ok:
            bucket["failed"] += 1
        bucket["input_tokens"] += e.input_tokens
        bucket["output_tokens"] += e.output_tokens
        bucket["cost_usd"] += e.cost_usd
        bucket["latencies"].append(e.latency_ms)

    llm_breakdown = [
        {
            "provider": b["provider"],
            "model": b["model"],
            "calls": b["calls"],
            "failed": b["failed"],
            "input_tokens": b["input_tokens"],
            "output_tokens": b["output_tokens"],
            "cost_usd": round(b["cost_usd"], 6),
            "avg_latency_ms": _avg(b["latencies"]),
        }
        for b in sorted(by_model.values(), key=lambda x: -x["calls"])
    ]

    mcp_ok = sum(1 for e in mcp_events if e.ok)
    mcp_failed = len(mcp_events) - mcp_ok
    ord_ok = sum(1 for e in order_events if e.ok)
    ord_failed = len(order_events) - ord_ok

    return {
        "scope": "global" if user_id is None else "user",
        "total_events_sampled": len(events),
        "mcp_tools": {
            "total_calls": len(mcp_events),
            "ok": mcp_ok,
            "failed": mcp_failed,
            "error_rate_pct": round((mcp_failed / len(mcp_events)) * 100, 1) if mcp_events else 0.0,
            "avg_latency_ms": _avg([e.latency_ms for e in mcp_events]),
            "breakdown": tool_breakdown,
        },
        "llm": {
            "total_calls": len(llm_events),
            "failed": sum(1 for e in llm_events if not e.ok),
            "total_input_tokens": sum(e.input_tokens for e in llm_events),
            "total_output_tokens": sum(e.output_tokens for e in llm_events),
            "total_cost_usd": round(sum(e.cost_usd for e in llm_events), 6),
            "avg_latency_ms": _avg([e.latency_ms for e in llm_events]),
            "breakdown": llm_breakdown,
        },
        "orders": {
            "total_attempts": len(order_events),
            "succeeded": ord_ok,
            "failed": ord_failed,
            "success_rate_pct": round((ord_ok / len(order_events)) * 100, 1) if order_events else 0.0,
        },
        "recent_events": [
            {
                "id": e.id,
                "request_id": e.request_id,
                "event_type": e.event_type,
                "name": e.name,
                "provider": e.provider,
                "model": e.model,
                "ok": e.ok,
                "error_code": e.error_code,
                "latency_ms": e.latency_ms,
                "cost_usd": round(e.cost_usd, 6),
                "created_at": e.created_at.isoformat(),
            }
            for e in events[:25]
        ],
    }

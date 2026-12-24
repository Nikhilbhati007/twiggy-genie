import sys
from pathlib import Path
import anyio
import httpx2
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.llm import LLMClient, LLMResponse, LLMUsage, ToolCallSpec  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_request_id_and_user_isolated_metrics_summary(tmp_path):
    db_file = tmp_path / "metrics.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)

    class OneSearchLLM(LLMClient):
        def __init__(self):
            self.calls = 0

        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            self.calls += 1
            if self.calls == 1:
                return LLMResponse(
                    text="",
                    tool_calls=[ToolCallSpec("t1", "search_restaurants", {"min_spice": 4})],
                    usage=LLMUsage(120, 30, 0.0005),
                )
            return LLMResponse(text="Found spicy places.", usage=LLMUsage(150, 20, 0.0004))

    app = create_app(session_factory=SessionCls)

    async def _run():
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                unauth = await client.get("/metrics/summary")
                assert unauth.status_code == 401

                s1 = await client.post("/auth/demo")
                s2 = await client.post("/auth/demo")
                t1, t2 = s1.json()["token"], s2.json()["token"]

                app.state.llm_client_override = OneSearchLLM()
                chat_res = await client.post(
                    "/chat",
                    headers={"Authorization": f"Bearer {t1}", "X-Request-ID": "req_trace_test"},
                    json={"message": "spicy veg food"},
                )
                assert chat_res.status_code == 200
                assert chat_res.headers.get("X-Request-ID") == "req_trace_test"

                m1 = await client.get("/metrics/summary", headers={"Authorization": f"Bearer {t1}"})
                assert m1.status_code == 200
                body1 = m1.json()
                assert body1["scope"] == "user"
                assert body1["mcp_tools"]["total_calls"] >= 1
                assert body1["llm"]["total_calls"] == 2
                assert body1["llm"]["total_input_tokens"] == 270
                assert any(ev["request_id"] == "req_trace_test" for ev in body1["recent_events"])

                # User 2 must NOT see User 1's telemetry
                m2 = await client.get("/metrics/summary", headers={"Authorization": f"Bearer {t2}"})
                assert m2.status_code == 200
                body2 = m2.json()
                assert body2["scope"] == "user"
                assert body2["mcp_tools"]["total_calls"] == 0
                assert body2["llm"]["total_calls"] == 0

    anyio.run(_run)
    engine.dispose()

import json
import sys
from pathlib import Path
import anyio
import httpx
import httpx2
import pytest
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.llm import (  # noqa: E402
    GeminiLLMClient,
    GroqLLMClient,
    LLMClient,
    LLMProviderError,
    LLMResponse,
    LLMUsage,
    ToolCallSpec,
)
from app.db.models import Base  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_gemini3_preserves_thought_signature_across_tool_turns():
    captured_payloads: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content.decode("utf-8"))
        captured_payloads.append(body)
        if len(captured_payloads) == 1:
            return httpx.Response(
                200,
                json={
                    "candidates": [
                        {
                            "content": {
                                "role": "model",
                                "parts": [
                                    {"thought": True, "text": "thinking...", "thoughtSignature": "sig_thought_0"},
                                    {
                                        "thoughtSignature": "sig_fc_1",
                                        "functionCall": {"name": "search_restaurants", "args": {"min_spice": 4}},
                                    },
                                ],
                            }
                        }
                    ],
                    "usageMetadata": {"promptTokenCount": 50, "candidatesTokenCount": 15},
                },
            )
        return httpx.Response(
            200,
            json={
                "candidates": [{"content": {"role": "model", "parts": [{"text": "Found spicy options."}]}}],
                "usageMetadata": {"promptTokenCount": 80, "candidatesTokenCount": 10},
            },
        )

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as mock_http:
            client = GeminiLLMClient("fake-key", "gemini-3.5-flash-lite", http_client=mock_http)
            r1 = await client.generate(
                system_prompt="sys",
                messages=[{"role": "user", "content": "spicy veg food"}],
                tools=[{"name": "search_restaurants", "description": "search", "inputSchema": {"type": "object", "properties": {}}}],
            )
            assert r1.raw_parts is not None
            assert r1.tool_calls[0].name == "search_restaurants"

            r2 = await client.generate(
                system_prompt="sys",
                messages=[
                    {"role": "user", "content": "spicy veg food"},
                    {
                        "role": "assistant",
                        "content": r1.text,
                        "raw_parts": r1.raw_parts,
                        "tool_calls": [{"id": "1", "name": "search_restaurants", "arguments": {"min_spice": 4}}],
                    },
                    {"role": "tool", "tool_call_id": "1", "name": "search_restaurants", "result": {"count": 1}},
                ],
                tools=[],
            )
            assert r2.text == "Found spicy options."

            model_turn = next(c for c in captured_payloads[1]["contents"] if c["role"] == "model")
            assert model_turn["parts"][0]["thoughtSignature"] == "sig_thought_0"
            assert model_turn["parts"][1]["thoughtSignature"] == "sig_fc_1"
            assert model_turn["parts"][1]["functionCall"]["name"] == "search_restaurants"
            assert all(c["role"] in ("user", "model") for c in captured_payloads[1]["contents"])
            fn_turn = next(c for c in captured_payloads[1]["contents"] if "functionResponse" in c["parts"][0])
            assert fn_turn["role"] == "user"

    anyio.run(_run)


def test_llm_errors_raise_clean_provider_error():
    def err_handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(429, json={"error": {"message": "Quota exceeded"}})

    async def _run():
        async with httpx.AsyncClient(transport=httpx.MockTransport(err_handler)) as mock_http:
            g_client = GeminiLLMClient("fake-key", "gemini-3.5-flash-lite", http_client=mock_http)
            with pytest.raises(LLMProviderError) as exc_info:
                await g_client.generate(system_prompt="s", messages=[{"role": "user", "content": "hi"}], tools=[])
            assert exc_info.value.status_code == 429

            q_client = GroqLLMClient("fake-key", "openai/gpt-oss-120b", http_client=mock_http)
            with pytest.raises(LLMProviderError) as exc2:
                await q_client.generate(system_prompt="s", messages=[{"role": "user", "content": "hi"}], tools=[])
            assert exc2.value.status_code == 429

    anyio.run(_run)


def test_chat_stream_emits_incremental_sse_events_and_error_event(tmp_path):
    db_file = tmp_path / "test_stream.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)

    class TwoStepStreamLLM(LLMClient):
        def __init__(self):
            self.calls = 0

        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            self.calls += 1
            if self.calls == 1:
                return LLMResponse(
                    text="",
                    tool_calls=[ToolCallSpec("s1", "search_restaurants", {"min_spice": 4})],
                    usage=LLMUsage(20, 10, 0.0),
                )
            return LLMResponse(text="Here are spicy veg options.", usage=LLMUsage(30, 10, 0.0))

    class FailingLLM(LLMClient):
        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            raise LLMProviderError("Upstream 429 rate limit", status_code=429)

    app = create_app(session_factory=SessionCls)

    async def _run():
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                s = await client.post(
                    "/auth/signup",
                    json={"email": "stream@test.com", "password": "password123", "city": "Bengaluru", "address": "MG Rd"},
                )
                token = s.json()["token"]

                app.state.llm_client_override = TwoStepStreamLLM()
                resp = await client.post(
                    "/chat/stream",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"message": "spicy veg food"},
                )
                assert resp.status_code == 200
                body = resp.text
                assert "event: trace\n" in body
                assert "event: message\n" in body
                assert "event: done\n" in body

                app.state.llm_client_override = FailingLLM()
                chat_err = await client.post(
                    "/chat",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"message": "order dosa"},
                )
                assert chat_err.status_code == 429
                assert "429" in chat_err.json()["detail"]

                err_resp = await client.post(
                    "/chat/stream",
                    headers={"Authorization": f"Bearer {token}"},
                    json={"message": "order dosa"},
                )
                assert err_resp.status_code == 200
                assert "event: error\n" in err_resp.text
                assert "429" in err_resp.text

    anyio.run(_run)
    engine.dispose()

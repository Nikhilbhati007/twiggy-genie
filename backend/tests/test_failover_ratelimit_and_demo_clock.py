import sys
from pathlib import Path
import anyio
from fastapi import HTTPException
import httpx2
import pytest
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.agent.llm import FailoverLLMClient, LLMClient, LLMProviderError, LLMResponse, LLMUsage  # noqa: E402
from app.agent.session import is_budget_clear_request, is_sticky_budget_statement  # noqa: E402
from app.db.models import Base  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.ratelimit import SlidingWindowLimiter  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_failover_llm_switches_on_429_and_records_used_provider():
    class RateLimitedLLM(LLMClient):
        model = "primary-model"

        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            raise LLMProviderError("429 quota exceeded", status_code=429)

    class HealthySecondaryLLM(LLMClient):
        model = "backup-model"

        async def generate(self, *, system_prompt, messages, tools) -> LLMResponse:
            return LLMResponse("Backup reply OK", usage=LLMUsage(10, 5, 0.0001))

    async def _run():
        client = FailoverLLMClient(RateLimitedLLM(), HealthySecondaryLLM())
        resp = await client.generate(system_prompt="sys", messages=[], tools=[])
        assert resp.text == "Backup reply OK"
        assert client.failover_used is True
        assert client.last_used_model == "backup-model"

    anyio.run(_run)


def test_sliding_window_rate_limiter():
    limiter = SlidingWindowLimiter()
    limiter.check("k1", limit=2, window_seconds=60)
    limiter.check("k1", limit=2, window_seconds=60)
    with pytest.raises(HTTPException) as exc:
        limiter.check("k1", limit=2, window_seconds=60)
    assert exc.value.status_code == 429
    assert "Retry-After" in (exc.value.headers or {})


def test_sticky_budget_helpers():
    assert is_sticky_budget_statement("Keep me under ₹300")
    assert is_sticky_budget_statement("my budget is 400")
    assert not is_sticky_budget_statement("I want chole bhature")
    assert is_budget_clear_request("no budget limit")
    assert is_budget_clear_request("ignore budget")


def test_simulate_daytime_only_honored_for_sandbox_demo_accounts(tmp_path):
    db_file = tmp_path / "sim_day.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)

    app = create_app(session_factory=SessionCls)

    async def _run():
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                demo = await client.post("/auth/demo")
                assert demo.status_code == 201
                demo_tok = demo.json()["token"]
                assert demo.json()["user"]["email"].endswith("@demo.twiggy.local")

                # Sandbox demo account gets open daytime results with simulate_daytime=true
                res_demo = await client.get(
                    "/restaurants?simulate_daytime=true",
                    headers={"Authorization": f"Bearer {demo_tok}"},
                )
                assert res_demo.status_code == 200
                assert res_demo.json()["count"] > 0

                # Eval token account (@twiggy.local) must NOT trigger demo daytime override
                ev = await client.post("/api/eval/token", json={"city": "Bengaluru", "diet": "veg"})
                assert ev.status_code == 200
                assert not ev.json()["user"]["email"].endswith("@demo.twiggy.local")

                # Reserved @demo.twiggy.local domain must be rejected on both signup and eval token
                bad_signup = await client.post(
                    "/auth/signup",
                    json={"email": "spoof@demo.twiggy.local", "password": "password123", "city": "Bengaluru"},
                )
                assert bad_signup.status_code == 403
                bad_eval = await client.post(
                    "/api/eval/token",
                    json={"email": "spoof@demo.twiggy.local", "city": "Bengaluru", "diet": "veg"},
                )
                assert bad_eval.status_code == 403

    anyio.run(_run)
    engine.dispose()

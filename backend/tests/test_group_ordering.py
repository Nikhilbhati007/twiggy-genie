from datetime import datetime
import sys
from pathlib import Path
import anyio
import httpx2
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base, Restaurant  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import IST, set_eval_ist_override  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_group_ordering_enforces_strictest_diet_and_allergen_union(tmp_path):
    db_file = tmp_path / "groups.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)
        rest = db.query(Restaurant).filter(Restaurant.city == "Bengaluru").first()
        rest_id = rest.id

    app = create_app(session_factory=SessionCls)

    async def _run():
        async with app.router.lifespan_context(app):
            async with httpx2.AsyncClient(
                transport=httpx2.ASGITransport(app=app),
                base_url="http://testserver",
            ) as client:
                host = await client.post(
                    "/auth/signup",
                    json={
                        "email": "host@test.com",
                        "password": "password123",
                        "city": "Bengaluru",
                        "address": "MG Road",
                        "diet": "nonveg",
                        "allergens": ["peanut"],
                    },
                )
                host_tok = host.json()["token"]
                grp = await client.post(
                    "/groups",
                    headers={"Authorization": f"Bearer {host_tok}"},
                    json={"restaurant_id": rest_id, "host_name": "Nikhil"},
                )
                assert grp.status_code == 201
                code = grp.json()["code"]
                assert grp.json()["effective_diet"] == "nonveg"
                assert grp.json()["effective_allergens"] == ["peanut"]

                # Friend joins with Jain + dairy allergy
                joined = await client.post(
                    f"/groups/{code}/join",
                    json={"name": "Asha", "diet": "jain", "allergens": ["dairy"]},
                )
                assert joined.status_code == 200
                data = joined.json()
                assert data["effective_diet"] == "jain"
                assert set(data["effective_allergens"]) == {"dairy", "peanut"}

                blocked = next((d for d in data["menu"] if not d["allowed"]), None)
                allowed = next((d for d in data["menu"] if d["allowed"]), None)
                if blocked:
                    bad_add = await client.post(
                        f"/groups/{code}/items",
                        json={"dish_id": blocked["id"], "quantity": 1, "added_by": "Asha"},
                    )
                    assert bad_add.status_code == 400
                if allowed:
                    good_add = await client.post(
                        f"/groups/{code}/items",
                        json={"dish_id": allowed["id"], "quantity": 1, "added_by": "Asha"},
                    )
                    assert good_add.status_code == 200
                    assert len(good_add.json()["items"]) == 1

                    # Pin daytime IST so checkout open-hours check is deterministic
                    set_eval_ist_override(datetime(2026, 12, 24, 13, 0, tzinfo=IST))
                    try:
                        co1 = await client.post(
                            f"/groups/{code}/checkout",
                            headers={"Authorization": f"Bearer {host_tok}"},
                        )
                        assert co1.status_code == 200
                        assert co1.json()["ok"] is True

                        # Second checkout on a LOCKED group must be rejected
                        co2 = await client.post(
                            f"/groups/{code}/checkout",
                            headers={"Authorization": f"Bearer {host_tok}"},
                        )
                        assert co2.status_code == 400
                        assert "no longer open" in co2.json()["detail"].lower()
                    finally:
                        set_eval_ist_override(None)

    anyio.run(_run)
    engine.dispose()

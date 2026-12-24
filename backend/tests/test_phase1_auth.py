import sys
from datetime import timedelta
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base, Dish, Restaurant, Token  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.services.auth import hash_token, utcnow  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


@pytest.fixture()
def client(tmp_path):
    db_file = tmp_path / "test_phase1.db"
    test_engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSessionLocal() as db:
        seed_database(db)

    app = create_app(session_factory=TestingSessionLocal)
    with TestClient(app) as test_client:
        yield test_client, TestingSessionLocal


def test_seed_counts_and_ids_are_idempotent(client):
    _, SessionCls = client
    with SessionCls() as db:
        assert db.query(Restaurant).count() == 120
        assert db.query(Dish).count() == 3000
        assert db.get(Restaurant, "R001") is not None
        assert db.get(Restaurant, "R120") is not None
        assert db.get(Dish, "D0001") is not None
        assert db.get(Dish, "D3000") is not None

        # Running seed again stays idempotent
        seed_database(db)
        assert db.query(Restaurant).count() == 120
        assert db.query(Dish).count() == 3000


def test_two_users_cannot_see_each_others_data_and_tokens_are_hashed_and_revocable(client):
    http, SessionCls = client

    res_a = http.post(
        "/auth/signup",
        json={
            "email": "alice@example.com",
            "password": "password123",
            "city": "Bengaluru",
            "address": "12 MG Road",
            "diet": "veg",
            "allergens": ["Peanuts"],
            "budget": 500,
        },
    )
    assert res_a.status_code == 201
    token_a = res_a.json()["token"]
    assert res_a.json()["user"]["allergens"] == ["peanut"]

    # Raw token is never stored in DB — only its SHA-256 hash
    with SessionCls() as db:
        stored = db.query(Token).filter(Token.token_hash == hash_token(token_a)).one_or_none()
        assert stored is not None
        assert stored.token_hash != token_a

    res_b = http.post(
        "/auth/signup",
        json={
            "email": "bob@example.com",
            "password": "password456",
            "city": "Mumbai",
            "address": "99 Marine Drive",
            "diet": "jain",
            "allergens": ["shellfish"],
            "budget": 800,
        },
    )
    assert res_b.status_code == 201
    token_b = res_b.json()["token"]

    # Unauthenticated and forged requests fail
    assert http.get("/profile").status_code == 401
    assert http.get("/profile", headers={"Authorization": "Bearer invalid-token"}).status_code == 401

    # Each user sees strictly their own profile
    prof_a = http.get("/profile", headers={"Authorization": f"Bearer {token_a}"}).json()
    prof_b = http.get("/profile", headers={"Authorization": f"Bearer {token_b}"}).json()
    assert prof_a["email"] == "alice@example.com"
    assert prof_b["email"] == "bob@example.com"
    assert prof_a["id"] != prof_b["id"]

    # Updating Alice (even if attempting to pass extra user_id) only affects Alice
    upd_a = http.put(
        "/profile",
        headers={"Authorization": f"Bearer {token_a}"},
        json={"user_id": prof_b["id"], "address": "42 Indiranagar", "allergens": ["peanuts", "soy"]},
    )
    assert upd_a.status_code == 200
    assert upd_a.json()["id"] == prof_a["id"]
    assert upd_a.json()["allergens"] == ["peanut", "soy"]

    prof_b_after = http.get("/profile", headers={"Authorization": f"Bearer {token_b}"}).json()
    assert prof_b_after["address"] == "99 Marine Drive"
    assert prof_b_after["allergens"] == ["shellfish"]

    # Unknown allergen is rejected
    assert (
        http.put(
            "/profile",
            headers={"Authorization": f"Bearer {token_a}"},
            json={"allergens": ["unknown_allergen"]},
        ).status_code
        == 422
    )

    # Logout revokes token immediately
    assert http.post("/auth/logout", headers={"Authorization": f"Bearer {token_a}"}).status_code == 200
    assert http.get("/profile", headers={"Authorization": f"Bearer {token_a}"}).status_code == 401

    # Expired token is rejected
    with SessionCls() as db:
        t_row = db.query(Token).filter(Token.token_hash == hash_token(token_b)).one()
        t_row.expires_at = utcnow() - timedelta(minutes=1)
        db.commit()
    assert http.get("/profile", headers={"Authorization": f"Bearer {token_b}"}).status_code == 401

    # Login issues a fresh working token
    login_a = http.post("/auth/login", json={"email": "alice@example.com", "password": "password123"})
    assert login_a.status_code == 200
    new_token_a = login_a.json()["token"]
    assert new_token_a != token_a
    assert http.get("/profile", headers={"Authorization": f"Bearer {new_token_a}"}).status_code == 200


def test_eval_token_endpoint(client):
    http, _ = client
    res = http.post(
        "/api/eval/token",
        json={
            "email": "eval1@twiggy.local",
            "city": "Pune",
            "diet": "veg",
            "allergens": ["peanuts"],
            "budget": 400,
        },
    )
    assert res.status_code == 200
    body = res.json()
    assert body["user"]["is_eval"] is True
    assert body["user"]["allergens"] == ["peanut"]
    prof = http.get("/profile", headers={"Authorization": f"Bearer {body['token']}"})
    assert prof.status_code == 200
    assert prof.json()["city"] == "Pune"


def test_demo_sandbox_endpoint_creates_isolated_user_with_seeded_orders(client):
    http, _ = client
    d1 = http.post("/auth/demo")
    d2 = http.post("/auth/demo")
    assert d1.status_code == 201 and d2.status_code == 201
    b1, b2 = d1.json(), d2.json()
    assert b1["user"]["is_eval"] is True
    assert b1["user"]["id"] != b2["user"]["id"]
    assert b1["user"]["email"] != b2["user"]["email"]
    assert b1["user"]["diet"] == "veg"
    assert b1["user"]["allergens"] == ["peanut"]

    orders = http.get("/orders", headers={"Authorization": f"Bearer {b1['token']}"})
    assert orders.status_code == 200
    assert len(orders.json()["orders"]) == 2

    other_orders = http.get("/orders", headers={"Authorization": f"Bearer {b2['token']}"})
    assert {o["order_id"] for o in orders.json()["orders"]}.isdisjoint(
        {o["order_id"] for o in other_orders.json()["orders"]}
    )

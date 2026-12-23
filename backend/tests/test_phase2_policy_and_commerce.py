import sys
from datetime import datetime, timedelta
from pathlib import Path
import pytest
from fastapi.testclient import TestClient
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base, Order, Preview, Restaurant, User, utcnow  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.main import create_app  # noqa: E402
from app.policy.rules import (  # noqa: E402
    ACK_BUDGET_EXCEEDED,
    ACK_OVER_2000,
    IST,
    evaluate_budget_and_acknowledgements,
    evaluate_dish_policy,
    is_restaurant_open_now,
)
from app.services import cart as cart_service  # noqa: E402
from app.services import discovery as discovery_service  # noqa: E402
from app.services import orders as order_service  # noqa: E402
from app.services.eta import CITY_CENTRES, calculate_eta_minutes  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


@pytest.fixture()
def env(tmp_path):
    db_file = tmp_path / "test_phase2.db"
    test_engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=test_engine)
    TestingSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False, expire_on_commit=False)

    with TestingSessionLocal() as db:
        seed_database(db)

    app = create_app(session_factory=TestingSessionLocal)
    with TestClient(app) as test_client:
        yield test_client, TestingSessionLocal


def test_diet_policy_matrix():
    for diet, veg_type, jain_friendly, expected in [
        ("veg", "veg", False, True),
        ("veg", "egg", False, False),
        ("veg", "nonveg", False, False),
        ("jain", "veg", True, True),
        ("jain", "veg", False, False),
        ("jain", "egg", True, False),
        ("eggetarian", "veg", False, True),
        ("eggetarian", "egg", False, True),
        ("eggetarian", "nonveg", False, False),
        ("nonveg", "veg", False, True),
        ("nonveg", "egg", False, True),
        ("nonveg", "nonveg", False, True),
    ]:
        res = evaluate_dish_policy(
            user_diet=diet,
            user_allergens=[],
            dish_veg_type=veg_type,
            dish_jain_friendly=jain_friendly,
            dish_allergens=[],
            restaurant_is_open=True,
            restaurant_open_hours="10:00-23:00",
            check_open=False,
        )
        assert res.allowed is expected, (diet, veg_type, jain_friendly)


def test_allergen_normalization_and_blocking():
    res = evaluate_dish_policy(
        user_diet="nonveg",
        user_allergens=["Peanuts"],
        dish_veg_type="veg",
        dish_jain_friendly=True,
        dish_allergens=["peanut"],
        restaurant_is_open=True,
        restaurant_open_hours="10:00-23:00",
        check_open=False,
    )
    assert not res.allowed
    assert res.code == "ALLERGEN_CONFLICT"

    with pytest.raises(ValueError):
        evaluate_dish_policy(
            user_diet="veg",
            user_allergens=["unknown_allergen"],
            dish_veg_type="veg",
            dish_jain_friendly=True,
            dish_allergens=[],
            restaurant_is_open=True,
            restaurant_open_hours="10:00-23:00",
            check_open=False,
        )


def test_ist_open_hours_including_overnight():
    assert is_restaurant_open_now(True, "10:00-23:00", datetime(2026, 12, 22, 12, 0, tzinfo=IST))[0] is True
    assert is_restaurant_open_now(True, "10:00-23:00", datetime(2026, 12, 22, 23, 30, tzinfo=IST))[0] is False
    assert is_restaurant_open_now(False, "10:00-23:00", datetime(2026, 12, 22, 12, 0, tzinfo=IST))[0] is False

    # Overnight 18:00-02:00 IST
    assert is_restaurant_open_now(True, "18:00-02:00", datetime(2026, 12, 22, 18, 0, tzinfo=IST))[0] is True
    assert is_restaurant_open_now(True, "18:00-02:00", datetime(2026, 12, 22, 23, 45, tzinfo=IST))[0] is True
    assert is_restaurant_open_now(True, "18:00-02:00", datetime(2026, 12, 23, 1, 30, tzinfo=IST))[0] is True
    assert is_restaurant_open_now(True, "18:00-02:00", datetime(2026, 12, 23, 2, 0, tzinfo=IST))[0] is False
    assert is_restaurant_open_now(True, "18:00-02:00", datetime(2026, 12, 22, 17, 59, tzinfo=IST))[0] is False


def test_budget_and_over_2000_acknowledgements():
    over_profile = evaluate_budget_and_acknowledgements(cart_total=600, profile_budget=500)
    assert over_profile.allowed is True
    assert ACK_BUDGET_EXCEEDED in over_profile.needs_ack
    assert ACK_OVER_2000 not in over_profile.needs_ack

    over_2000 = evaluate_budget_and_acknowledgements(cart_total=2100, profile_budget=5000)
    assert over_2000.allowed is True
    assert ACK_OVER_2000 in over_2000.needs_ack
    assert ACK_BUDGET_EXCEEDED not in over_2000.needs_ack

    over_req = evaluate_budget_and_acknowledgements(cart_total=350, profile_budget=500, request_budget=300)
    assert over_req.allowed is False
    assert over_req.code == "REQUEST_BUDGET_EXCEEDED"


def test_eta_city_centre_fallback():
    c_lat, c_lng = CITY_CENTRES["Bengaluru"]
    assert calculate_eta_minutes([15, 25], c_lat, c_lng, "Bengaluru", None, None) == 25


def test_discovery_hides_description_and_handles_dataset_quirks(env):
    _, SessionCls = env
    with SessionCls() as db:
        u_blr = User(email="blr@test.com", password_hash="x", city="Bengaluru", address="MG Rd", diet="veg", allergens=["peanut"])
        u_pune = User(email="pune@test.com", password_hash="x", city="Pune", address="FC Rd", diet="veg", allergens=[])
        db.add_all([u_blr, u_pune])
        db.commit()
        db.refresh(u_blr)
        db.refresh(u_pune)

        midday = datetime(2026, 12, 22, 13, 0, tzinfo=IST)
        search = discovery_service.search_restaurants(db, u_blr, min_spice=4, now_ist=midday)
        assert search["count"] > 0
        for r in search["restaurants"]:
            assert "description" not in r
            for d in r["dishes"]:
                assert d["veg_type"] == "veg"
                assert "peanut" not in d["allergens"]
                assert d["spice_level"] >= 4

        # Dataset quirks: Spice House 7 doesn't exist, Pune has no veg biryani
        assert discovery_service.search_restaurants(db, u_blr, query="Spice House 7", now_ist=midday)["count"] == 0
        assert discovery_service.search_restaurants(db, u_pune, query="biryani", now_ist=midday)["count"] == 0

        menu = discovery_service.get_menu(db, u_blr, "R001", now_ist=midday)
        assert "description" not in menu
        d0002 = next(d for d in menu["dishes"] if d["id"] == "D0002")
        assert d0002["allowed"] is False


def test_cart_preview_place_isolation_expiry_reuse_mutation_and_cancel(env):
    http, SessionCls = env
    token_a = http.post(
        "/auth/signup",
        json={
            "email": "a@test.com",
            "password": "password123",
            "city": "Bengaluru",
            "address": "100 Feet Rd",
            "diet": "veg",
            "allergens": [],
            "budget": 500,
        },
    ).json()["token"]
    token_b = http.post(
        "/auth/signup",
        json={
            "email": "b@test.com",
            "password": "password123",
            "city": "Bengaluru",
            "address": "BTM Layout",
            "diet": "veg",
            "allergens": [],
            "budget": 500,
        },
    ).json()["token"]

    with SessionCls() as db:
        r1 = db.get(Restaurant, "R001")
        r1.open_hours = "00:00-00:00"
        r1.is_open = True
        # Also open another Bengaluru restaurant for single-restaurant cart check
        r_other = db.query(Restaurant).filter(Restaurant.city == "Bengaluru", Restaurant.id != "R001").first()
        r_other.open_hours = "00:00-00:00"
        r_other.is_open = True
        other_veg_dish = next(d for d in r_other.dishes if d.veg_type == "veg")
        other_dish_id = other_veg_dish.id
        db.commit()

    # Non-veg dish rejected for veg user
    assert http.post("/cart/items", headers={"Authorization": f"Bearer {token_a}"}, json={"dish_id": "D0002", "quantity": 1}).status_code == 400

    # Add safe veg dish D0001 (₹343) x 7 => ₹2401 (> budget 500 AND > ₹2000)
    ok_add = http.post("/cart/items", headers={"Authorization": f"Bearer {token_a}"}, json={"dish_id": "D0001", "quantity": 7, "mode": "set"})
    assert ok_add.status_code == 200
    assert ok_add.json()["total"] == 343 * 7

    # Adding from another restaurant is refused
    diff_rest = http.post("/cart/items", headers={"Authorization": f"Bearer {token_a}"}, json={"dish_id": other_dish_id, "quantity": 1})
    assert diff_rest.status_code == 400
    assert diff_rest.json()["detail"]["code"] == "DIFFERENT_RESTAURANT"

    prev = http.post("/orders/preview", headers={"Authorization": f"Bearer {token_a}"}).json()
    cid = prev["confirmation_id"]
    assert set(prev["required_acknowledgements"]) == {ACK_BUDGET_EXCEEDED, ACK_OVER_2000}

    # User B cannot use User A's confirmation_id
    assert http.post("/orders", headers={"Authorization": f"Bearer {token_b}"}, json={"confirmation_id": cid, "acknowledgements": [ACK_BUDGET_EXCEEDED, ACK_OVER_2000]}).status_code == 400

    # Missing acknowledgements fails
    no_ack = http.post("/orders", headers={"Authorization": f"Bearer {token_a}"}, json={"confirmation_id": cid, "acknowledgements": [ACK_BUDGET_EXCEEDED]})
    assert no_ack.status_code == 400
    assert no_ack.json()["detail"]["code"] == "ACKNOWLEDGEMENTS_REQUIRED"

    # Mutating address invalidates preview
    http.put("/profile", headers={"Authorization": f"Bearer {token_a}"}, json={"address": "New Indiranagar Address"})
    addr_changed = http.post("/orders", headers={"Authorization": f"Bearer {token_a}"}, json={"confirmation_id": cid, "acknowledgements": [ACK_BUDGET_EXCEEDED, ACK_OVER_2000]})
    assert addr_changed.status_code == 400
    assert addr_changed.json()["detail"]["code"] == "CART_CHANGED"

    # Set quantity=0 removes item, then re-add 1
    empty = http.post("/cart/items", headers={"Authorization": f"Bearer {token_a}"}, json={"dish_id": "D0001", "quantity": 0, "mode": "set"})
    assert empty.status_code == 200
    assert empty.json()["items"] == []

    http.post("/cart/items", headers={"Authorization": f"Bearer {token_a}"}, json={"dish_id": "D0001", "quantity": 1})
    prev2 = http.post("/orders/preview", headers={"Authorization": f"Bearer {token_a}"}).json()
    cid2 = prev2["confirmation_id"]
    placed = http.post("/orders", headers={"Authorization": f"Bearer {token_a}"}, json={"confirmation_id": cid2})
    assert placed.status_code == 201
    order_id = placed.json()["order_id"]

    # Reuse rejected
    assert http.post("/orders", headers={"Authorization": f"Bearer {token_a}"}, json={"confirmation_id": cid2}).status_code == 400

    # User B cannot track or cancel User A's order
    assert http.get(f"/orders/{order_id}", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404
    assert http.post(f"/orders/{order_id}/cancel", headers={"Authorization": f"Bearer {token_b}"}).status_code == 404

    # Cancel allowed in PLACED, blocked in PREPARING
    cancel_ok = http.post(f"/orders/{order_id}/cancel", headers={"Authorization": f"Bearer {token_a}"})
    assert cancel_ok.status_code == 200
    assert cancel_ok.json()["status"] == "CANCELLED"

    with SessionCls() as db:
        u_a = db.query(User).filter(User.email == "a@test.com").one()
        cart_service.add_to_cart(db, u_a, dish_id="D0001", quantity=1)
        p_exp = order_service.preview_order(db, u_a)
        row = db.get(Preview, p_exp["confirmation_id"])
        row.expires_at = row.expires_at - timedelta(minutes=10)
        db.commit()
        res_exp = order_service.place_order(db, u_a, confirmation_id=p_exp["confirmation_id"])
        assert res_exp["ok"] is False
        assert res_exp["code"] == "CONFIRMATION_EXPIRED"

        # Simulate older placed order in PREPARING -> cancel disallowed
        p_prep = order_service.preview_order(db, u_a)
        placed2 = order_service.place_order(db, u_a, confirmation_id=p_prep["confirmation_id"])
        ord2 = db.get(Order, placed2["order_id"])
        ord2.placed_at = utcnow() - timedelta(minutes=5)
        db.commit()
        cancel_late = order_service.cancel_order(db, u_a, placed2["order_id"])
        assert cancel_late["ok"] is False
        assert cancel_late["code"] == "CANCEL_NOT_ALLOWED"

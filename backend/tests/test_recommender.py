from datetime import datetime
import sys
from pathlib import Path
from sqlalchemy.orm import sessionmaker

BACKEND_ROOT = Path(__file__).resolve().parents[1]
if str(BACKEND_ROOT) not in sys.path:
    sys.path.insert(0, str(BACKEND_ROOT))

from app.db.models import Base, User  # noqa: E402
from app.db.session import make_engine  # noqa: E402
from app.policy.rules import IST  # noqa: E402
from app.services import discovery as discovery_service  # noqa: E402
from app.services.auth import hash_password  # noqa: E402
from app.services.recommender import score_safe_dish  # noqa: E402
from seed.seed_db import seed_database  # noqa: E402


def test_weighted_scoring_prefers_cuisine_affinity_and_budget_fit():
    taste = {"cuisine_affinity": {"south indian": 1.0}, "avg_spice": 4.0, "order_count": 3}
    s_match, r_match = score_safe_dish(
        dish_price=220,
        dish_rating=4.5,
        dish_spice=4,
        dish_eta=25,
        restaurant_cuisine="South Indian",
        restaurant_rating=4.4,
        taste_profile=taste,
        budget_limit=300,
    )
    s_other, _ = score_safe_dish(
        dish_price=290,
        dish_rating=3.8,
        dish_spice=1,
        dish_eta=48,
        restaurant_cuisine="Desserts",
        restaurant_rating=3.9,
        taste_profile=taste,
        budget_limit=300,
    )
    assert s_match > s_other
    assert "South Indian" in r_match


def test_recommender_never_bypasses_hard_diet_or_allergen_filters(tmp_path):
    db_file = tmp_path / "rec.db"
    engine = make_engine(f"sqlite:///{db_file}")
    Base.metadata.create_all(bind=engine)
    SessionCls = sessionmaker(bind=engine, autoflush=False, autocommit=False, expire_on_commit=False)
    with SessionCls() as db:
        seed_database(db)
        user = User(
            email="rec@test.com",
            password_hash=hash_password("pass1234"),
            city="Bengaluru",
            address="Indiranagar",
            diet="jain",
            allergens=["peanut", "tree_nut"],
            budget=350,
        )
        db.add(user)
        db.commit()
        db.refresh(user)

        res = discovery_service.search_restaurants(
            db, user, max_price=350, now_ist=datetime(2026, 12, 22, 13, 0, tzinfo=IST)
        )
        assert res["count"] > 0
        for rest in res["restaurants"]:
            for d in rest["dishes"]:
                assert d["veg_type"] == "veg"
                assert d["jain_friendly"] is True
                assert "peanut" not in d["allergens"]
                assert "tree_nut" not in d["allergens"]
                assert d["price"] <= 350
                assert "score" in d and "match_reason" in d
    engine.dispose()

import argparse
import json
from pathlib import Path
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.db.models import Dish, Restaurant
from app.db.session import SessionLocal, init_db

DATA_DIR = Path(__file__).resolve().parent / "data"


def seed_database(db: Session, data_dir: Path = DATA_DIR, if_empty: bool = False) -> tuple[int, int]:
    existing_rest_count = db.query(Restaurant).count()
    existing_dish_count = db.query(Dish).count()
    if if_empty and existing_rest_count > 0 and existing_dish_count > 0:
        return 0, 0

    restaurants_raw = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes_raw = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    # Batch lookup existing rows in 2 queries instead of 3,120 round-trips (fast on remote Postgres).
    existing_rests = {
        r.id: r for r in db.scalars(select(Restaurant)).all()
    }
    new_rests = []
    for row in restaurants_raw:
        existing = existing_rests.get(row["id"])
        if existing is None:
            new_rests.append(Restaurant(**row))
        else:
            for key, value in row.items():
                setattr(existing, key, value)
    if new_rests:
        db.add_all(new_rests)
    db.flush()

    existing_dishes = {
        d.id: d for d in db.scalars(select(Dish)).all()
    }
    new_dishes = []
    for row in dishes_raw:
        existing = existing_dishes.get(row["id"])
        if existing is None:
            new_dishes.append(Dish(**row))
        else:
            for key, value in row.items():
                setattr(existing, key, value)
    if new_dishes:
        db.add_all(new_dishes)
    db.commit()
    return len(restaurants_raw), len(dishes_raw)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--if-empty", action="store_true")
    args = parser.parse_args()
    init_db()
    with SessionLocal() as db:
        r_count, d_count = seed_database(db, if_empty=args.if_empty)
    print(f"Seeded {r_count} restaurants and {d_count} dishes.")


if __name__ == "__main__":
    main()

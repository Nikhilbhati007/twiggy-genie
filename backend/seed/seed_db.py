import argparse
import json
from pathlib import Path
from sqlalchemy.orm import Session
from app.db.models import Dish, Restaurant
from app.db.session import SessionLocal, init_db

DATA_DIR = Path(__file__).resolve().parent / "data"


def seed_database(db: Session, data_dir: Path = DATA_DIR, if_empty: bool = False) -> tuple[int, int]:
    if if_empty and db.query(Restaurant).count() > 0 and db.query(Dish).count() > 0:
        return 0, 0

    restaurants_raw = json.loads((data_dir / "restaurants.json").read_text(encoding="utf-8"))
    dishes_raw = json.loads((data_dir / "dishes.json").read_text(encoding="utf-8"))

    for row in restaurants_raw:
        existing = db.get(Restaurant, row["id"])
        if existing is None:
            db.add(Restaurant(**row))
        else:
            for key, value in row.items():
                setattr(existing, key, value)
    db.flush()

    for row in dishes_raw:
        existing = db.get(Dish, row["id"])
        if existing is None:
            db.add(Dish(**row))
        else:
            for key, value in row.items():
                setattr(existing, key, value)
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

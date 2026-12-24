from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.db.models import Dish, Restaurant, User
from app.policy.rules import evaluate_dish_policy, is_restaurant_open_now
from app.services.auth import normalize_allergens
from app.services.eta import calculate_eta_minutes
from app.services.recommender import load_user_taste_profile, rank_safe_dishes


class NotFoundError(Exception):
    pass


def _dish_public_dict(dish: Dish, eta_minutes: int) -> dict:
    return {
        "id": dish.id,
        "restaurant_id": dish.restaurant_id,
        "name": dish.name,
        "veg_type": dish.veg_type,
        "jain_friendly": dish.jain_friendly,
        "spice_level": dish.spice_level,
        "allergens": list(dish.allergens or []),
        "price": dish.price,
        "prep_minutes": dish.prep_minutes,
        "rating": dish.rating,
        "eta_minutes": eta_minutes,
    }


def _restaurant_public_dict(restaurant: Restaurant, eta_minutes: int | None) -> dict:
    # Restaurant description is intentionally omitted to prevent prompt injection.
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "price_band": restaurant.price_band,
        "eta_minutes": eta_minutes,
    }


def search_restaurants(
    db: Session,
    user: User,
    *,
    query: str | None = None,
    cuisine: str | None = None,
    max_price: int | None = None,
    min_rating: float | None = None,
    max_eta: int | None = None,
    min_spice: int | None = None,
    exclude_allergens: list[str] | None = None,
    veg_only: bool | None = None,
    jain_only: bool | None = None,
    now_ist: datetime | None = None,
) -> dict:
    extra_allergens = normalize_allergens(exclude_allergens or [])
    stmt = (
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.city == user.city)
    )
    if cuisine:
        stmt = stmt.where(Restaurant.cuisine.ilike(f"%{cuisine.strip()}%"))
    if min_rating is not None:
        stmt = stmt.where(Restaurant.rating >= min_rating)

    restaurants = list(db.scalars(stmt).all())
    taste_profile = load_user_taste_profile(db, user.id)
    effective_budget = max_price if max_price is not None else user.budget
    query_lower = query.strip().lower() if query and query.strip() else None

    results: list[dict] = []
    for rest in restaurants:
        open_ok, _ = is_restaurant_open_now(rest.is_open, rest.open_hours, now_ist=now_ist)
        if not open_ok:
            continue

        rest_matches_query = (
            query_lower is not None
            and (query_lower in rest.name.lower() or query_lower in rest.cuisine.lower())
        )

        safe_dishes: list[dict] = []
        for dish in rest.dishes:
            if veg_only and dish.veg_type != "veg":
                continue
            if jain_only and not (dish.veg_type == "veg" and dish.jain_friendly):
                continue
            if max_price is not None and dish.price > max_price:
                continue
            if min_spice is not None and dish.spice_level < min_spice:
                continue

            verdict = evaluate_dish_policy(
                user_diet=user.diet,
                user_allergens=user.allergens,
                dish_veg_type=dish.veg_type,
                dish_jain_friendly=dish.jain_friendly,
                dish_allergens=dish.allergens,
                restaurant_is_open=rest.is_open,
                restaurant_open_hours=rest.open_hours,
                extra_allergens=extra_allergens,
                now_ist=now_ist,
                check_open=False,
            )
            if not verdict.allowed:
                continue

            dish_eta = calculate_eta_minutes(
                dish.prep_minutes,
                rest.lat,
                rest.lng,
                user.city,
                user.lat,
                user.lng,
            )
            if max_eta is not None and dish_eta > max_eta:
                continue

            if query_lower is not None and not rest_matches_query:
                if query_lower not in dish.name.lower():
                    continue

            safe_dishes.append(_dish_public_dict(dish, dish_eta))

        if not safe_dishes:
            continue

        safe_dishes = rank_safe_dishes(
            safe_dishes,
            restaurant_cuisine=rest.cuisine,
            restaurant_rating=rest.rating,
            taste_profile=taste_profile,
            budget_limit=effective_budget,
            min_spice_req=min_spice,
        )
        best_eta = min(d["eta_minutes"] for d in safe_dishes)
        item = _restaurant_public_dict(rest, best_eta)
        item["dishes"] = safe_dishes
        results.append(item)

    results.sort(key=lambda r: (-r["rating"], r["eta_minutes"] or 999))
    return {
        "city": user.city,
        "count": len(results),
        "restaurants": results,
    }


def get_menu(
    db: Session,
    user: User,
    restaurant_id: str,
    *,
    extra_allergens: list[str] | None = None,
    now_ist: datetime | None = None,
) -> dict:
    rest = db.scalar(
        select(Restaurant)
        .options(selectinload(Restaurant.dishes))
        .where(Restaurant.id == restaurant_id)
    )
    if rest is None:
        raise NotFoundError(f"Restaurant '{restaurant_id}' not found")

    norm_extra = normalize_allergens(extra_allergens or [])
    open_ok, open_reason = is_restaurant_open_now(rest.is_open, rest.open_hours, now_ist=now_ist)

    dishes_out: list[dict] = []
    for dish in sorted(rest.dishes, key=lambda d: d.id):
        verdict = evaluate_dish_policy(
            user_diet=user.diet,
            user_allergens=user.allergens,
            dish_veg_type=dish.veg_type,
            dish_jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
            restaurant_is_open=rest.is_open,
            restaurant_open_hours=rest.open_hours,
            extra_allergens=norm_extra,
            now_ist=now_ist,
            check_open=True,
        )
        eta = calculate_eta_minutes(
            dish.prep_minutes,
            rest.lat,
            rest.lng,
            user.city,
            user.lat,
            user.lng,
        )
        entry = _dish_public_dict(dish, eta)
        entry["allowed"] = verdict.allowed
        entry["blocked_reason"] = "; ".join(verdict.reasons) if not verdict.allowed else None
        dishes_out.append(entry)

    rest_dict = _restaurant_public_dict(
        rest,
        min((d["eta_minutes"] for d in dishes_out), default=None),
    )
    rest_dict["is_open_now"] = open_ok
    rest_dict["closed_reason"] = open_reason
    rest_dict["dishes"] = dishes_out
    return rest_dict


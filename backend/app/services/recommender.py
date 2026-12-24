"""Content-based weighted dish ranking engine.

Safety invariant: This module NEVER relaxes or bypasses dietary, allergen,
budget, or open-hours rules. Callers must pass only dishes that already passed
deterministic hard filtering via evaluate_dish_policy().
"""

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.db.models import Dish, Order, Restaurant, User


def load_user_taste_profile(db: Session, user_id: int) -> dict:
    """Derive cuisine affinity and average spice preference from past non-cancelled orders."""
    orders = db.scalars(
        select(Order)
        .options(selectinload(Order.restaurant), selectinload(Order.items))
        .where(Order.user_id == user_id, Order.cancelled_at.is_(None))
        .order_by(Order.placed_at.desc())
        .limit(20)
    ).all()

    cuisine_counts: dict[str, int] = {}
    dish_ids: list[str] = []
    for order in orders:
        if order.restaurant and order.restaurant.cuisine:
            key = order.restaurant.cuisine.lower()
            cuisine_counts[key] = cuisine_counts.get(key, 0) + 1
        for item in order.items:
            dish_ids.append(item.dish_id)

    avg_spice: float | None = None
    if dish_ids:
        dishes = db.scalars(select(Dish).where(Dish.id.in_(set(dish_ids)))).all()
        if dishes:
            avg_spice = sum(d.spice_level for d in dishes) / len(dishes)

    total_orders = sum(cuisine_counts.values())
    cuisine_affinity = (
        {k: v / total_orders for k, v in cuisine_counts.items()} if total_orders > 0 else {}
    )
    return {
        "cuisine_affinity": cuisine_affinity,
        "avg_spice": avg_spice,
        "order_count": len(orders),
    }


def score_safe_dish(
    *,
    dish_price: int,
    dish_rating: float,
    dish_spice: int,
    dish_eta: int,
    restaurant_cuisine: str,
    restaurant_rating: float,
    taste_profile: dict,
    budget_limit: int | None = None,
    min_spice_req: int | None = None,
) -> tuple[float, str]:
    """Return (weighted_score_0_to_100, concise_match_reason) for a policy-safe dish."""
    # 1. Quality / rating (30%)
    quality_score = max(0.0, min(1.0, ((dish_rating * 0.6) + (restaurant_rating * 0.4)) / 5.0))

    # 2. Cuisine affinity from order history (25%)
    affinity_map: dict[str, float] = taste_profile.get("cuisine_affinity") or {}
    cuisine_key = (restaurant_cuisine or "").lower()
    cuisine_score = affinity_map.get(cuisine_key, 0.35 if not affinity_map else 0.2)

    # 3. Price fit vs. active/profile budget (20%)
    if budget_limit and budget_limit > 0:
        ratio = dish_price / budget_limit
        price_score = max(0.0, min(1.0, 1.0 - max(0.0, ratio - 0.55)))
    else:
        price_score = max(0.0, min(1.0, 1.0 - (dish_price / 1000.0)))

    # 4. Spice alignment (15%)
    target_spice = min_spice_req if min_spice_req is not None else taste_profile.get("avg_spice")
    if target_spice is not None:
        spice_score = max(0.0, min(1.0, 1.0 - abs(dish_spice - target_spice) / 5.0))
    else:
        spice_score = 0.6

    # 5. ETA speed (10%)
    eta_score = max(0.0, min(1.0, 1.0 - max(0, dish_eta - 15) / 45.0))

    total = (
        0.30 * quality_score
        + 0.25 * cuisine_score
        + 0.20 * price_score
        + 0.15 * spice_score
        + 0.10 * eta_score
    ) * 100.0

    reasons: list[str] = []
    if cuisine_key in affinity_map:
        reasons.append(f"Matches your {restaurant_cuisine} history")
    if dish_rating >= 4.4 or restaurant_rating >= 4.3:
        reasons.append("Top rated")
    if budget_limit and dish_price <= budget_limit:
        reasons.append(f"Within ₹{budget_limit}")
    if min_spice_req and dish_spice >= min_spice_req:
        reasons.append("Spicy pick")
    if dish_eta <= 30:
        reasons.append("Fast ETA")
    if not reasons:
        reasons.append("Policy-safe match")

    return round(total, 1), " · ".join(reasons[:2])


def rank_safe_dishes(
    dishes: list[dict],
    *,
    restaurant_cuisine: str,
    restaurant_rating: float,
    taste_profile: dict,
    budget_limit: int | None = None,
    min_spice_req: int | None = None,
) -> list[dict]:
    enriched = []
    for d in dishes:
        score, reason = score_safe_dish(
            dish_price=int(d["price"]),
            dish_rating=float(d["rating"]),
            dish_spice=int(d["spice_level"]),
            dish_eta=int(d["eta_minutes"]),
            restaurant_cuisine=restaurant_cuisine,
            restaurant_rating=restaurant_rating,
            taste_profile=taste_profile,
            budget_limit=budget_limit,
            min_spice_req=min_spice_req,
        )
        enriched.append({**d, "score": score, "match_reason": reason})
    enriched.sort(key=lambda x: (-x["score"], -x["rating"], x["price"], x["eta_minutes"]))
    return enriched

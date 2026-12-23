from collections import defaultdict
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.db.models import Dish, Order, Restaurant, User, utcnow
from app.policy.rules import evaluate_dish_policy
from app.services import cart as cart_service
from app.services.auth import ensure_utc
from app.services.eta import calculate_eta_minutes


def get_usual_orders(
    db: Session,
    user: User,
    *,
    extra_allergens: list[str] | None = None,
    now_ist: datetime | None = None,
) -> dict:
    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.restaurant))
            .where(Order.user_id == user.id, Order.cancelled_at.is_(None))
            .order_by(Order.placed_at.desc())
        ).all()
    )
    if not orders:
        return {"has_history": False, "restaurants": []}

    now = ensure_utc(utcnow())
    rest_scores: dict[str, float] = defaultdict(float)
    dish_scores: dict[tuple[str, str], float] = defaultdict(float)
    dish_counts: dict[tuple[str, str], int] = defaultdict(int)
    latest_qty: dict[tuple[str, str], int] = {}

    for order in orders:
        age_days = max(0.0, (now - ensure_utc(order.placed_at)).total_seconds() / 86400.0)
        recency_weight = 1.0 / (1.0 + age_days / 7.0)
        for item in order.items:
            key = (order.restaurant_id, item.dish_id)
            rest_scores[order.restaurant_id] += recency_weight * item.quantity
            dish_scores[key] += recency_weight * item.quantity
            dish_counts[key] += 1
            if key not in latest_qty:
                latest_qty[key] = item.quantity

    ranked_rest_ids = sorted(rest_scores.keys(), key=lambda rid: -rest_scores[rid])
    restaurants_out: list[dict] = []

    for rid in ranked_rest_ids[:3]:
        rest = db.get(Restaurant, rid)
        if rest is None:
            continue
        keys_for_rest = [k for k in dish_scores if k[0] == rid]
        keys_for_rest.sort(key=lambda k: -dish_scores[k])

        safe_items: list[dict] = []
        blocked_items: list[dict] = []
        prep_times: list[int] = []
        for _, did in keys_for_rest[:5]:
            dish = db.get(Dish, did)
            if dish is None:
                continue
            prep_times.append(dish.prep_minutes)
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
                check_open=True,
            )
            entry = {
                "dish_id": dish.id,
                "name": dish.name,
                "price": dish.price,
                "quantity": latest_qty[(rid, did)],
                "times_ordered": dish_counts[(rid, did)],
                "score": round(dish_scores[(rid, did)], 3),
                "allowed": verdict.allowed,
                "blocked_reason": "; ".join(verdict.reasons) if not verdict.allowed else None,
            }
            if verdict.allowed:
                safe_items.append(entry)
            else:
                blocked_items.append(entry)

        eta = calculate_eta_minutes(
            prep_times or [15],
            rest.lat,
            rest.lng,
            user.city,
            user.lat,
            user.lng,
        )
        restaurants_out.append(
            {
                "restaurant_id": rest.id,
                "restaurant_name": rest.name,
                "city": rest.city,
                "cuisine": rest.cuisine,
                "eta_minutes": eta,
                "score": round(rest_scores[rid], 3),
                "safe_items": safe_items,
                "blocked_items": blocked_items,
            }
        )

    return {
        "has_history": True,
        "restaurants": restaurants_out,
    }


def add_usual_to_cart(
    db: Session,
    user: User,
    *,
    restaurant_id: str | None = None,
    extra_allergens: list[str] | None = None,
    now_ist: datetime | None = None,
) -> dict:
    usuals = get_usual_orders(db, user, extra_allergens=extra_allergens, now_ist=now_ist)
    if not usuals["has_history"] or not usuals["restaurants"]:
        return {"ok": False, "code": "NO_ORDER_HISTORY", "reason": "No past orders found to build a usual order."}

    if restaurant_id:
        target = next((r for r in usuals["restaurants"] if r["restaurant_id"] == restaurant_id), None)
        if target is None:
            return {"ok": False, "code": "USUAL_NOT_FOUND", "reason": f"No usual order found for {restaurant_id}."}
    else:
        target = usuals["restaurants"][0]

    if not target["safe_items"]:
        reasons = [b["blocked_reason"] for b in target["blocked_items"] if b.get("blocked_reason")]
        return {
            "ok": False,
            "code": "USUAL_BLOCKED_BY_POLICY",
            "reason": "; ".join(reasons) or "Your usual items are currently unavailable or blocked by policy.",
            "blocked_items": target["blocked_items"],
        }

    added: list[dict] = []
    skipped: list[dict] = list(target["blocked_items"])
    last_cart = None
    for item in target["safe_items"]:
        res = cart_service.add_to_cart(
            db,
            user,
            dish_id=item["dish_id"],
            quantity=item["quantity"],
            mode="add",
            extra_allergens=extra_allergens,
            now_ist=now_ist,
        )
        if res["ok"]:
            added.append(item)
            last_cart = res["cart"]
        else:
            if res.get("code") == "DIFFERENT_RESTAURANT":
                return res
            skipped.append({**item, "blocked_reason": res.get("reason")})

    if not added:
        return {
            "ok": False,
            "code": "USUAL_ADD_FAILED",
            "reason": "Could not add usual items to cart.",
            "blocked_items": skipped,
        }

    return {
        "ok": True,
        "restaurant_id": target["restaurant_id"],
        "restaurant_name": target["restaurant_name"],
        "added_items": added,
        "skipped_items": skipped,
        "cart": last_cart,
    }

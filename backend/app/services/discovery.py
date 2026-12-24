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


def _restaurant_public_dict(
    restaurant: Restaurant,
    eta_minutes: int | None,
    *,
    is_open_now: bool = True,
    closed_reason: str | None = None,
) -> dict:
    # Restaurant description is intentionally omitted to prevent prompt injection.
    return {
        "id": restaurant.id,
        "name": restaurant.name,
        "city": restaurant.city,
        "cuisine": restaurant.cuisine,
        "rating": restaurant.rating,
        "open_hours": restaurant.open_hours,
        "is_open": restaurant.is_open,
        "is_open_now": is_open_now,
        "closed_reason": closed_reason,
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
    closed_matches: list[dict] = []
    above_budget_matches: list[dict] = []
    token_matches: list[dict] = []
    query_tokens = [tok for tok in (query_lower or "").split() if len(tok) >= 3]

    for rest in restaurants:
        open_ok, closed_reason = is_restaurant_open_now(rest.is_open, rest.open_hours, now_ist=now_ist)

        rest_matches_query = (
            query_lower is not None
            and (query_lower in rest.name.lower() or query_lower in rest.cuisine.lower())
        )

        safe_dishes: list[dict] = []
        safe_over_budget: list[dict] = []
        safe_token_dishes: list[dict] = []
        for dish in rest.dishes:
            if veg_only and dish.veg_type != "veg":
                continue
            if jain_only and not (dish.veg_type == "veg" and dish.jain_friendly):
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

            dish_name_lower = dish.name.lower()
            exact_query_hit = (
                query_lower is None
                or rest_matches_query
                or query_lower in dish_name_lower
            )
            if exact_query_hit:
                if max_price is not None and dish.price > max_price:
                    safe_over_budget.append({**_dish_public_dict(dish, dish_eta), "exceeds_budget": True})
                else:
                    safe_dishes.append(_dish_public_dict(dish, dish_eta))
            elif query_tokens and any(tok in dish_name_lower or tok in rest.cuisine.lower() for tok in query_tokens):
                if max_price is None or dish.price <= max_price:
                    safe_token_dishes.append(_dish_public_dict(dish, dish_eta))

        if open_ok:
            if safe_dishes:
                safe_dishes = rank_safe_dishes(
                    safe_dishes,
                    restaurant_cuisine=rest.cuisine,
                    restaurant_rating=rest.rating,
                    taste_profile=taste_profile,
                    budget_limit=effective_budget,
                    min_spice_req=min_spice,
                )
                best_eta = min(d["eta_minutes"] for d in safe_dishes)
                item = _restaurant_public_dict(rest, best_eta, is_open_now=True)
                item["dishes"] = safe_dishes
                results.append(item)
            elif safe_over_budget:
                safe_over_budget = rank_safe_dishes(
                    safe_over_budget,
                    restaurant_cuisine=rest.cuisine,
                    restaurant_rating=rest.rating,
                    taste_profile=taste_profile,
                    budget_limit=None,
                    min_spice_req=min_spice,
                )
                best_eta = min(d["eta_minutes"] for d in safe_over_budget)
                item = _restaurant_public_dict(rest, best_eta, is_open_now=True)
                item["exceeds_budget"] = True
                item["dishes"] = safe_over_budget
                above_budget_matches.append(item)
            elif safe_token_dishes:
                safe_token_dishes = rank_safe_dishes(
                    safe_token_dishes,
                    restaurant_cuisine=rest.cuisine,
                    restaurant_rating=rest.rating,
                    taste_profile=taste_profile,
                    budget_limit=effective_budget,
                    min_spice_req=min_spice,
                )
                best_eta = min(d["eta_minutes"] for d in safe_token_dishes)
                item = _restaurant_public_dict(rest, best_eta, is_open_now=True)
                item["dishes"] = safe_token_dishes
                token_matches.append(item)
        elif safe_dishes:
            best_eta = min(d["eta_minutes"] for d in safe_dishes)
            item = _restaurant_public_dict(
                rest,
                best_eta,
                is_open_now=False,
                closed_reason=closed_reason or f"Closed right now (open {rest.open_hours} IST)",
            )
            item["dishes"] = sorted(safe_dishes, key=lambda d: (-d["rating"], d["price"]))
            closed_matches.append(item)

    results.sort(key=lambda r: (-r["rating"], r["eta_minutes"] or 999))
    above_budget_matches.sort(key=lambda r: (min(d["price"] for d in r["dishes"]), -r["rating"]))
    token_matches.sort(key=lambda r: (-r["rating"], r["eta_minutes"] or 999))
    closed_matches.sort(key=lambda r: (-r["rating"], r["eta_minutes"] or 999))

    empty_reason: str | None = None
    explanation: str | None = None
    alternatives: list[dict] = []
    if not results:
        if above_budget_matches:
            empty_reason = "budget_too_low"
            min_alt_price = min(d["price"] for r in above_budget_matches for d in r["dishes"])
            explanation = (
                f"No exact matches within ₹{max_price}, but found {len(above_budget_matches)} open "
                f"policy-safe restaurant(s) starting at ₹{min_alt_price}."
            )
            alternatives = above_budget_matches[:4]
        elif token_matches:
            empty_reason = "closest_match"
            explanation = (
                f"No exact match for '{query}', showing {len(token_matches)} closest open policy-safe option(s)."
            )
            alternatives = token_matches[:4]
        elif closed_matches:
            empty_reason = "closed_now"
            hours = sorted({r["open_hours"] for r in closed_matches})
            explanation = (
                f"All {len(closed_matches)} matching restaurant(s) in {user.city} are currently closed "
                f"(open {', '.join(hours)} IST)."
            )
            alternatives = closed_matches[:4]
        else:
            empty_reason = "no_matching_dish"
            explanation = f"No restaurants or dishes matched your filters in {user.city}."

    return {
        "city": user.city,
        "count": len(results),
        "restaurants": results,
        "empty_reason": empty_reason,
        "explanation": explanation,
        "alternatives": alternatives,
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


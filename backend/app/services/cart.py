import hashlib
import json
from datetime import datetime
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload
from app.db.models import Cart, CartItem, Dish, Restaurant, User, utcnow
from app.policy.rules import evaluate_budget_and_acknowledgements, evaluate_dish_policy
from app.services.eta import calculate_eta_minutes


def compute_cart_hash(cart: Cart | None, address: str) -> str:
    if cart is None or not cart.items:
        payload = {"restaurant_id": None, "items": [], "address": address}
    else:
        items_data = sorted(
            [
                {
                    "dish_id": item.dish_id,
                    "quantity": item.quantity,
                    "price": item.dish.price,
                }
                for item in cart.items
            ],
            key=lambda x: x["dish_id"],
        )
        payload = {
            "restaurant_id": cart.restaurant_id,
            "items": items_data,
            "address": address,
        }
    encoded = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(encoded).hexdigest()


def _load_user_cart(db: Session, user_id: int) -> Cart | None:
    return db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user_id)
    )


def view_cart(
    db: Session,
    user: User,
    *,
    extra_allergens: list[str] | None = None,
    request_budget: int | None = None,
    now_ist: datetime | None = None,
) -> dict:
    cart = _load_user_cart(db, user.id)
    if cart is None or not cart.items:
        return {
            "restaurant_id": None,
            "restaurant_name": None,
            "version": 0,
            "items": [],
            "total": 0,
            "eta_minutes": None,
            "warnings": [],
            "needs_ack": [],
        }

    total = sum(item.dish.price * item.quantity for item in cart.items)
    prep_times = [item.dish.prep_minutes for item in cart.items]
    eta_minutes = calculate_eta_minutes(
        prep_times,
        cart.restaurant.lat,
        cart.restaurant.lng,
        user.city,
        user.lat,
        user.lng,
    )

    warnings: list[str] = []
    for item in cart.items:
        verdict = evaluate_dish_policy(
            user_diet=user.diet,
            user_allergens=user.allergens,
            dish_veg_type=item.dish.veg_type,
            dish_jain_friendly=item.dish.jain_friendly,
            dish_allergens=item.dish.allergens,
            restaurant_is_open=cart.restaurant.is_open,
            restaurant_open_hours=cart.restaurant.open_hours,
            extra_allergens=extra_allergens,
            now_ist=now_ist,
            check_open=True,
        )
        if not verdict.allowed:
            warnings.extend(f"{item.dish.name}: {r}" for r in verdict.reasons)

    budget_eval = evaluate_budget_and_acknowledgements(
        cart_total=total,
        profile_budget=user.budget,
        request_budget=request_budget,
    )
    warnings.extend(budget_eval.reasons)
    warnings.extend(budget_eval.warnings)

    return {
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": cart.restaurant.name,
        "version": cart.version,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish.name,
                "unit_price": item.dish.price,
                "quantity": item.quantity,
                "line_total": item.dish.price * item.quantity,
                "prep_minutes": item.dish.prep_minutes,
            }
            for item in cart.items
        ],
        "total": total,
        "eta_minutes": eta_minutes,
        "warnings": list(dict.fromkeys(warnings)),
        "needs_ack": budget_eval.needs_ack,
    }


def add_to_cart(
    db: Session,
    user: User,
    *,
    dish_id: str,
    quantity: int = 1,
    mode: str = "add",
    extra_allergens: list[str] | None = None,
    request_budget: int | None = None,
    now_ist: datetime | None = None,
) -> dict:
    if mode not in ("add", "set"):
        return {"ok": False, "code": "INVALID_MODE", "reason": "mode must be 'add' or 'set'"}
    if mode == "add" and quantity <= 0:
        return {"ok": False, "code": "INVALID_QUANTITY", "reason": "quantity must be > 0 for mode='add'"}
    if mode == "set" and quantity < 0:
        return {"ok": False, "code": "INVALID_QUANTITY", "reason": "quantity must be >= 0 for mode='set'"}

    dish = db.get(Dish, dish_id)
    if dish is None:
        return {"ok": False, "code": "DISH_NOT_FOUND", "reason": f"Dish '{dish_id}' not found"}
    rest = db.get(Restaurant, dish.restaurant_id)
    if rest is None:
        return {"ok": False, "code": "RESTAURANT_NOT_FOUND", "reason": f"Restaurant '{dish.restaurant_id}' not found"}

    cart = _load_user_cart(db, user.id)

    if mode == "set" and quantity == 0:
        if cart is None:
            return {"ok": True, "cart": view_cart(db, user, extra_allergens=extra_allergens, request_budget=request_budget, now_ist=now_ist)}
        target = next((i for i in cart.items if i.dish_id == dish_id), None)
        if target is not None:
            if len(cart.items) == 1:
                db.delete(cart)
            else:
                db.delete(target)
                cart.version += 1
                cart.updated_at = utcnow()
            db.commit()
        return {"ok": True, "cart": view_cart(db, user, extra_allergens=extra_allergens, request_budget=request_budget, now_ist=now_ist)}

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
    if not verdict.allowed:
        return {
            "ok": False,
            "code": verdict.code or "POLICY_VIOLATION",
            "reason": "; ".join(verdict.reasons),
            "reasons": verdict.reasons,
        }

    if cart is not None and cart.items and cart.restaurant_id != dish.restaurant_id:
        return {
            "ok": False,
            "code": "DIFFERENT_RESTAURANT",
            "reason": (
                f"Active cart belongs to '{cart.restaurant.name}' ({cart.restaurant_id}). "
                "One restaurant per cart; remove existing items before adding from another restaurant."
            ),
        }

    if cart is None:
        cart = Cart(user_id=user.id, restaurant_id=dish.restaurant_id, version=1, updated_at=utcnow())
        db.add(cart)
        db.flush()
        db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
    else:
        existing_item = next((i for i in cart.items if i.dish_id == dish_id), None)
        if existing_item is None:
            db.add(CartItem(cart_id=cart.id, dish_id=dish.id, quantity=quantity))
        else:
            existing_item.quantity = (existing_item.quantity + quantity) if mode == "add" else quantity
        cart.version += 1
        cart.updated_at = utcnow()

    db.commit()
    return {
        "ok": True,
        "cart": view_cart(
            db,
            user,
            extra_allergens=extra_allergens,
            request_budget=request_budget,
            now_ist=now_ist,
        ),
    }

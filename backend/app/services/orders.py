import secrets
from datetime import datetime, timedelta
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload
from app.db.models import Cart, CartItem, Order, OrderItem, Preview, User, utcnow
from app.policy.rules import evaluate_budget_and_acknowledgements, evaluate_dish_policy
from app.services.auth import ensure_utc
from app.services.cart import compute_cart_hash
from app.services.eta import calculate_eta_minutes

PREVIEW_TTL_MINUTES = 5


def compute_order_status(
    placed_at: datetime,
    cancelled_at: datetime | None,
    now: datetime | None = None,
) -> str:
    if cancelled_at is not None:
        return "CANCELLED"
    current = ensure_utc(now or utcnow())
    elapsed_sec = max(0.0, (current - ensure_utc(placed_at)).total_seconds())
    if elapsed_sec < 60:
        return "PLACED"
    if elapsed_sec < 180:
        return "ACCEPTED"
    if elapsed_sec < 600:
        return "PREPARING"
    if elapsed_sec < 1200:
        return "OUT_FOR_DELIVERY"
    return "DELIVERED"


def preview_order(
    db: Session,
    user: User,
    *,
    extra_allergens: list[str] | None = None,
    request_budget: int | None = None,
    now_ist: datetime | None = None,
) -> dict:
    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user.id)
    )
    if cart is None or not cart.items:
        return {"ok": False, "code": "EMPTY_CART", "reason": "Cannot preview an empty cart"}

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
            return {
                "ok": False,
                "code": verdict.code or "POLICY_VIOLATION",
                "reason": f"{item.dish.name}: {'; '.join(verdict.reasons)}",
            }

    total = sum(item.dish.price * item.quantity for item in cart.items)
    budget_eval = evaluate_budget_and_acknowledgements(
        cart_total=total,
        profile_budget=user.budget,
        request_budget=request_budget,
    )
    if not budget_eval.allowed:
        return {
            "ok": False,
            "code": budget_eval.code or "REQUEST_BUDGET_EXCEEDED",
            "reason": "; ".join(budget_eval.reasons),
        }

    eta_minutes = calculate_eta_minutes(
        [item.dish.prep_minutes for item in cart.items],
        cart.restaurant.lat,
        cart.restaurant.lng,
        user.city,
        user.lat,
        user.lng,
    )
    confirmation_id = secrets.token_urlsafe(24)
    expires_at = utcnow() + timedelta(minutes=PREVIEW_TTL_MINUTES)
    cart_hash = compute_cart_hash(cart, user.address)

    preview = Preview(
        id=confirmation_id,
        user_id=user.id,
        cart_hash=cart_hash,
        total=total,
        address=user.address,
        needs_ack=budget_eval.needs_ack,
        expires_at=expires_at,
    )
    db.add(preview)
    db.commit()

    return {
        "ok": True,
        "confirmation_id": confirmation_id,
        "expires_at": ensure_utc(expires_at).isoformat(),
        "address": user.address,
        "restaurant_id": cart.restaurant_id,
        "restaurant_name": cart.restaurant.name,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish.name,
                "unit_price": item.dish.price,
                "quantity": item.quantity,
                "line_total": item.dish.price * item.quantity,
            }
            for item in cart.items
        ],
        "total": total,
        "eta_minutes": eta_minutes,
        "required_acknowledgements": budget_eval.needs_ack,
        "warnings": budget_eval.warnings,
    }


def place_order(
    db: Session,
    user: User,
    *,
    confirmation_id: str,
    acknowledgements: list[str] | None = None,
    extra_allergens: list[str] | None = None,
    request_budget: int | None = None,
    now_ist: datetime | None = None,
) -> dict:
    preview = db.scalar(
        select(Preview).where(Preview.id == confirmation_id).with_for_update()
    )
    if preview is None or preview.user_id != user.id:
        return {"ok": False, "code": "INVALID_CONFIRMATION", "reason": "Confirmation ID not found"}
    if preview.used_at is not None:
        return {"ok": False, "code": "CONFIRMATION_REUSED", "reason": "Confirmation ID has already been used"}
    if ensure_utc(preview.expires_at) <= utcnow():
        return {"ok": False, "code": "CONFIRMATION_EXPIRED", "reason": "Confirmation ID has expired; preview again"}

    cart = db.scalar(
        select(Cart)
        .options(selectinload(Cart.items).selectinload(CartItem.dish), selectinload(Cart.restaurant))
        .where(Cart.user_id == user.id)
        .with_for_update()
    )
    if cart is None or not cart.items:
        return {"ok": False, "code": "EMPTY_CART", "reason": "Cart is empty"}

    current_hash = compute_cart_hash(cart, user.address)
    if current_hash != preview.cart_hash:
        return {
            "ok": False,
            "code": "CART_CHANGED",
            "reason": "Cart or delivery address changed after preview; preview again",
        }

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
            return {
                "ok": False,
                "code": verdict.code or "POLICY_VIOLATION",
                "reason": f"{item.dish.name}: {'; '.join(verdict.reasons)}",
            }

    total = sum(item.dish.price * item.quantity for item in cart.items)
    budget_eval = evaluate_budget_and_acknowledgements(
        cart_total=total,
        profile_budget=user.budget,
        request_budget=request_budget,
    )
    if not budget_eval.allowed:
        return {
            "ok": False,
            "code": budget_eval.code or "REQUEST_BUDGET_EXCEEDED",
            "reason": "; ".join(budget_eval.reasons),
        }

    required_acks = set(preview.needs_ack or []) | set(budget_eval.needs_ack)
    provided_acks = set(acknowledgements or [])
    missing_acks = sorted(required_acks - provided_acks)
    if missing_acks:
        return {
            "ok": False,
            "code": "ACKNOWLEDGEMENTS_REQUIRED",
            "reason": f"Missing required acknowledgement(s): {', '.join(missing_acks)}",
            "required_acknowledgements": sorted(required_acks),
        }

    eta_minutes = calculate_eta_minutes(
        [item.dish.prep_minutes for item in cart.items],
        cart.restaurant.lat,
        cart.restaurant.lng,
        user.city,
        user.lat,
        user.lng,
    )

    now = utcnow()
    order_id = f"ORD-{secrets.token_hex(6).upper()}"

    try:
        # Atomically claim the preview row so concurrent place_order calls
        # cannot both pass on Postgres or SQLite.
        claim = db.execute(
            update(Preview)
            .where(
                Preview.id == confirmation_id,
                Preview.user_id == user.id,
                Preview.used_at.is_(None),
            )
            .values(used_at=now)
        )
        if claim.rowcount != 1:
            db.rollback()
            return {
                "ok": False,
                "code": "CONFIRMATION_REUSED",
                "reason": "Confirmation ID has already been used",
            }

        order = Order(
            id=order_id,
            user_id=user.id,
            restaurant_id=cart.restaurant_id,
            preview_id=preview.id,
            total=total,
            address=user.address,
            eta_minutes=eta_minutes,
            placed_at=now,
        )
        db.add(order)
        db.flush()

        for item in cart.items:
            db.add(
                OrderItem(
                    order_id=order_id,
                    dish_id=item.dish_id,
                    dish_name=item.dish.name,
                    unit_price=item.dish.price,
                    quantity=item.quantity,
                )
            )

        db.delete(cart)
        db.commit()
    except IntegrityError:
        db.rollback()
        return {
            "ok": False,
            "code": "CONFIRMATION_REUSED",
            "reason": "Confirmation ID has already been used",
        }

    return {
        "ok": True,
        "order_id": order_id,
        "status": compute_order_status(order.placed_at, order.cancelled_at, now=now),
        "total": total,
        "eta_minutes": eta_minutes,
        "address": order.address,
        "placed_at": ensure_utc(order.placed_at).isoformat(),
    }


def _serialize_order(order: Order, now: datetime | None = None) -> dict:
    status = compute_order_status(order.placed_at, order.cancelled_at, now=now)
    return {
        "order_id": order.id,
        "restaurant_id": order.restaurant_id,
        "restaurant_name": order.restaurant.name if order.restaurant else None,
        "status": status,
        "cancellable": status in ("PLACED", "ACCEPTED"),
        "total": order.total,
        "eta_minutes": order.eta_minutes,
        "address": order.address,
        "placed_at": ensure_utc(order.placed_at).isoformat(),
        "cancelled_at": ensure_utc(order.cancelled_at).isoformat() if order.cancelled_at else None,
        "items": [
            {
                "dish_id": item.dish_id,
                "name": item.dish_name,
                "unit_price": item.unit_price,
                "quantity": item.quantity,
                "line_total": item.unit_price * item.quantity,
            }
            for item in order.items
        ],
    }


def list_orders(db: Session, user: User, now: datetime | None = None) -> list[dict]:
    orders = list(
        db.scalars(
            select(Order)
            .options(selectinload(Order.items), selectinload(Order.restaurant))
            .where(Order.user_id == user.id)
            .order_by(Order.placed_at.desc())
        ).all()
    )
    return [_serialize_order(o, now=now) for o in orders]


def track_order(db: Session, user: User, order_id: str, now: datetime | None = None) -> dict:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.id == order_id, Order.user_id == user.id)
    )
    if order is None:
        return {"ok": False, "code": "ORDER_NOT_FOUND", "reason": f"Order '{order_id}' not found"}
    return {"ok": True, **_serialize_order(order, now=now)}


def cancel_order(db: Session, user: User, order_id: str, now: datetime | None = None) -> dict:
    order = db.scalar(
        select(Order)
        .options(selectinload(Order.items), selectinload(Order.restaurant))
        .where(Order.id == order_id, Order.user_id == user.id)
        .with_for_update()
    )
    if order is None:
        return {"ok": False, "code": "ORDER_NOT_FOUND", "reason": f"Order '{order_id}' not found"}

    current_status = compute_order_status(order.placed_at, order.cancelled_at, now=now)
    if current_status == "CANCELLED":
        return {"ok": False, "code": "ALREADY_CANCELLED", "reason": "Order is already cancelled"}
    if current_status not in ("PLACED", "ACCEPTED"):
        return {
            "ok": False,
            "code": "CANCEL_NOT_ALLOWED",
            "reason": f"Cannot cancel order in '{current_status}' status (allowed only in PLACED or ACCEPTED)",
        }

    cancel_ts = now or utcnow()
    claim = db.execute(
        update(Order)
        .where(Order.id == order_id, Order.user_id == user.id, Order.cancelled_at.is_(None))
        .values(cancelled_at=cancel_ts)
    )
    if claim.rowcount != 1:
        db.rollback()
        return {"ok": False, "code": "ALREADY_CANCELLED", "reason": "Order is already cancelled"}
    db.commit()
    db.refresh(order)
    return {"ok": True, **_serialize_order(order, now=cancel_ts)}


from datetime import datetime
import secrets
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import get_current_user
from app.db.models import Dish, GroupCartItem, GroupMember, GroupOrder, Restaurant, User
from app.db.session import get_db
from app.policy.rules import IST, evaluate_dish_policy
from app.services import cart as cart_service
from app.services.auth import normalize_allergens, validate_diet

router = APIRouter(tags=["groups"])

_DIET_STRICTNESS = {"nonveg": 0, "eggetarian": 1, "veg": 2, "jain": 3}


def _effective_group_rules(group: GroupOrder) -> tuple[str, list[str]]:
    if not group.members:
        return "nonveg", []
    strictest_diet = max((m.diet for m in group.members), key=lambda d: _DIET_STRICTNESS.get(d, 0))
    union_allergens: list[str] = []
    for m in group.members:
        for a in m.allergens or []:
            if a not in union_allergens:
                union_allergens.append(a)
    return strictest_diet, sorted(union_allergens)


def _demo_now(host: User | None, simulate_daytime: bool) -> datetime | None:
    if simulate_daytime and host is not None and host.is_eval and host.email.endswith("@demo.twiggy.local"):
        return datetime(2026, 12, 24, 13, 0, tzinfo=IST)
    return None


def _serialize_group(db: Session, group: GroupOrder, *, now_ist: datetime | None = None) -> dict:
    eff_diet, eff_allergens = _effective_group_rules(group)
    rest = db.scalar(
        select(Restaurant).options(selectinload(Restaurant.dishes)).where(Restaurant.id == group.restaurant_id)
    )
    items_out = []
    total = 0
    conflicts = []
    for item in group.items:
        dish = item.dish or db.get(Dish, item.dish_id)
        if not dish or not rest:
            continue
        verdict = evaluate_dish_policy(
            user_diet=eff_diet,
            user_allergens=eff_allergens,
            dish_veg_type=dish.veg_type,
            dish_jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
            restaurant_is_open=rest.is_open,
            restaurant_open_hours=rest.open_hours,
            now_ist=now_ist,
            check_open=False,
        )
        line_total = dish.price * item.quantity
        total += line_total
        if not verdict.allowed:
            conflicts.append(f"{dish.name} (added by {item.added_by}): {'; '.join(verdict.reasons)}")
        items_out.append(
            {
                "id": item.id,
                "dish_id": dish.id,
                "name": dish.name,
                "unit_price": dish.price,
                "quantity": item.quantity,
                "line_total": line_total,
                "added_by": item.added_by,
                "allowed": verdict.allowed,
                "blocked_reason": "; ".join(verdict.reasons) if not verdict.allowed else None,
            }
        )

    menu_out = []
    if rest:
        for dish in sorted(rest.dishes, key=lambda d: d.name):
            verdict = evaluate_dish_policy(
                user_diet=eff_diet,
                user_allergens=eff_allergens,
                dish_veg_type=dish.veg_type,
                dish_jain_friendly=dish.jain_friendly,
                dish_allergens=dish.allergens,
                restaurant_is_open=rest.is_open,
                restaurant_open_hours=rest.open_hours,
                now_ist=now_ist,
                check_open=False,
            )
            menu_out.append(
                {
                    "id": dish.id,
                    "restaurant_id": dish.restaurant_id,
                    "name": dish.name,
                    "price": dish.price,
                    "veg_type": dish.veg_type,
                    "jain_friendly": dish.jain_friendly,
                    "spice_level": dish.spice_level,
                    "allergens": list(dish.allergens or []),
                    "eta_minutes": dish.prep_minutes + 15,
                    "rating": dish.rating,
                    "prep_minutes": dish.prep_minutes,
                    "allowed": verdict.allowed,
                    "blocked_reason": "; ".join(verdict.reasons) if not verdict.allowed else None,
                }
            )

    return {
        "code": group.code,
        "share_path": f"/group/{group.code}",
        "host_user_id": group.host_user_id,
        "restaurant_id": group.restaurant_id,
        "restaurant_name": rest.name if rest else group.restaurant_id,
        "cuisine": rest.cuisine if rest else "",
        "open_hours": rest.open_hours if rest else "",
        "status": group.status,
        "effective_diet": eff_diet,
        "effective_allergens": eff_allergens,
        "members": [
            {"id": m.id, "name": m.name, "diet": m.diet, "allergens": list(m.allergens or [])}
            for m in group.members
        ],
        "items": items_out,
        "conflicts": conflicts,
        "total": total,
        "menu": menu_out,
    }


def _load_group(db: Session, code: str) -> GroupOrder:
    group = db.scalar(
        select(GroupOrder)
        .options(selectinload(GroupOrder.members), selectinload(GroupOrder.items).selectinload(GroupCartItem.dish))
        .where(GroupOrder.code == code.strip().upper())
        .execution_options(populate_existing=True)
    )
    if group is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Group order not found")
    return group


class CreateGroupRequest(BaseModel):
    restaurant_id: str
    host_name: str = Field(default="Host", min_length=1, max_length=80)
    simulate_daytime: bool = False


class JoinGroupRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=80)
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)

    @field_validator("diet")
    @classmethod
    def _v_diet(cls, v: str) -> str:
        return validate_diet(v)

    @field_validator("allergens")
    @classmethod
    def _v_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class GroupItemRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=1, le=20)
    added_by: str = Field(default="Member", min_length=1, max_length=80)
    simulate_daytime: bool = False


class GroupCheckoutRequest(BaseModel):
    simulate_daytime: bool = False


@router.post("/groups", status_code=status.HTTP_201_CREATED)
def create_group(
    payload: CreateGroupRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    rest = db.get(Restaurant, payload.restaurant_id)
    if rest is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")
    code = f"GRP-{secrets.token_hex(3).upper()}"
    group = GroupOrder(code=code, host_user_id=current_user.id, restaurant_id=rest.id, status="OPEN")
    db.add(group)
    db.flush()
    db.add(
        GroupMember(
            group_id=code,
            name=payload.host_name.strip(),
            diet=current_user.diet,
            allergens=list(current_user.allergens or []),
        )
    )
    db.commit()
    return _serialize_group(db, _load_group(db, code), now_ist=_demo_now(current_user, payload.simulate_daytime))


@router.get("/groups/{code}")
def get_group(
    code: str,
    simulate_daytime: bool = Query(default=False),
    db: Session = Depends(get_db),
):
    group = _load_group(db, code)
    host = db.get(User, group.host_user_id)
    return _serialize_group(db, group, now_ist=_demo_now(host, simulate_daytime))


@router.post("/groups/{code}/join")
def join_group(code: str, payload: JoinGroupRequest, db: Session = Depends(get_db)):
    group = _load_group(db, code)
    if group.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Group order is no longer open")
    db.add(
        GroupMember(
            group_id=group.code,
            name=payload.name.strip(),
            diet=payload.diet,
            allergens=payload.allergens,
        )
    )
    db.commit()
    return _serialize_group(db, _load_group(db, group.code))


@router.post("/groups/{code}/items")
def add_group_item(code: str, payload: GroupItemRequest, db: Session = Depends(get_db)):
    group = _load_group(db, code)
    if group.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Group order is no longer open")
    dish = db.get(Dish, payload.dish_id)
    rest = db.get(Restaurant, group.restaurant_id)
    if dish is None or rest is None or dish.restaurant_id != group.restaurant_id:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Dish not found at this restaurant")

    host = db.get(User, group.host_user_id)
    eff_diet, eff_allergens = _effective_group_rules(group)
    verdict = evaluate_dish_policy(
        user_diet=eff_diet,
        user_allergens=eff_allergens,
        dish_veg_type=dish.veg_type,
        dish_jain_friendly=dish.jain_friendly,
        dish_allergens=dish.allergens,
        restaurant_is_open=rest.is_open,
        restaurant_open_hours=rest.open_hours,
        now_ist=_demo_now(host, payload.simulate_daytime),
        check_open=False,
    )
    if not verdict.allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail={
                "code": verdict.code or "GROUP_POLICY_VIOLATION",
                "reason": f"Blocked by combined group rules ({eff_diet}, no {eff_allergens or ['none']}): {'; '.join(verdict.reasons)}",
            },
        )

    existing = db.scalar(
        select(GroupCartItem).where(
            GroupCartItem.group_id == group.code,
            GroupCartItem.dish_id == dish.id,
            GroupCartItem.added_by == payload.added_by.strip(),
        )
    )
    if existing:
        existing.quantity += payload.quantity
    else:
        db.add(
            GroupCartItem(
                group_id=group.code,
                added_by=payload.added_by.strip(),
                dish_id=dish.id,
                quantity=payload.quantity,
            )
        )
    db.commit()
    return _serialize_group(db, _load_group(db, group.code), now_ist=_demo_now(host, payload.simulate_daytime))


@router.post("/groups/{code}/checkout")
def checkout_group_to_host_cart(
    code: str,
    payload: GroupCheckoutRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    group = _load_group(db, code)
    if group.host_user_id != current_user.id:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Only the group host can checkout")
    if group.status != "OPEN":
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Group order is no longer open")
    if not group.items:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Group cart is empty")

    sim = bool(payload.simulate_daytime) if payload else False
    now_ist = _demo_now(current_user, sim)
    eff_diet, eff_allergens = _effective_group_rules(group)
    rest = db.get(Restaurant, group.restaurant_id)
    if not rest:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Restaurant not found")

    # Refuse checkout if ANY item violates the combined group diet/allergens
    for item in group.items:
        dish = item.dish or db.get(Dish, item.dish_id)
        if not dish:
            continue
        v = evaluate_dish_policy(
            user_diet=eff_diet,
            user_allergens=eff_allergens,
            dish_veg_type=dish.veg_type,
            dish_jain_friendly=dish.jain_friendly,
            dish_allergens=dish.allergens,
            restaurant_is_open=rest.is_open,
            restaurant_open_hours=rest.open_hours,
            now_ist=now_ist,
            check_open=True,
        )
        if not v.allowed:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"{dish.name} cannot be ordered right now: {'; '.join(v.reasons)}",
            )

    # Move verified items into the host's personal cart for standard preview -> confirm checkout
    merged: dict[str, int] = {}
    for item in group.items:
        merged[item.dish_id] = merged.get(item.dish_id, 0) + item.quantity
    first = True
    last_cart = None
    for dish_id, qty in merged.items():
        res = cart_service.add_to_cart(
            db,
            current_user,
            dish_id=dish_id,
            quantity=qty,
            mode="set" if first else "add",
            now_ist=now_ist,
        )
        first = False
        if not res["ok"]:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=res)
        last_cart = res["cart"]

    group.status = "LOCKED"
    db.commit()
    return {"ok": True, "group_code": group.code, "cart": last_cart}

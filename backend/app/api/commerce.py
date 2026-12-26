from datetime import datetime
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session
from app.api.deps import get_current_user
from app.db.models import User
from app.db.session import get_db
from app.policy.rules import IST
from app.services import cart as cart_service
from app.services import discovery as discovery_service
from app.services import orders as order_service
from app.services import usuals as usuals_service

router = APIRouter(tags=["commerce"])


class CartItemMutationRequest(BaseModel):
    dish_id: str
    quantity: int = Field(default=1, ge=0)
    mode: str = Field(default="add")
    simulate_daytime: bool = False


class PreviewOrderRequest(BaseModel):
    request_budget: int | None = Field(default=None, gt=0)
    simulate_daytime: bool = False


class PlaceOrderRequest(BaseModel):
    confirmation_id: str
    acknowledgements: list[str] = Field(default_factory=list)
    request_budget: int | None = Field(default=None, gt=0)
    simulate_daytime: bool = False


def _demo_ist(user: User, simulate_daytime: bool) -> datetime | None:
    if simulate_daytime and user.email.endswith("@demo.twiggy.local"):
        return datetime(2026, 12, 24, 13, 0, tzinfo=IST)
    return None


class AddUsualRequest(BaseModel):
    restaurant_id: str | None = None


@router.get("/restaurants")
def list_restaurants(
    query: str | None = None,
    cuisine: str | None = None,
    veg: bool | None = None,
    max_price: int | None = Query(default=None, gt=0),
    price: int | None = Query(default=None, gt=0),
    min_rating: float | None = Query(default=None, ge=0, le=5),
    rating: float | None = Query(default=None, ge=0, le=5),
    max_eta: int | None = Query(default=None, gt=0),
    eta: int | None = Query(default=None, gt=0),
    min_spice: int | None = Query(default=None, ge=0, le=5),
    simulate_daytime: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    demo_now = (
        datetime(2026, 12, 24, 13, 0, tzinfo=IST)
        if simulate_daytime and current_user.email.endswith("@demo.twiggy.local")
        else None
    )
    return discovery_service.search_restaurants(
        db,
        current_user,
        query=query,
        cuisine=cuisine,
        max_price=max_price if max_price is not None else price,
        min_rating=min_rating if min_rating is not None else rating,
        max_eta=max_eta if max_eta is not None else eta,
        min_spice=min_spice,
        veg_only=veg,
        now_ist=demo_now,
    )


@router.get("/restaurants/{restaurant_id}/menu")
def get_restaurant_menu(
    restaurant_id: str,
    simulate_daytime: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    try:
        return discovery_service.get_menu(
            db, current_user, restaurant_id, now_ist=_demo_ist(current_user, simulate_daytime)
        )
    except discovery_service.NotFoundError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc


@router.get("/cart")
def get_cart(
    simulate_daytime: bool = Query(default=False),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return cart_service.view_cart(
        db, current_user, now_ist=_demo_ist(current_user, simulate_daytime)
    )


@router.post("/cart/items")
def mutate_cart_item(
    payload: CartItemMutationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = cart_service.add_to_cart(
        db,
        current_user,
        dish_id=payload.dish_id,
        quantity=payload.quantity,
        mode=payload.mode,
        now_ist=_demo_ist(current_user, payload.simulate_daytime),
    )
    if not result["ok"]:
        code = result.get("code")
        http_status = status.HTTP_404_NOT_FOUND if code in ("DISH_NOT_FOUND", "RESTAURANT_NOT_FOUND") else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=http_status, detail=result)
    return result["cart"]


@router.post("/orders/preview")
def create_order_preview(
    payload: PreviewOrderRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    sim = bool(payload.simulate_daytime) if payload else False
    result = order_service.preview_order(
        db,
        current_user,
        request_budget=payload.request_budget if payload else None,
        now_ist=_demo_ist(current_user, sim),
    )
    if not result["ok"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result)
    return result


@router.post("/orders", status_code=status.HTTP_201_CREATED)
def create_order(
    payload: PlaceOrderRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = order_service.place_order(
        db,
        current_user,
        confirmation_id=payload.confirmation_id,
        acknowledgements=payload.acknowledgements,
        request_budget=payload.request_budget,
        now_ist=_demo_ist(current_user, payload.simulate_daytime),
    )
    if not result["ok"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result)
    return result


@router.get("/orders")
def get_orders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return {"orders": order_service.list_orders(db, current_user)}


@router.get("/orders/usuals")
def get_usuals(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    return usuals_service.get_usual_orders(db, current_user)


@router.post("/orders/usuals/add")
def add_usual(
    payload: AddUsualRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = usuals_service.add_usual_to_cart(
        db,
        current_user,
        restaurant_id=payload.restaurant_id if payload else None,
    )
    if not result["ok"]:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=result)
    return result


@router.get("/orders/{order_id}")
def get_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = order_service.track_order(db, current_user, order_id)
    if not result["ok"]:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=result)
    return result


@router.post("/orders/{order_id}/cancel")
def cancel_user_order(
    order_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    result = order_service.cancel_order(db, current_user, order_id)
    if not result["ok"]:
        code = result.get("code")
        http_status = status.HTTP_404_NOT_FOUND if code == "ORDER_NOT_FOUND" else status.HTTP_400_BAD_REQUEST
        raise HTTPException(status_code=http_status, detail=result)
    return result

from pydantic import BaseModel, Field


class DishOut(BaseModel):
    id: str
    restaurant_id: str
    name: str
    veg_type: str
    jain_friendly: bool
    spice_level: int
    allergens: list[str] = Field(default_factory=list)
    price: int
    prep_minutes: int
    rating: float
    eta_minutes: int
    score: float | None = None
    match_reason: str | None = None
    exceeds_budget: bool | None = None


class RestaurantSearchItemOut(BaseModel):
    id: str
    name: str
    city: str
    cuisine: str
    rating: float
    open_hours: str
    is_open: bool
    is_open_now: bool = True
    closed_reason: str | None = None
    exceeds_budget: bool | None = None
    price_band: int
    eta_minutes: int | None = None
    dishes: list[DishOut] = Field(default_factory=list)


class SearchRestaurantsOutput(BaseModel):
    city: str
    count: int
    restaurants: list[RestaurantSearchItemOut] = Field(default_factory=list)
    empty_reason: str | None = None
    explanation: str | None = None
    alternatives: list[RestaurantSearchItemOut] = Field(default_factory=list)


class MenuDishOut(DishOut):
    allowed: bool
    blocked_reason: str | None = None


class GetMenuOutput(BaseModel):
    ok: bool = True
    code: str | None = None
    reason: str | None = None
    id: str | None = None
    name: str | None = None
    city: str | None = None
    cuisine: str | None = None
    rating: float | None = None
    open_hours: str | None = None
    is_open: bool | None = None
    is_open_now: bool | None = None
    closed_reason: str | None = None
    price_band: int | None = None
    eta_minutes: int | None = None
    dishes: list[MenuDishOut] = Field(default_factory=list)


class CartItemOut(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int
    prep_minutes: int


class CartViewOutput(BaseModel):
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    version: int = 0
    items: list[CartItemOut] = Field(default_factory=list)
    total: int = 0
    eta_minutes: int | None = None
    warnings: list[str] = Field(default_factory=list)
    needs_ack: list[str] = Field(default_factory=list)


class AddToCartOutput(BaseModel):
    ok: bool
    code: str | None = None
    reason: str | None = None
    reasons: list[str] = Field(default_factory=list)
    cart: CartViewOutput | None = None


class OrderItemLineOut(BaseModel):
    dish_id: str
    name: str
    unit_price: int
    quantity: int
    line_total: int


class PreviewOrderOutput(BaseModel):
    ok: bool
    code: str | None = None
    reason: str | None = None
    confirmation_id: str | None = None
    expires_at: str | None = None
    address: str | None = None
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    items: list[OrderItemLineOut] = Field(default_factory=list)
    total: int | None = None
    eta_minutes: int | None = None
    required_acknowledgements: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PlaceOrderOutput(BaseModel):
    ok: bool
    code: str | None = None
    reason: str | None = None
    required_acknowledgements: list[str] = Field(default_factory=list)
    order_id: str | None = None
    status: str | None = None
    total: int | None = None
    eta_minutes: int | None = None
    address: str | None = None
    placed_at: str | None = None


class OrderStatusOutput(BaseModel):
    ok: bool
    code: str | None = None
    reason: str | None = None
    order_id: str | None = None
    restaurant_id: str | None = None
    restaurant_name: str | None = None
    status: str | None = None
    cancellable: bool | None = None
    total: int | None = None
    eta_minutes: int | None = None
    address: str | None = None
    placed_at: str | None = None
    cancelled_at: str | None = None
    items: list[OrderItemLineOut] = Field(default_factory=list)

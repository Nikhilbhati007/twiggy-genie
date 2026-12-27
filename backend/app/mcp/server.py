from datetime import datetime, timezone
from typing import Literal
from pydantic import AnyHttpUrl, BaseModel, Field
from sqlalchemy.orm import Session, sessionmaker

from mcp.server import MCPServer
from mcp.server.auth.middleware.auth_context import get_access_token
from mcp.server.auth.provider import AccessToken, TokenVerifier
from mcp.server.auth.settings import AuthSettings
from mcp.server.mcpserver.context import Context
from mcp.server.transport_security import TransportSecuritySettings

from app.db.models import Preview, User
from app.mcp.schemas import (
    AddToCartOutput,
    CartViewOutput,
    GetMenuOutput,
    OrderStatusOutput,
    PlaceOrderOutput,
    PreviewOrderOutput,
    SearchRestaurantsOutput,
)
from app.services import cart as cart_service
from app.services import discovery as discovery_service
from app.services import orders as order_service
from app.services.auth import ensure_utc, get_user_by_token


class _ConfirmElicitation(BaseModel):
    confirm: bool = Field(description="Confirm placing this order")


class TwiggyTokenVerifier(TokenVerifier):
    def __init__(self, session_factory: sessionmaker[Session]):
        self.session_factory = session_factory

    async def verify_token(self, token: str) -> AccessToken | None:
        with self.session_factory() as db:
            user = get_user_by_token(db, token)
            if user is None:
                return None
            return AccessToken(
                token=token,
                client_id=str(user.id),
                scopes=["mcp"],
            )


def _require_user(db: Session) -> User:
    access = get_access_token()
    if access is None:
        raise ValueError("Authentication required")
    user = db.get(User, int(access.client_id))
    if user is None:
        raise ValueError("Authenticated user not found")
    return user


def create_mcp_server(session_factory: sessionmaker[Session]) -> MCPServer:
    mcp = MCPServer(
        name="twiggy-genie",
        title="Twiggy Genie MCP Server",
        description="Safe food discovery, cart, confirmation, and order tracking tools.",
        token_verifier=TwiggyTokenVerifier(session_factory),
        auth=AuthSettings(
            issuer_url=AnyHttpUrl("http://localhost:8000"),
            resource_server_url=None,
            validate_token_resource=False,
            required_scopes=["mcp"],
        ),
    )

    @mcp.tool(structured_output=True)
    def search_restaurants(
        query: str | None = None,
        cuisine: str | None = None,
        max_price: int | None = None,
        min_rating: float | None = None,
        max_eta: int | None = None,
        min_spice: int | None = None,
        exclude_allergens: list[str] | None = None,
        jain_only: bool | None = None,
    ) -> SearchRestaurantsOutput:
        """Search open restaurants in the authenticated user's city returning ETA and policy-safe dishes.

        Args:
            query: Optional dish or restaurant keyword (e.g. "paneer", "biryani", "dosa").
            cuisine: Optional single cuisine string (e.g. "South Indian", "North Indian", "Chinese", "Biryani", "Desserts", "Seafood", "Healthy"). Never pass a list or "vegetarian" (diet is enforced automatically).
            max_price: Maximum per-dish price in INR.
            min_rating: Minimum restaurant rating (0.0 to 5.0).
            max_eta: Maximum delivery ETA in minutes.
            min_spice: Minimum spice level (1 to 5; use 4 for spicy/teekha).
            exclude_allergens: Extra allergens to exclude for this search (e.g. ["peanut", "dairy"]).
            jain_only: Set true to restrict results strictly to Jain-friendly vegetarian dishes.
        """
        with session_factory() as db:
            user = _require_user(db)
            data = discovery_service.search_restaurants(
                db,
                user,
                query=query,
                cuisine=cuisine,
                max_price=max_price,
                min_rating=min_rating,
                max_eta=max_eta,
                min_spice=min_spice,
                exclude_allergens=exclude_allergens,
                jain_only=jain_only,
            )
            return SearchRestaurantsOutput.model_validate(data)

    @mcp.tool(structured_output=True)
    def get_menu(restaurant_id: str) -> GetMenuOutput:
        """Fetch a restaurant's menu with every dish marked allowed or blocked with reason."""
        with session_factory() as db:
            user = _require_user(db)
            try:
                data = discovery_service.get_menu(db, user, restaurant_id)
                return GetMenuOutput.model_validate({"ok": True, **data})
            except discovery_service.NotFoundError as exc:
                return GetMenuOutput(ok=False, code="RESTAURANT_NOT_FOUND", reason=str(exc))

    @mcp.tool(structured_output=True)
    def add_to_cart(
        dish_id: str,
        quantity: int = 1,
        mode: Literal["add", "set"] = "add",
    ) -> AddToCartOutput:
        """Add, update, or remove a dish in the user's cart after server-side policy checks. Use mode='set' with quantity=0 to remove an item."""
        with session_factory() as db:
            user = _require_user(db)
            data = cart_service.add_to_cart(
                db,
                user,
                dish_id=dish_id,
                quantity=quantity,
                mode=mode,
            )
            return AddToCartOutput.model_validate(data)

    @mcp.tool(structured_output=True)
    def view_cart() -> CartViewOutput:
        """View the user's active cart items, total, ETA, and any policy or budget warnings."""
        with session_factory() as db:
            user = _require_user(db)
            data = cart_service.view_cart(db, user)
            return CartViewOutput.model_validate(data)

    @mcp.tool(structured_output=True)
    def preview_order() -> PreviewOrderOutput:
        """Create a 5-minute user-bound confirmation_id locked to cart items, prices, and delivery address. Returns required_acknowledgements (e.g. 'over_2000', 'budget_exceeded')."""
        with session_factory() as db:
            user = _require_user(db)
            data = order_service.preview_order(db, user)
            return PreviewOrderOutput.model_validate(data)

    @mcp.tool(structured_output=True)
    async def place_order(
        confirmation_id: str,
        acknowledgements: list[str] | None = None,
        ctx: Context | None = None,
    ) -> PlaceOrderOutput:
        """Atomically place the order using a valid, unexpired, unused confirmation_id plus any required acknowledgements. Never call without explicit user confirmation."""
        resolved_acks = list(acknowledgements or [])

        if (
            ctx is not None
            and acknowledgements is None
            and ctx.client_capabilities is not None
            and ctx.client_capabilities.elicitation is not None
        ):
            with session_factory() as db:
                user = _require_user(db)
                preview = db.get(Preview, confirmation_id)
                if preview is not None and preview.user_id == user.id and preview.used_at is None:
                    if ensure_utc(preview.expires_at) > datetime.now(timezone.utc):
                        prompt = (
                            f"Confirm placing order for ₹{preview.total} to '{preview.address}'?"
                        )
                        if preview.needs_ack:
                            prompt += f" Required acknowledgements: {', '.join(preview.needs_ack)}."
                        elicit_res = await ctx.elicit(prompt, _ConfirmElicitation)
                        if elicit_res.action != "accept" or not (elicit_res.data and elicit_res.data.confirm):
                            return PlaceOrderOutput(
                                ok=False,
                                code="ELICITATION_DECLINED",
                                reason="User declined order confirmation via MCP elicitation",
                            )
                        resolved_acks = list(preview.needs_ack or [])

        with session_factory() as db:
            user = _require_user(db)
            data = order_service.place_order(
                db,
                user,
                confirmation_id=confirmation_id,
                acknowledgements=resolved_acks,
            )
            return PlaceOrderOutput.model_validate(data)

    @mcp.tool(structured_output=True)
    def track_order(order_id: str) -> OrderStatusOutput:
        """Return computed live order status and ETA for an order belonging to the authenticated user."""
        with session_factory() as db:
            user = _require_user(db)
            data = order_service.track_order(db, user, order_id)
            return OrderStatusOutput.model_validate(data)

    @mcp.tool(structured_output=True)
    def cancel_order(order_id: str) -> OrderStatusOutput:
        """Cancel an order belonging to the authenticated user (allowed only in PLACED or ACCEPTED)."""
        with session_factory() as db:
            user = _require_user(db)
            data = order_service.cancel_order(db, user, order_id)
            return OrderStatusOutput.model_validate(data)

    return mcp


def build_mcp_http_app(mcp_server: MCPServer):
    return mcp_server.streamable_http_app(
        streamable_http_path="/mcp",
        stateless_http=True,
        json_response=True,
        transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
    )

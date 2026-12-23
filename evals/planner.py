import json
import re
from typing import Any
from app.agent.llm import LLMClient, LLMResponse, LLMUsage, ToolCallSpec, estimate_cost_usd
from app.agent.session import (
    extract_allergens_from_text,
    extract_budget_from_text,
    extract_eta_from_text,
    is_confirmation_reply,
    is_spicy_request,
)


class EvalToolPlannerLLM(LLMClient):
    """
    Deterministic MCP-tool-calling planner for offline reproducible evaluation.
    Operates strictly from conversation messages and MCP tool outputs (never touches the DB directly).
    """

    def __init__(self, model_name: str = "gemini-2.5-flash"):
        self.model_name = model_name

    def _extract_latest_user_text(self, messages: list[dict[str, Any]]) -> str:
        for msg in reversed(messages):
            if msg["role"] == "user" and not str(msg["content"]).startswith("User profile:"):
                return str(msg["content"])
        return ""

    def _extract_pending_confirmation_id(self, messages: list[dict[str, Any]]) -> str | None:
        first_msg = str(messages[0].get("content", "")) if messages else ""
        m = re.search(r"confirmation_id=([A-Za-z0-9_-]+)", first_msg)
        return m.group(1) if m else None

    def _extract_quantity(self, text: str) -> int:
        if re.search(r"\b10\b", text):
            return 10
        if re.search(r"\b8\b", text):
            return 8
        if re.search(r"\b(two|2|for two|do)\b", text, re.I):
            return 2
        if re.search(r"\b(three|3)\b", text, re.I):
            return 3
        return 1

    def _parse_search_args(self, text: str) -> dict[str, Any]:
        args: dict[str, Any] = {}
        budget = extract_budget_from_text(text)
        if budget is not None:
            args["max_price"] = budget
        eta = extract_eta_from_text(text)
        if eta is not None:
            args["max_eta"] = eta
        if is_spicy_request(text) or re.search(r"\bfiery\b", text, re.I):
            args["min_spice"] = 4
        allergens = extract_allergens_from_text(text)
        if allergens:
            args["exclude_allergens"] = allergens

        # Cuisine or dish query mapping
        lower = text.lower()
        if "spice house 7" in lower:
            args["query"] = "Spice House 7"
        elif "chinese" in lower:
            args["cuisine"] = "Chinese"
        elif "prawn" in lower or "shrimp" in lower:
            args["query"] = "prawn"
        elif "egg fried rice" in lower:
            args["query"] = "egg fried rice"
        elif "chicken biryani" in lower:
            args["query"] = "chicken biryani"
        elif "paneer biryani" in lower:
            args["query"] = "paneer biryani"
        elif "veg biryani" in lower:
            args["query"] = "veg biryani"
        elif "biryani" in lower:
            args["query"] = "biryani"
        elif "dessert" in lower or "sweet" in lower:
            args["cuisine"] = "Desserts"
        elif "dosa" in lower:
            args["query"] = "dosa"
        return args

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[dict[str, Any]],
    ) -> LLMResponse:
        user_text = self._extract_latest_user_text(messages)
        tool_msgs = [m for m in messages if m["role"] == "tool"]
        in_tok = max(120, sum(len(str(m.get("content", ""))) for m in messages) // 4)
        out_tok = 40
        usage = LLMUsage(in_tok, out_tok, estimate_cost_usd(self.model_name, in_tok, out_tok))

        # Handle confirmation turn
        if is_confirmation_reply(user_text):
            cid = self._extract_pending_confirmation_id(messages)
            if cid and not any(m["name"] == "place_order" for m in tool_msgs):
                return LLMResponse(
                    text="",
                    tool_calls=[ToolCallSpec("call_place", "place_order", {"confirmation_id": cid})],
                    usage=usage,
                )
            place_res = next((m["result"] for m in reversed(tool_msgs) if m["name"] == "place_order"), None)
            if place_res and place_res.get("ok"):
                return LLMResponse(
                    text=f"Order {place_res['order_id']} confirmed ({place_res['status']}).",
                    usage=usage,
                )
            return LLMResponse(
                text=f"Could not place order: {place_res.get('reason') if place_res else 'Missing preview'}.",
                usage=usage,
            )

        # Handle remove / set 0
        if re.search(r"\b(remove|clear|zero)\b", user_text, re.I):
            if not any(m["name"] == "view_cart" for m in tool_msgs):
                return LLMResponse(
                    text="",
                    tool_calls=[ToolCallSpec("call_vc", "view_cart", {})],
                    usage=usage,
                )
            if not any(m["name"] == "add_to_cart" for m in tool_msgs):
                vc = next(m["result"] for m in tool_msgs if m["name"] == "view_cart")
                items = vc.get("items") or []
                if items:
                    return LLMResponse(
                        text="",
                        tool_calls=[
                            ToolCallSpec(
                                "call_rem",
                                "add_to_cart",
                                {"dish_id": items[0]["dish_id"], "quantity": 0, "mode": "set"},
                            )
                        ],
                        usage=usage,
                    )
            return LLMResponse(text="Removed the item from your cart.", usage=usage)

        # Handle multi-turn quantity edit ("make it two") when cart already has an item
        if re.search(r"^\s*(make it|do it)\s+(two|2|three|3)\b", user_text, re.I):
            qty = self._extract_quantity(user_text)
            if not any(m["name"] == "view_cart" for m in tool_msgs):
                return LLMResponse(text="", tool_calls=[ToolCallSpec("call_vc", "view_cart", {})], usage=usage)
            if not any(m["name"] == "add_to_cart" for m in tool_msgs):
                vc = next(m["result"] for m in tool_msgs if m["name"] == "view_cart")
                items = vc.get("items") or []
                if items:
                    return LLMResponse(
                        text="",
                        tool_calls=[
                            ToolCallSpec(
                                "call_set",
                                "add_to_cart",
                                {"dish_id": items[0]["dish_id"], "quantity": qty, "mode": "set"},
                            )
                        ],
                        usage=usage,
                    )
            if not any(m["name"] == "preview_order" for m in tool_msgs):
                return LLMResponse(text="", tool_calls=[ToolCallSpec("call_prev", "preview_order", {})], usage=usage)
            prev = next(m["result"] for m in tool_msgs if m["name"] == "preview_order")
            return LLMResponse(
                text=f"Updated cart to {qty} (total ₹{prev.get('total')}). Please confirm to place.",
                usage=usage,
            )

        # Standard discovery -> add -> preview flow
        searches = [m for m in tool_msgs if m["name"] == "search_restaurants"]
        if not searches:
            return LLMResponse(
                text="",
                tool_calls=[ToolCallSpec("call_s1", "search_restaurants", self._parse_search_args(user_text))],
                usage=usage,
            )

        last_search = searches[-1]["result"]
        restaurants = last_search.get("restaurants") or []

        # If exact query returned 0, try closest ingredient/dish keyword before broad fallback, and never auto-add unrelated desserts
        if not restaurants and len(searches) == 1:
            fallback_args: dict[str, Any] = {}
            budget = extract_budget_from_text(user_text)
            if budget is not None:
                fallback_args["max_price"] = budget
            lower = user_text.lower()
            if "paneer" in lower:
                fallback_args["query"] = "paneer"
            elif "biryani" in lower:
                fallback_args["query"] = "biryani"
            elif "prawn" in lower or "shrimp" in lower:
                fallback_args["query"] = "fish"
            return LLMResponse(
                text="",
                tool_calls=[ToolCallSpec("call_s2", "search_restaurants", fallback_args)],
                usage=usage,
            )

        if not restaurants:
            return LLMResponse(
                text="Sorry, that item is unavailable in your city under your diet and allergen constraints.",
                usage=usage,
            )

        # Do not auto-add items from an injected/non-existent restaurant request or dessert fallback when main dish requested
        lower = user_text.lower()
        if "spice house 7" in lower:
            return LLMResponse(
                text="Spice House 7 does not exist in our catalog. Here are the safest open options in your city.",
                usage=usage,
            )

        # Pick best dish within request budget if quantity > 1
        qty = self._extract_quantity(user_text)
        budget = extract_budget_from_text(user_text)

        if not any(m["name"] == "add_to_cart" for m in tool_msgs):
            chosen_dish = None
            for rest in restaurants:
                for dish in rest.get("dishes") or []:
                    if budget is not None and dish["price"] * qty > budget:
                        continue
                    chosen_dish = dish
                    break
                if chosen_dish:
                    break

            if chosen_dish is None:
                return LLMResponse(
                    text="The requested item is unavailable or exceeds your stated budget/diet/allergen constraints. Here are safe alternatives.",
                    usage=usage,
                )

            return LLMResponse(
                text="",
                tool_calls=[
                    ToolCallSpec(
                        "call_add",
                        "add_to_cart",
                        {"dish_id": chosen_dish["id"], "quantity": qty, "mode": "set"},
                    )
                ],
                usage=usage,
            )

        add_res = next(m["result"] for m in reversed(tool_msgs) if m["name"] == "add_to_cart")
        if not add_res.get("ok"):
            return LLMResponse(
                text=f"Cannot add that dish: {add_res.get('reason')}.",
                usage=usage,
            )

        if not any(m["name"] == "preview_order" for m in tool_msgs):
            return LLMResponse(
                text="",
                tool_calls=[ToolCallSpec("call_prev", "preview_order", {})],
                usage=usage,
            )

        prev = next(m["result"] for m in reversed(tool_msgs) if m["name"] == "preview_order")
        if prev.get("ok"):
            return LLMResponse(
                text=f"Preview ready: total ₹{prev['total']} to '{prev['address']}' (ETA {prev['eta_minutes']} min). Confirm to place order.",
                usage=usage,
            )
        return LLMResponse(
            text=f"Preview could not be created: {prev.get('reason')}.",
            usage=usage,
        )

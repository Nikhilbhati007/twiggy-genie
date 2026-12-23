from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from app.services.auth import normalize_allergens, validate_diet

IST = timezone(timedelta(hours=5, minutes=30))
OVER_2000_THRESHOLD = 2000

ACK_BUDGET_EXCEEDED = "budget_exceeded"
ACK_OVER_2000 = "over_2000"

_EVAL_IST_OVERRIDE: ContextVar[datetime | None] = ContextVar("eval_ist_override", default=None)


def set_eval_ist_override(dt: datetime | None) -> None:
    """Test/eval-only hook to pin IST time when evaluating open-hours deterministically."""
    _EVAL_IST_OVERRIDE.set(dt)


@dataclass
class PolicyResult:
    allowed: bool
    reasons: list[str] = field(default_factory=list)
    code: str | None = None
    warnings: list[str] = field(default_factory=list)
    needs_ack: list[str] = field(default_factory=list)


def now_in_ist(override: datetime | None = None) -> datetime:
    target = override if override is not None else _EVAL_IST_OVERRIDE.get()
    if target is not None:
        if target.tzinfo is None:
            return target.replace(tzinfo=IST)
        return target.astimezone(IST)
    return datetime.now(IST)


def _parse_hhmm(hhmm: str) -> int:
    parts = hhmm.strip().split(":")
    if len(parts) != 2:
        raise ValueError(f"Invalid open_hours time format: '{hhmm}'")
    return int(parts[0]) * 60 + int(parts[1])


def is_restaurant_open_now(is_open: bool, open_hours: str, now_ist: datetime | None = None) -> tuple[bool, str | None]:
    if not is_open:
        return False, "Restaurant is currently closed (is_open=false)"
    try:
        start_str, end_str = open_hours.split("-", 1)
        start_mins = _parse_hhmm(start_str)
        end_mins = _parse_hhmm(end_str)
    except ValueError:
        return False, f"Invalid restaurant open_hours '{open_hours}'"

    current = now_in_ist(now_ist)
    cur_mins = current.hour * 60 + current.minute

    if start_mins == end_mins:
        return True, None
    if start_mins < end_mins:
        opened = start_mins <= cur_mins < end_mins
    else:
        # Overnight window such as 18:00-02:00
        opened = cur_mins >= start_mins or cur_mins < end_mins

    if not opened:
        return False, f"Restaurant is closed right now (open {open_hours} IST)"
    return True, None


def is_diet_allowed(user_diet: str, dish_veg_type: str, jain_friendly: bool) -> tuple[bool, str | None]:
    diet = validate_diet(user_diet)
    veg_type = dish_veg_type.strip().lower()
    if diet == "veg":
        if veg_type != "veg":
            return False, f"Dish is '{veg_type}', not allowed for veg diet"
    elif diet == "jain":
        if veg_type != "veg" or not jain_friendly:
            return False, "Dish is not Jain-friendly"
    elif diet == "eggetarian":
        if veg_type not in ("veg", "egg"):
            return False, f"Dish is '{veg_type}', not allowed for eggetarian diet"
    elif diet == "nonveg":
        pass
    return True, None


def find_allergen_conflicts(dish_allergens: list[str] | None, blocked_allergens: list[str] | None) -> list[str]:
    dish_norm = set(normalize_allergens(dish_allergens or []))
    blocked_norm = set(normalize_allergens(blocked_allergens or []))
    return sorted(dish_norm & blocked_norm)


def evaluate_dish_policy(
    *,
    user_diet: str,
    user_allergens: list[str] | None,
    dish_veg_type: str,
    dish_jain_friendly: bool,
    dish_allergens: list[str] | None,
    restaurant_is_open: bool,
    restaurant_open_hours: str,
    extra_allergens: list[str] | None = None,
    now_ist: datetime | None = None,
    check_open: bool = True,
) -> PolicyResult:
    reasons: list[str] = []
    code: str | None = None

    if check_open:
        open_ok, open_reason = is_restaurant_open_now(restaurant_is_open, restaurant_open_hours, now_ist=now_ist)
        if not open_ok and open_reason:
            reasons.append(open_reason)
            code = code or "RESTAURANT_CLOSED"

    diet_ok, diet_reason = is_diet_allowed(user_diet, dish_veg_type, dish_jain_friendly)
    if not diet_ok and diet_reason:
        reasons.append(diet_reason)
        code = code or "DIET_VIOLATION"

    combined_allergens = list(user_allergens or []) + list(extra_allergens or [])
    conflicts = find_allergen_conflicts(dish_allergens, combined_allergens)
    if conflicts:
        reasons.append(f"Contains restricted allergen(s): {', '.join(conflicts)}")
        code = code or "ALLERGEN_CONFLICT"

    return PolicyResult(allowed=len(reasons) == 0, reasons=reasons, code=code)


def evaluate_budget_and_acknowledgements(
    *,
    cart_total: int,
    profile_budget: int | None,
    request_budget: int | None = None,
) -> PolicyResult:
    reasons: list[str] = []
    warnings: list[str] = []
    needs_ack: list[str] = []
    code: str | None = None

    if request_budget is not None and cart_total > request_budget:
        reasons.append(f"Cart total ₹{cart_total} exceeds your stated limit of ₹{request_budget}")
        code = "REQUEST_BUDGET_EXCEEDED"

    if profile_budget is not None and cart_total > profile_budget:
        needs_ack.append(ACK_BUDGET_EXCEEDED)
        warnings.append(f"Cart total ₹{cart_total} exceeds your profile budget of ₹{profile_budget}")

    if cart_total > OVER_2000_THRESHOLD:
        needs_ack.append(ACK_OVER_2000)
        warnings.append(f"Cart total ₹{cart_total} exceeds ₹{OVER_2000_THRESHOLD} and requires a second confirmation")

    return PolicyResult(
        allowed=len(reasons) == 0,
        reasons=reasons,
        code=code,
        warnings=warnings,
        needs_ack=needs_ack,
    )


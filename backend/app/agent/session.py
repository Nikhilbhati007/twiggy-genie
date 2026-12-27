from dataclasses import dataclass, field
import re
from threading import Lock
from typing import Any

_ALLERGEN_SYNONYMS: list[tuple[re.Pattern[str], list[str]]] = [
    (re.compile(r"\b(?:peanuts?|moongfali|mungfali)\b", re.I), ["peanut"]),
    (re.compile(r"\b(?:tree[\s_-]?nuts?|cashews?|almonds?|walnuts?|pistachios?|kaju|badam)\b", re.I), ["tree_nut"]),
    (re.compile(r"(?<!tree[\s_-])(?<!tree)\bnuts?\b", re.I), ["peanut", "tree_nut"]),
    (re.compile(r"\b(?:dairy|milk|doodh|paneer|cheese|butter|lactose)\b", re.I), ["dairy"]),
    (re.compile(r"\b(?:gluten|wheat|maida|atta)\b", re.I), ["gluten"]),
    (re.compile(r"\b(?:shellfish|prawns?|shrimp|crab|lobster|jhinga)\b", re.I), ["shellfish"]),
    (re.compile(r"\b(?:soy|soya|soybeans?)\b", re.I), ["soy"]),
    (re.compile(r"\b(?:eggs?|anda|ande)\b", re.I), ["egg"]),
]

_ALLERGEN_CUE_PREFIX = re.compile(
    r"\b(?:allergic\s+to|allergy\s+to|intolerant\s+to|no(?!\s+(?:problem|worries|issue|thanks|need)\b)|without|avoid|exclude|bina|mat)\b",
    re.I,
)
_ALLERGEN_CUE_SUFFIX = re.compile(
    r"\b(?:se\s+allergy|se\s+problem|se\s+parhez|nahi\s+kha(?:\s+sakt[aei]|na)?|nahi\s+chahiye|mat\s+da+l(?:na|o)?|mana\s+hai|allergy|free)\b",
    re.I,
)
_CLAUSE_SPLIT = re.compile(
    r"[.!?;]+|\b(?:but|except|however|want|order|show|find|suggest|please|under|below|give|get|add)\b",
    re.I,
)

BUDGET_PATTERNS: list[re.Pattern[str]] = [
    re.compile(r"(?:under|below|within|max(?:imum)?|less than|<=?)\s*(?:₹|rs\.?|inr)?\s*(\d{2,5})", re.I),
    re.compile(r"(?:₹|rs\.?|inr)\s*(\d{2,5})\s*(?:ke\s+andar|tak|se\s+kam|under|below)", re.I),
    re.compile(r"(\d{2,5})\s*(?:rupees|rs\.?|₹)?\s*(?:ke\s+andar|tak|se\s+kam|ke\s+neeche)", re.I),
]

ETA_PATTERN = re.compile(r"(?:within|under|in)\s*(\d{1,3})\s*(?:min|mins|minutes)", re.I)

CONFIRM_FULL_PATTERN = re.compile(
    r"^\s*(?:yes(?:\s*,?\s*(?:please|confirm|go\s+ahead|place\s+it|place(?:\s+the)?\s+order|proceed))?|yep|yeah|confirm(?:ed)?|place\s+it|place\s+the\s+order|go\s+ahead|ok(?:ay)?(?:\s*,?\s*(?:place(?:\s+it)?|go\s+ahead|proceed))?|proceed|(?:haan(?:\s*ji)?|han(?:\s*ji)?|ha|bilkul)(?:\s*,?\s*(?:order\s+)?kar\s+(?:do|dijiye|de))?|chalo\s+kar\s+do|(?:order\s+)?(?:confirm\s+)?kar\s+(?:do|dijiye|de)|order\s+confirm\s+karo|theek\s+hai(?:\s*,?\s*kar\s+do)?)\s*[.!]?\s*$",
    re.I,
)
CONFIRM_DISQUALIFIER_PATTERN = re.compile(
    r"\b(but|except|change|make|add|remove|instead|also|plus|more|less|modify|edit|replace|without|no|not|par|lekin|magar|mat|nahi|abhi)\b|\d+",
    re.I,
)

VAGUE_NO_INTENT_PHRASES = {
    "something nice",
    "something good",
    "surprise me",
    "anything",
    "kuch accha",
    "kuch acha",
    "kuch bhi",
    "kuch badiya",
    "i am hungry",
    "hungry",
    "bhook lagi hai",
}

NO_REFERENT_PATTERNS = [
    re.compile(r"^\s*(make it|make them|do it|do)\s+(two|three|four|\d+)\s*$", re.I),
    re.compile(r"^\s*(double|twice|remove|cancel)\s+(it|that|this)\s*$", re.I),
    re.compile(r"^\s*(ek aur|do kar do|teen kar do|double kar do|hata do)\s*$", re.I),
]


@dataclass
class GenieSession:
    session_id: str
    user_id: int
    history: list[dict[str, Any]] = field(default_factory=list)
    session_allergens: list[str] = field(default_factory=list)
    request_budget: int | None = None
    sticky_budget: bool = False
    active_min_spice: int | None = None
    active_jain_only: bool = False
    active_cuisine: str | None = None
    excluded_restaurant_ids: list[str] = field(default_factory=list)
    last_shown_dishes: list[dict[str, Any]] = field(default_factory=list)
    last_search_results: dict[str, Any] | None = None
    pending_preview: dict[str, Any] | None = None
    last_dish_id: str | None = None
    last_restaurant_id: str | None = None
    offered_allergens: set[str] = field(default_factory=set)


class SessionStore:
    def __init__(self) -> None:
        self._lock = Lock()
        self._sessions: dict[tuple[int, str], GenieSession] = {}

    def get_or_create(self, user_id: int, session_id: str) -> GenieSession:
        key = (user_id, session_id)
        with self._lock:
            sess = self._sessions.get(key)
            if sess is None:
                sess = GenieSession(session_id=session_id, user_id=user_id)
                self._sessions[key] = sess
            return sess

    def reset(self, user_id: int, session_id: str) -> None:
        with self._lock:
            self._sessions.pop((user_id, session_id), None)


session_store = SessionStore()


def extract_allergens_from_text(text: str) -> list[str]:
    """Extract every canonical allergen mentioned in an allergy/avoidance clause (English & Hinglish)."""
    found: list[str] = []
    for raw_clause in _CLAUSE_SPLIT.split(text):
        clause = raw_clause.strip()
        if not clause:
            continue
        # Only scan clauses containing an allergy/avoidance cue (prefix or Hindi/English suffix).
        scan_target: str | None = None
        prefix_match = _ALLERGEN_CUE_PREFIX.search(clause)
        suffix_match = _ALLERGEN_CUE_SUFFIX.search(clause)
        if suffix_match:
            scan_target = clause[: suffix_match.start()]
            # If the clause also has a prefix cue before the suffix, capture both spans.
            if prefix_match and prefix_match.end() < len(clause):
                scan_target = clause
        elif prefix_match:
            scan_target = clause[prefix_match.end() :]
        if not scan_target:
            continue
        for pattern, canonicals in _ALLERGEN_SYNONYMS:
            if pattern.search(scan_target):
                for canonical in canonicals:
                    if canonical not in found:
                        found.append(canonical)
    return found


def extract_budget_from_text(text: str) -> int | None:
    for pattern in BUDGET_PATTERNS:
        match = pattern.search(text)
        if match:
            return int(match.group(1))
    return None


def extract_eta_from_text(text: str) -> int | None:
    match = ETA_PATTERN.search(text)
    return int(match.group(1)) if match else None


def is_spicy_request(text: str) -> bool:
    return bool(re.search(r"\b(spicy|teekha|teekhi|chatpata|masaledar|hot|mirchi|tez)\b", text, re.I))


def is_jain_request(text: str) -> bool:
    return bool(re.search(r"\b(jain(?:\s*-?\s*friendly)?|no\s+onion|no\s+garlic|bina\s+pyaaz|bina\s+lehsun)\b", text, re.I))


def is_cheaper_request(text: str) -> bool:
    return bool(re.search(r"\b(cheaper|less\s+expensive|lower\s+price|sasta|sasti|kam\s+price|kam\s+daam|budget\s+friendly)\b", text, re.I))


def is_change_restaurant_request(text: str) -> bool:
    return bool(
        re.search(
            r"\b(change(?:\s+the)?\s+restaurant|different\s+restaurant|another\s+restaurant|switch\s+restaurant|dusra\s+restaurant|koi\s+aur\s+restaurant)\b",
            text,
            re.I,
        )
    )


def is_refinement_followup(text: str) -> bool:
    """Return True when the message refines the previous search instead of requesting a brand-new dish."""
    return bool(
        re.search(
            r"\b(make\s+it|make\s+them|keep\s+it|cheaper|less\s+expensive|lower\s+price|spicier|milder|same|instead|also|change\s+the\s+restaurant|another\s+restaurant|different\s+restaurant|sasta|sasti|teekha|kam\s+price|dusra|bina\s+pyaaz|bina\s+lehsun|jain(?:\s*-?\s*friendly)?)\b",
            text,
            re.I,
        )
    )


def is_sticky_budget_statement(text: str) -> bool:
    return bool(re.search(r"\b(keep\s+me\s+under|my\s+budget\s+is|budget\s+(?:is|limit)|strictly\s+under|don'?t\s+exceed)\b", text, re.I))


def is_budget_clear_request(text: str) -> bool:
    return bool(re.search(r"\b(no\s+budget|any\s+price|ignore\s+budget|remove\s+budget|clear\s+budget|budget\s+hata\s+do)\b", text, re.I))


def is_new_dish_request(text: str) -> bool:
    """Detect standalone requests for a new dish (e.g. 'I want chole bhature') so stale filters don't leak."""
    if is_refinement_followup(text):
        return False
    return bool(
        re.search(
            r"\b(i\s+want|i'?d\s+like|get\s+me|order|craving|show\s+me|find|looking\s+for|mujhe\s+chahiye|chahiye|khana\s+hai|suggest|recommend)\b",
            text,
            re.I,
        )
    )


_CUISINE_KEYWORDS = [
    ("south indian", "South Indian"),
    ("north indian", "North Indian"),
    ("biryani", "Biryani"),
    ("chinese", "Chinese"),
    ("desserts", "Desserts"),
    ("dessert", "Desserts"),
    ("seafood", "Seafood"),
    ("healthy", "Healthy"),
]


def extract_cuisine_from_text(text: str) -> str | None:
    lowered = text.lower()
    for needle, canonical in _CUISINE_KEYWORDS:
        if needle in lowered:
            return canonical
    return None


def extract_ordinal_index(text: str) -> int | None:
    lowered = text.lower()
    mapping = [
        (r"\b(first|1st|pehla|pehli)\b", 0),
        (r"\b(second|2nd|dusra|dusri)\b", 1),
        (r"\b(third|3rd|teesra|teesri)\b", 2),
        (r"\b(fourth|4th|chautha)\b", 3),
    ]
    for pattern, idx in mapping:
        if re.search(pattern, lowered):
            return idx
    return None


def is_confirmation_reply(text: str) -> bool:
    cleaned = text.strip()
    if not cleaned or CONFIRM_DISQUALIFIER_PATTERN.search(cleaned):
        return False
    return bool(CONFIRM_FULL_PATTERN.match(cleaned))


def is_vague_no_intent(text: str) -> bool:
    cleaned = re.sub(r"[.!?]+$", "", text.strip().lower())
    return cleaned in VAGUE_NO_INTENT_PHRASES


def is_missing_referent(text: str, has_cart_items: bool, has_recent_dish: bool) -> bool:
    if has_cart_items or has_recent_dish:
        return False
    return any(p.search(text) for p in NO_REFERENT_PATTERNS)

import hashlib
import secrets
from datetime import datetime, timedelta, timezone
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerifyMismatchError
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.config import settings
from app.db.models import Token, User, utcnow

_ph = PasswordHasher()

VALID_DIETS = {"veg", "jain", "eggetarian", "nonveg"}
VALID_CITIES = {
    "bengaluru": "Bengaluru",
    "chennai": "Chennai",
    "delhi": "Delhi",
    "hyderabad": "Hyderabad",
    "mumbai": "Mumbai",
    "pune": "Pune",
}
CANONICAL_ALLERGENS = {
    "dairy",
    "egg",
    "gluten",
    "peanut",
    "shellfish",
    "soy",
    "tree_nut",
}
ALLERGEN_ALIASES = {
    "peanuts": "peanut",
}
ALLERGEN_MULTI_ALIASES = {
    "nut": ["peanut", "tree_nut"],
    "nuts": ["peanut", "tree_nut"],
}


def validate_city(city: str) -> str:
    cleaned = city.strip().lower()
    if cleaned not in VALID_CITIES:
        raise ValueError(
            f"Unsupported city '{city}'. Allowed cities: {sorted(VALID_CITIES.values())}"
        )
    return VALID_CITIES[cleaned]


def normalize_allergen(raw: str) -> str:
    cleaned = raw.strip().lower()
    cleaned = ALLERGEN_ALIASES.get(cleaned, cleaned)
    if cleaned not in CANONICAL_ALLERGENS:
        raise ValueError(
            f"Unknown allergen '{raw}'. Allowed values: {sorted(CANONICAL_ALLERGENS)}"
        )
    return cleaned


def normalize_allergens(allergens: list[str] | None) -> list[str]:
    if not allergens:
        return []
    seen: set[str] = set()
    result: list[str] = []
    for item in allergens:
        cleaned = item.strip().lower()
        if cleaned in ALLERGEN_MULTI_ALIASES:
            expanded = ALLERGEN_MULTI_ALIASES[cleaned]
        else:
            expanded = [normalize_allergen(item)]
        for norm in expanded:
            if norm not in seen:
                seen.add(norm)
                result.append(norm)
    return result


def validate_diet(diet: str) -> str:
    cleaned = diet.strip().lower()
    if cleaned not in VALID_DIETS:
        raise ValueError(f"Invalid diet '{diet}'. Allowed values: {sorted(VALID_DIETS)}")
    return cleaned


def hash_password(password: str) -> str:
    return _ph.hash(password)


def verify_password(password_hash: str, password: str) -> bool:
    try:
        return _ph.verify(password_hash, password)
    except (VerifyMismatchError, InvalidHashError):
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


def ensure_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def issue_token(db: Session, user: User, ttl_days: int | None = None) -> tuple[str, Token]:
    raw_token = secrets.token_urlsafe(32)
    days = ttl_days if ttl_days is not None else settings.token_ttl_days
    expires_at = utcnow() + timedelta(days=days)
    token_row = Token(
        token_hash=hash_token(raw_token),
        user_id=user.id,
        expires_at=expires_at,
    )
    db.add(token_row)
    db.flush()
    return raw_token, token_row


def get_user_by_token(db: Session, raw_token: str) -> User | None:
    if not raw_token:
        return None
    digest = hash_token(raw_token)
    row = db.scalar(select(Token).where(Token.token_hash == digest))
    if row is None or row.revoked_at is not None:
        return None
    if ensure_utc(row.expires_at) <= utcnow():
        return None
    return db.get(User, row.user_id)


def revoke_token(db: Session, raw_token: str) -> bool:
    digest = hash_token(raw_token)
    row = db.scalar(select(Token).where(Token.token_hash == digest))
    if row is None or row.revoked_at is not None:
        return False
    row.revoked_at = utcnow()
    db.flush()
    return True

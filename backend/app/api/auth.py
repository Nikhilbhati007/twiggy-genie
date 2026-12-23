import secrets
from fastapi import APIRouter, Depends, Header, HTTPException, status
from pydantic import BaseModel, Field, field_validator
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.api.deps import extract_bearer_token, get_current_user
from app.config import settings
from app.db.models import User
from app.db.session import get_db
from app.services.auth import (
    hash_password,
    issue_token,
    normalize_allergens,
    revoke_token,
    validate_city,
    validate_diet,
    verify_password,
)

router = APIRouter(tags=["auth"])


class SignupRequest(BaseModel):
    email: str = Field(..., min_length=3, max_length=255)
    password: str = Field(..., min_length=6, max_length=256)
    city: str = Field(default="Bengaluru")
    address: str = Field(default="")
    lat: float | None = None
    lng: float | None = None
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    budget: int | None = Field(default=None, gt=0)

    @field_validator("email")
    @classmethod
    def _clean_email(cls, v: str) -> str:
        cleaned = v.strip().lower()
        if "@" not in cleaned or "." not in cleaned.split("@", 1)[-1]:
            raise ValueError("Invalid email address")
        return cleaned

    @field_validator("city")
    @classmethod
    def _valid_city(cls, v: str) -> str:
        return validate_city(v)

    @field_validator("diet")
    @classmethod
    def _valid_diet(cls, v: str) -> str:
        return validate_diet(v)

    @field_validator("allergens")
    @classmethod
    def _valid_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


class LoginRequest(BaseModel):
    email: str
    password: str


class ProfileUpdateRequest(BaseModel):
    city: str | None = None
    address: str | None = None
    lat: float | None = None
    lng: float | None = None
    diet: str | None = None
    allergens: list[str] | None = None
    budget: int | None = Field(default=None, gt=0)

    @field_validator("city")
    @classmethod
    def _valid_city(cls, v: str | None) -> str | None:
        return validate_city(v) if v is not None else None

    @field_validator("diet")
    @classmethod
    def _valid_diet(cls, v: str | None) -> str | None:
        return validate_diet(v) if v is not None else None

    @field_validator("allergens")
    @classmethod
    def _valid_allergens(cls, v: list[str] | None) -> list[str] | None:
        return normalize_allergens(v) if v is not None else None


class ProfileResponse(BaseModel):
    id: int
    email: str
    city: str
    address: str
    lat: float | None
    lng: float | None
    diet: str
    allergens: list[str]
    budget: int | None
    is_eval: bool


class AuthResponse(BaseModel):
    token: str
    expires_at: str
    user: ProfileResponse


class EvalTokenRequest(BaseModel):
    email: str | None = Field(default=None, max_length=255)
    city: str = Field(default="Bengaluru")
    address: str = Field(default="Eval Address")
    lat: float | None = None
    lng: float | None = None
    diet: str = Field(default="veg")
    allergens: list[str] = Field(default_factory=list)
    budget: int | None = Field(default=None, gt=0)

    @field_validator("city")
    @classmethod
    def _valid_city(cls, v: str) -> str:
        return validate_city(v)

    @field_validator("diet")
    @classmethod
    def _valid_diet(cls, v: str) -> str:
        return validate_diet(v)

    @field_validator("allergens")
    @classmethod
    def _valid_allergens(cls, v: list[str]) -> list[str]:
        return normalize_allergens(v)


def _to_profile(user: User) -> ProfileResponse:
    return ProfileResponse(
        id=user.id,
        email=user.email,
        city=user.city,
        address=user.address,
        lat=user.lat,
        lng=user.lng,
        diet=user.diet,
        allergens=list(user.allergens or []),
        budget=user.budget,
        is_eval=user.is_eval,
    )


@router.post("/auth/signup", response_model=AuthResponse, status_code=status.HTTP_201_CREATED)
def signup(payload: SignupRequest, db: Session = Depends(get_db)):
    existing = db.scalar(select(User).where(User.email == payload.email))
    if existing is not None:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Email already registered")
    user = User(
        email=payload.email,
        password_hash=hash_password(payload.password),
        city=payload.city,
        address=payload.address,
        lat=payload.lat,
        lng=payload.lng,
        diet=payload.diet,
        allergens=payload.allergens,
        budget=payload.budget,
        is_eval=False,
    )
    db.add(user)
    db.flush()
    raw_token, token_row = issue_token(db, user)
    db.commit()
    db.refresh(user)
    return AuthResponse(token=raw_token, expires_at=token_row.expires_at.isoformat(), user=_to_profile(user))


@router.post("/auth/login", response_model=AuthResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)):
    email = payload.email.strip().lower()
    user = db.scalar(select(User).where(User.email == email))
    if user is None or not verify_password(user.password_hash, payload.password):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid email or password")
    raw_token, token_row = issue_token(db, user)
    db.commit()
    return AuthResponse(token=raw_token, expires_at=token_row.expires_at.isoformat(), user=_to_profile(user))


@router.post("/auth/logout")
def logout(authorization: str | None = Header(default=None), db: Session = Depends(get_db)):
    raw_token = extract_bearer_token(authorization)
    revoked = revoke_token(db, raw_token)
    db.commit()
    if not revoked:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or already revoked token")
    return {"revoked": True}


@router.get("/profile", response_model=ProfileResponse)
def get_profile(current_user: User = Depends(get_current_user)):
    return _to_profile(current_user)


@router.put("/profile", response_model=ProfileResponse)
def update_profile(
    payload: ProfileUpdateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    if payload.city is not None:
        current_user.city = payload.city
    if payload.address is not None:
        current_user.address = payload.address
    if payload.lat is not None:
        current_user.lat = payload.lat
    if payload.lng is not None:
        current_user.lng = payload.lng
    if payload.diet is not None:
        current_user.diet = payload.diet
    if payload.allergens is not None:
        current_user.allergens = payload.allergens
    if "budget" in payload.model_fields_set:
        current_user.budget = payload.budget
    db.commit()
    db.refresh(current_user)
    return _to_profile(current_user)


@router.post("/api/eval/token", response_model=AuthResponse)
def mint_eval_token(
    payload: EvalTokenRequest | None = None,
    x_eval_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    if settings.eval_admin_secret and x_eval_secret != settings.eval_admin_secret:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Invalid eval admin secret")
    req = payload or EvalTokenRequest()
    if req.email is not None:
        clean_email = req.email.strip().lower()
        existing = db.scalar(select(User).where(User.email == clean_email))
        if existing is not None:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Cannot mint an eval token for an existing account",
            )
        eval_email = clean_email
    else:
        eval_email = f"eval_{secrets.token_hex(8)}@twiggy.local"

    user = User(
        email=eval_email,
        password_hash=hash_password(secrets.token_urlsafe(24)),
        city=req.city,
        address=req.address,
        lat=req.lat,
        lng=req.lng,
        diet=req.diet,
        allergens=req.allergens,
        budget=req.budget,
        is_eval=True,
    )
    db.add(user)
    db.flush()
    raw_token, token_row = issue_token(db, user, ttl_days=7)
    db.commit()
    db.refresh(user)
    return AuthResponse(token=raw_token, expires_at=token_row.expires_at.isoformat(), user=_to_profile(user))

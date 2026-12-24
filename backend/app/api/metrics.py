from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy.orm import Session

from app.api.deps import extract_bearer_token
from app.config import settings
from app.db.session import get_db
from app.services.auth import get_user_by_token
from app.services.telemetry import get_metrics_summary

router = APIRouter(tags=["metrics"])


@router.get("/metrics/summary")
def metrics_summary(
    authorization: str | None = Header(default=None),
    x_eval_secret: str | None = Header(default=None),
    db: Session = Depends(get_db),
):
    """Return global telemetry with valid X-Eval-Secret, or strictly user-scoped metrics with Bearer auth."""
    if settings.eval_admin_secret and x_eval_secret == settings.eval_admin_secret:
        return get_metrics_summary(db, user_id=None)

    raw_token = extract_bearer_token(authorization)
    user = get_user_by_token(db, raw_token)
    if user is None:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Invalid or expired token")
    return get_metrics_summary(db, user_id=user.id)

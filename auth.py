import secrets
import contextvars
from fastapi import Depends, HTTPException, Header
from sqlalchemy.orm import Session
from database import get_db
from models import User

# Context variable for MCP auth - set by middleware, read by MCP tools
current_user_id: contextvars.ContextVar[int] = contextvars.ContextVar("current_user_id")


def generate_api_key() -> str:
    return "td-" + secrets.token_urlsafe(32)


def _extract_key(authorization: str | None) -> str:
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(status_code=401, detail="Missing or invalid Authorization header")
    return authorization.removeprefix("Bearer ").strip()


def get_current_user(
    authorization: str | None = Header(None),
    db: Session = Depends(get_db),
) -> User:
    key = _extract_key(authorization)
    user = db.query(User).filter(User.api_key == key, User.is_active.is_(True)).first()
    if not user:
        raise HTTPException(status_code=401, detail="Invalid or inactive API key")
    return user


def get_admin_user(user: User = Depends(get_current_user)) -> User:
    if not user.is_admin:
        raise HTTPException(status_code=403, detail="Admin access required")
    return user


def authenticate_key(api_key: str, db: Session) -> User | None:
    """Authenticate by raw API key string. Used by MCP middleware."""
    return db.query(User).filter(User.api_key == api_key, User.is_active.is_(True)).first()

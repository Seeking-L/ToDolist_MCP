"""Admin API routes for user management and server configuration."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import get_db
from models import User, ServerConfig, TodoList
from auth import get_admin_user, generate_api_key

router = APIRouter(prefix="/admin")


# ── Schemas ──────────────────────────────────────────────

class CreateUserRequest(BaseModel):
    name: str
    is_admin: bool = False

class UpdateConfigRequest(BaseModel):
    server_name: str | None = None
    public_mode: bool | None = None


# ── Server config ────────────────────────────────────────

@router.get("/config")
def get_config(admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    cfg = db.query(ServerConfig).first()
    return {
        "server_name": cfg.server_name,
        "public_mode": cfg.public_mode,
    }


@router.put("/config")
def update_config(req: UpdateConfigRequest, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    cfg = db.query(ServerConfig).first()
    if req.server_name is not None:
        cfg.server_name = req.server_name.strip()
    if req.public_mode is not None:
        cfg.public_mode = req.public_mode
    db.commit()
    return {"ok": True}


# ── User management ─────────────────────────────────────

@router.get("/users")
def list_users(admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    users = db.query(User).order_by(User.created_at.desc()).all()
    result = []
    for u in users:
        list_count = db.query(TodoList).filter(TodoList.user_id == u.id).count()
        result.append({
            "id": u.id,
            "name": u.name,
            "is_admin": u.is_admin,
            "is_active": u.is_active,
            "list_count": list_count,
            "created_at": u.created_at.isoformat(),
        })
    return result


@router.post("/users")
def create_user(req: CreateUserRequest, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    key = generate_api_key()
    user = User(name=name, api_key=key, is_admin=req.is_admin)
    db.add(user)
    db.commit()
    return {"id": user.id, "name": user.name, "api_key": key, "is_admin": user.is_admin}


@router.put("/users/{user_id}/toggle-active")
def toggle_user_active(user_id: int, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot disable yourself")
    user.is_active = not user.is_active
    db.commit()
    return {"id": user.id, "is_active": user.is_active}


@router.put("/users/{user_id}/reset-key")
def reset_user_key(user_id: int, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    user.api_key = generate_api_key()
    db.commit()
    return {"id": user.id, "api_key": user.api_key}


@router.delete("/users/{user_id}")
def delete_user(user_id: int, admin: User = Depends(get_admin_user), db: Session = Depends(get_db)):
    user = db.query(User).filter(User.id == user_id).first()
    if not user:
        raise HTTPException(status_code=404, detail="User not found")
    if user.id == admin.id:
        raise HTTPException(status_code=400, detail="Cannot delete yourself")
    db.delete(user)
    db.commit()
    return {"ok": True}

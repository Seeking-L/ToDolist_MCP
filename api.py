"""REST API routes for the web frontend."""

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from sqlalchemy.orm import Session
from database import get_db
from models import User, TodoList, TodoItem, ServerConfig
from auth import get_current_user, generate_api_key

router = APIRouter(prefix="/api")


# ── Schemas ──────────────────────────────────────────────

class ListCreate(BaseModel):
    title: str

class ListOut(BaseModel):
    id: int
    title: str
    item_count: int
    done_count: int
    created_at: str
    updated_at: str

class ItemOut(BaseModel):
    id: int
    text: str
    done: bool
    note: str
    sort_order: int

class ListDetail(BaseModel):
    id: int
    title: str
    items: list[ItemOut]

class ItemCreate(BaseModel):
    text: str
    note: str = ""
    done: bool = False

class ItemUpdate(BaseModel):
    text: str | None = None
    done: bool | None = None
    note: str | None = None

class ReorderRequest(BaseModel):
    item_ids: list[int]

class ListReorderRequest(BaseModel):
    list_ids: list[int]

class RegisterRequest(BaseModel):
    name: str


# ── Server info (public) ────────────────────────────────

@router.get("/info")
def server_info(db: Session = Depends(get_db)):
    cfg = db.query(ServerConfig).first()
    return {
        "server_name": cfg.server_name if cfg else "Todo Server",
        "public_mode": cfg.public_mode if cfg else False,
    }


# ── Self-registration (public mode only) ────────────────

@router.post("/register")
def register(req: RegisterRequest, db: Session = Depends(get_db)):
    cfg = db.query(ServerConfig).first()
    if not cfg or not cfg.public_mode:
        raise HTTPException(status_code=403, detail="Registration is disabled. Ask the admin for an invite.")
    name = req.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="Name is required")
    if len(name) > 100:
        raise HTTPException(status_code=400, detail="Name too long")
    key = generate_api_key()
    user = User(name=name, api_key=key)
    db.add(user)
    db.commit()
    return {"name": user.name, "api_key": key}


# ── Lists ────────────────────────────────────────────────

@router.get("/lists", response_model=list[ListOut])
def list_lists(user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lists = db.query(TodoList).filter(TodoList.user_id == user.id).order_by(TodoList.sort_order.asc(), TodoList.updated_at.desc()).all()
    result = []
    for lst in lists:
        items = lst.items
        result.append(ListOut(
            id=lst.id,
            title=lst.title,
            item_count=len(items),
            done_count=sum(1 for i in items if i.done),
            created_at=lst.created_at.isoformat(),
            updated_at=lst.updated_at.isoformat(),
        ))
    return result


@router.post("/lists")
def create_list(req: ListCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    max_order = db.query(TodoList.sort_order).filter(TodoList.user_id == user.id).order_by(TodoList.sort_order.desc()).first()
    next_order = (max_order[0] + 1) if max_order else 0
    lst = TodoList(title=req.title.strip(), user_id=user.id, sort_order=next_order)
    db.add(lst)
    db.commit()
    db.refresh(lst)
    return {"id": lst.id, "title": lst.title}


@router.put("/lists/reorder")
def reorder_lists(req: ListReorderRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    for idx, list_id in enumerate(req.list_ids):
        lst = db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user.id).first()
        if lst:
            lst.sort_order = idx
    db.commit()
    return {"ok": True}


@router.get("/lists/{list_id}", response_model=ListDetail)
def get_list(list_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lst = db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    return ListDetail(
        id=lst.id,
        title=lst.title,
        items=[ItemOut(id=i.id, text=i.text, done=i.done, note=i.note or "", sort_order=i.sort_order) for i in lst.items],
    )


@router.put("/lists/{list_id}")
def update_list(list_id: int, req: ListCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lst = db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    lst.title = req.title.strip()
    db.commit()
    return {"ok": True}


@router.delete("/lists/{list_id}")
def delete_list(list_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lst = db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    db.delete(lst)
    db.commit()
    return {"ok": True}


# ── Items ────────────────────────────────────────────────

@router.post("/lists/{list_id}/items")
def add_item(list_id: int, req: ItemCreate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lst = db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    max_order = db.query(TodoItem.sort_order).filter(TodoItem.list_id == list_id).order_by(TodoItem.sort_order.desc()).first()
    next_order = (max_order[0] + 1) if max_order else 0
    item = TodoItem(list_id=list_id, text=req.text.strip(), note=req.note, done=req.done, sort_order=next_order)
    db.add(item)
    db.commit()
    db.refresh(item)
    return {"id": item.id, "text": item.text, "sort_order": item.sort_order}


@router.put("/items/{item_id}")
def update_item(item_id: int, req: ItemUpdate, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = (
        db.query(TodoItem)
        .join(TodoList)
        .filter(TodoItem.id == item_id, TodoList.user_id == user.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    if req.text is not None:
        item.text = req.text.strip()
    if req.done is not None:
        item.done = req.done
    if req.note is not None:
        item.note = req.note
    db.commit()
    return {"ok": True}


@router.delete("/items/{item_id}")
def delete_item(item_id: int, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    item = (
        db.query(TodoItem)
        .join(TodoList)
        .filter(TodoItem.id == item_id, TodoList.user_id == user.id)
        .first()
    )
    if not item:
        raise HTTPException(status_code=404, detail="Item not found")
    db.delete(item)
    db.commit()
    return {"ok": True}


@router.put("/lists/{list_id}/reorder")
def reorder_items(list_id: int, req: ReorderRequest, user: User = Depends(get_current_user), db: Session = Depends(get_db)):
    lst = db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user.id).first()
    if not lst:
        raise HTTPException(status_code=404, detail="List not found")
    for idx, item_id in enumerate(req.item_ids):
        item = db.query(TodoItem).filter(TodoItem.id == item_id, TodoItem.list_id == list_id).first()
        if item:
            item.sort_order = idx
    db.commit()
    return {"ok": True}

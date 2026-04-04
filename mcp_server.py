"""MCP tool definitions for Claude Code integration.

Tools are registered on a FastMCP instance. Auth is handled via contextvars:
the ASGI middleware in app.py sets `current_user_id` before the MCP handler runs.
"""

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.server import TransportSecuritySettings
from database import SessionLocal
from models import TodoList, TodoItem
from auth import current_user_id

mcp = FastMCP(
    "todo-server",
    json_response=True,
    stateless_http=True,
    transport_security=TransportSecuritySettings(enable_dns_rebinding_protection=False),
)


def _db():
    return SessionLocal()


def _check_list_ownership(db, list_id: int, user_id: int) -> TodoList | None:
    return db.query(TodoList).filter(TodoList.id == list_id, TodoList.user_id == user_id).first()


# ── Tools ────────────────────────────────────────────────

@mcp.tool(description="List all your todolists. Returns id, title, and item counts.")
def todo_lists() -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        lists = db.query(TodoList).filter(TodoList.user_id == uid).order_by(TodoList.sort_order.asc(), TodoList.updated_at.desc()).all()
        if not lists:
            return "You have no todolists yet."
        lines = []
        for lst in lists:
            total = len(lst.items)
            done = sum(1 for i in lst.items if i.done)
            lines.append(f"- [{lst.id}] {lst.title}  ({done}/{total} done)")
        return "\n".join(lines)
    finally:
        db.close()


@mcp.tool(description="Get all items in a todolist by list ID.")
def todo_get(list_id: int) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        lst = _check_list_ownership(db, list_id, uid)
        if not lst:
            return f"List {list_id} not found."
        if not lst.items:
            return f'"{lst.title}" has no items.'
        lines = [f'# {lst.title}  (id={lst.id})', ""]
        for item in lst.items:
            check = "x" if item.done else " "
            line = f"- [{check}] (id={item.id}) {item.text}"
            if item.note:
                line += f"\n      Note: {item.note}"
            lines.append(line)
        return "\n".join(lines)
    finally:
        db.close()


@mcp.tool(description=(
    "Create a new todolist. Optionally provide items as a JSON array of objects "
    "with 'text', optional 'note', and optional 'done' fields."
))
def todo_create(title: str, items: list[dict] | None = None) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        lst = TodoList(title=title.strip(), user_id=uid)
        db.add(lst)
        db.flush()
        if items:
            for idx, it in enumerate(items):
                db.add(TodoItem(
                    list_id=lst.id,
                    text=it.get("text", "").strip(),
                    note=it.get("note", ""),
                    done=it.get("done", False),
                    sort_order=idx,
                ))
        db.commit()
        db.refresh(lst)
        count = len(lst.items)
        return f'Created todolist "{lst.title}" (id={lst.id}) with {count} item(s).'
    finally:
        db.close()


@mcp.tool(description="Add a single item to a todolist.")
def todo_add(list_id: int, text: str, note: str = "", done: bool = False) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        lst = _check_list_ownership(db, list_id, uid)
        if not lst:
            return f"List {list_id} not found."
        max_order = max((i.sort_order for i in lst.items), default=-1)
        item = TodoItem(list_id=list_id, text=text.strip(), note=note, done=done, sort_order=max_order + 1)
        db.add(item)
        db.commit()
        db.refresh(item)
        return f'Added item (id={item.id}): "{item.text}"'
    finally:
        db.close()


@mcp.tool(description=(
    "Batch update a todolist: replace all items. Takes a list_id and a JSON array "
    "of items. Each item: {text, done?, note?, id?}. "
    "Items with an existing id are updated; items without id are created; "
    "existing items not in the array are deleted. Array order = display order."
))
def todo_batch_update(list_id: int, items: list[dict]) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        lst = _check_list_ownership(db, list_id, uid)
        if not lst:
            return f"List {list_id} not found."

        existing = {item.id: item for item in lst.items}
        keep_ids = set()
        created = 0
        updated = 0

        for idx, it in enumerate(items):
            item_id = it.get("id")
            if item_id and item_id in existing:
                # Update existing
                obj = existing[item_id]
                if "text" in it:
                    obj.text = it["text"].strip()
                if "done" in it:
                    obj.done = it["done"]
                if "note" in it:
                    obj.note = it["note"]
                obj.sort_order = idx
                keep_ids.add(item_id)
                updated += 1
            else:
                # Create new
                obj = TodoItem(
                    list_id=list_id,
                    text=it.get("text", "").strip(),
                    note=it.get("note", ""),
                    done=it.get("done", False),
                    sort_order=idx,
                )
                db.add(obj)
                created += 1

        # Delete items not in the new list
        deleted = 0
        for eid, eobj in existing.items():
            if eid not in keep_ids:
                db.delete(eobj)
                deleted += 1

        db.commit()
        return f'Updated "{lst.title}": {created} added, {updated} updated, {deleted} removed. Total: {len(items)} items.'
    finally:
        db.close()


@mcp.tool(description="Update a single item's text, done status, or note.")
def todo_update_item(item_id: int, text: str | None = None, done: bool | None = None, note: str | None = None) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        item = (
            db.query(TodoItem)
            .join(TodoList)
            .filter(TodoItem.id == item_id, TodoList.user_id == uid)
            .first()
        )
        if not item:
            return f"Item {item_id} not found."
        if text is not None:
            item.text = text.strip()
        if done is not None:
            item.done = done
        if note is not None:
            item.note = note
        db.commit()
        status = "done" if item.done else "todo"
        return f'Updated item {item_id}: "{item.text}" [{status}]'
    finally:
        db.close()


@mcp.tool(description="Remove a single item from a todolist.")
def todo_remove_item(item_id: int) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        item = (
            db.query(TodoItem)
            .join(TodoList)
            .filter(TodoItem.id == item_id, TodoList.user_id == uid)
            .first()
        )
        if not item:
            return f"Item {item_id} not found."
        text = item.text
        db.delete(item)
        db.commit()
        return f'Removed item: "{text}"'
    finally:
        db.close()


@mcp.tool(description="Delete an entire todolist and all its items.")
def todo_delete_list(list_id: int) -> str:
    uid = current_user_id.get()
    db = _db()
    try:
        lst = _check_list_ownership(db, list_id, uid)
        if not lst:
            return f"List {list_id} not found."
        title = lst.title
        db.delete(lst)
        db.commit()
        return f'Deleted todolist "{title}" and all its items.'
    finally:
        db.close()

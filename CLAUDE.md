# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Commands

```bash
# Install dependencies
pip install -r requirements.txt

# Initialize database and create admin user
python manage.py init-db
python manage.py create-user "Name" --admin

# Run dev server (auto-reload)
uvicorn app:app --host 0.0.0.0 --port 8000 --reload

# Other CLI commands
python manage.py list-users
python manage.py set-public on|off
```

No test suite or linter is configured.

## Architecture

Single-process FastAPI server serving three interfaces over the same SQLite database:

- **REST API** (`/api/*`) — standard CRUD for the web frontend, auth via FastAPI dependency injection (`get_current_user`)
- **MCP endpoint** (`/mcp/`) — Streamable HTTP transport for Claude Code, auth via ASGI middleware that sets a `contextvars.ContextVar` (`current_user_id`) before MCP tools execute
- **Web frontend** (`/`, `/static/`) — self-contained SPA in `static/index.html`, dark theme, Chinese UI, no build step

### Dual auth pattern

This is the most important architectural detail. REST routes use FastAPI's `Depends(get_current_user)` for auth. MCP tools cannot use FastAPI dependencies because they run inside the MCP SDK's own handler, so `MCPAuthMiddleware` in `app.py` validates the API key and writes the user ID into `auth.current_user_id` (a `contextvars.ContextVar`). MCP tool functions in `mcp_server.py` read it via `current_user_id.get()`. Each MCP tool opens its own `SessionLocal()` DB session (not injected).

### Data flow

`app.py` is the composition root: creates the FastAPI app, includes `api.router` and `admin.router`, mounts the MCP app (wrapped in `MCPAuthMiddleware`), and serves static files. The MCP instance itself is created in `mcp_server.py` and imported by `app.py` for lifecycle management (`mcp.session_manager.run()` in lifespan).

### Key relationships

- `models.py` defines all SQLAlchemy models, imports `Base` from `database.py`
- `database.py` owns the engine, `SessionLocal`, `Base`, and `init_db()`
- `auth.py` owns API key generation (`td-` + 43 chars), the `current_user_id` context var, and FastAPI auth dependencies
- `admin.py` routes require `get_admin_user` (checks `is_admin` flag)
- `mcp_server.py` configures `FastMCP` with `stateless_http=True` and `json_response=True`

### Database

SQLite at `todolist.db` (override with `TODO_DB_PATH` env var). All data is user-scoped; deleting a user cascades to their lists and items via SQLAlchemy `cascade="all, delete-orphan"`.

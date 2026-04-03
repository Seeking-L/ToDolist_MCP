<div align="right">

**English** | [中文](README_zh.md)

</div>

# Todo Server

Cloud-based interactive todolist with Claude Code MCP integration.

Three ways to access the same data:
- **Web UI** — responsive dark-theme SPA, works on phone and desktop
- **Claude Code** — MCP tools, say "help me organize a todolist" in any conversation
- **REST API** — standard HTTP endpoints for programmatic access

## Quick Start

```bash
# Install dependencies
pip install -r requirements.txt

# Initialize database and create admin
python manage.py init-db
python manage.py create-user "YourName" --admin
# -> outputs your API Key (td-xxxx...)

# Start server
uvicorn app:app --host 0.0.0.0 --port 8000
```

Open `http://localhost:8000` in your browser, paste your API Key.

## Connect Claude Code

Add to `~/.claude.json` (the `mcpServers` field at the top level):

```json
{
  "mcpServers": {
    "todo": {
      "type": "http",
      "url": "https://your-server.com/mcp/",
      "headers": {
        "Authorization": "Bearer td-your-api-key-here"
      }
    }
  }
}
```

Then in any Claude Code session:

```
> Help me organize a todolist based on our discussion
> Mark "fix login bug" as done in my todolist
> Show me all my todolists
```

## Architecture

```
                               ┌─────────────────────────────┐
  Browser (phone/PC) ───────>  │       FastAPI Server         │
                               │                              │
  Claude Code ────────────────>│  /mcp   ── MCP Streamable HTTP│──> SQLite
                               │  /api/* ── REST API           │
                               │  /      ── Web Frontend       │
                               │  /admin ── Admin Panel        │
                               └─────────────────────────────┘
```

Single FastAPI process handles everything. MCP uses Streamable HTTP transport —
Claude Code connects directly via URL, no local scripts needed.

## Project Structure

```
todolist-server/
├── app.py              # FastAPI app, MCP lifecycle, auth middleware
├── models.py           # SQLAlchemy models (User, TodoList, TodoItem, ServerConfig)
├── database.py         # Database engine, session, init
├── auth.py             # API key auth, contextvars for MCP
├── api.py              # REST API routes (/api/*)
├── admin.py            # Admin routes (/admin/*)
├── mcp_server.py       # MCP tool definitions
├── manage.py           # CLI management tool
├── requirements.txt    # Python dependencies
├── static/
│   └── index.html      # Web frontend (self-contained SPA)
└── todolist.db         # SQLite database (auto-created)
```

## Data Model

```
ServerConfig         User                 TodoList             TodoItem
┌──────────────┐    ┌──────────────┐     ┌──────────────┐    ┌──────────────┐
│ server_name  │    │ name         │────>│ title        │───>│ text         │
│ public_mode  │    │ api_key      │     │ user_id (FK) │    │ list_id (FK) │
└──────────────┘    │ is_admin     │     │ created_at   │    │ done         │
                    │ is_active    │     │ updated_at   │    │ note         │
                    │ created_at   │     └──────────────┘    │ sort_order   │
                    └──────────────┘                          │ created_at   │
                                                              │ updated_at   │
                                                              └──────────────┘
```

Each user's data is fully isolated. Deleting a user cascades to all their lists and items.

## Authentication

Every request requires an API Key in the `Authorization` header:

```
Authorization: Bearer td-xxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxxx
```

- **REST API / Admin API**: FastAPI dependency extracts the key and resolves the user
- **MCP endpoint**: Custom ASGI middleware validates the key and sets a `contextvars.ContextVar` so MCP tools can read the current user ID without explicit parameters

API Keys are generated with the `td-` prefix + 43 URL-safe random characters.

## MCP Tools

These tools are available to Claude Code once connected:

| Tool | Parameters | Description |
|------|-----------|-------------|
| `todo_lists` | — | List all your todolists with progress |
| `todo_get` | `list_id` | Get all items in a list (with checkmarks and notes) |
| `todo_create` | `title`, `items?` | Create a new list, optionally pre-populated with items |
| `todo_add` | `list_id`, `text`, `note?`, `done?` | Add a single item |
| `todo_batch_update` | `list_id`, `items` | Replace all items in a list (smart diff: add/update/delete) |
| `todo_update_item` | `item_id`, `text?`, `done?`, `note?` | Update a single item |
| `todo_remove_item` | `item_id` | Remove a single item |
| `todo_delete_list` | `list_id` | Delete an entire list |

### `todo_batch_update` — the key tool

When you say "organize a todolist from our conversation", Claude Code uses this tool
to set the complete item list in one call:

- Items **with** an existing `id` field → updated in place
- Items **without** `id` → created as new
- Existing items **not** in the array → deleted
- Array order determines display order

## REST API

### Public

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/info` | Server name and public_mode status |
| POST | `/api/register` | Self-register (public mode only). Body: `{ "name": "..." }` |

### Lists (auth required)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/api/lists` | All your lists (with item/done counts) |
| POST | `/api/lists` | Create list. Body: `{ "title": "..." }` |
| GET | `/api/lists/:id` | Get list with all items |
| PUT | `/api/lists/:id` | Rename list. Body: `{ "title": "..." }` |
| DELETE | `/api/lists/:id` | Delete list and all items |

### Items (auth required)

| Method | Path | Description |
|--------|------|-------------|
| POST | `/api/lists/:id/items` | Add item. Body: `{ "text", "note?", "done?" }` |
| PUT | `/api/items/:id` | Update item. Body: `{ "text?", "done?", "note?" }` |
| DELETE | `/api/items/:id` | Delete item |
| PUT | `/api/lists/:id/reorder` | Reorder items. Body: `{ "item_ids": [3, 1, 2] }` |

### Admin (admin auth required)

| Method | Path | Description |
|--------|------|-------------|
| GET | `/admin/config` | Get server config |
| PUT | `/admin/config` | Update config. Body: `{ "server_name?", "public_mode?" }` |
| GET | `/admin/users` | List all users with stats |
| POST | `/admin/users` | Create user. Body: `{ "name", "is_admin?" }`. Returns API key |
| PUT | `/admin/users/:id/toggle-active` | Enable/disable user |
| PUT | `/admin/users/:id/reset-key` | Generate new API key |
| DELETE | `/admin/users/:id` | Delete user and all their data |

## CLI Management

```bash
python manage.py init-db                     # Create database tables
python manage.py create-user "Alice"         # Create regular user
python manage.py create-user "Bob" --admin   # Create admin user
python manage.py list-users                  # Show all users
python manage.py set-public on               # Enable self-registration
python manage.py set-public off              # Disable self-registration
```

## Web Frontend

Responsive single-page app, dark theme, no external dependencies.

**Views:**
- **Login** — paste your API Key (+ registration form if public mode is on)
- **Lists** — see all your todolists, tap to open, FAB to create
- **Detail** — full item management:
  - Drag handle (mouse & touch) for reordering
  - Tap checkbox to toggle done
  - Tap text to inline edit
  - Tap clip icon to expand/collapse note
  - Tap X to delete
  - Clear completed / delete list
- **Admin** — toggle public mode, manage users (add/disable/reset key/delete)

Mobile-optimized with touch drag-and-drop support.

## Multi-User Setup

### Private mode (default)

Admin creates accounts and shares API Keys manually:

```bash
python manage.py create-user "Alice"
# Give Alice her key, she configures Claude Code or opens the web UI
```

### Public mode

Enable self-registration:

```bash
python manage.py set-public on
```

Anyone can visit the web UI, register with a name, and get an API Key.
Admin can disable/delete users from the admin panel.

### Using someone else's server

Each user configures their own server URL and API Key:

Add to `~/.claude.json`:

```json
{
  "mcpServers": {
    "todo": {
      "type": "http",
      "url": "https://friend-server.com/mcp/",
      "headers": { "Authorization": "Bearer td-key-from-friend" }
    }
  }
}
```

## Production Deployment

### With systemd

```ini
# /etc/systemd/system/todolist.service
[Unit]
Description=Todo Server
After=network.target

[Service]
User=www-data
WorkingDirectory=/opt/todolist-server
ExecStart=/opt/todolist-server/venv/bin/uvicorn app:app --host 127.0.0.1 --port 8000
Restart=always

[Install]
WantedBy=multi-user.target
```

### With nginx reverse proxy + HTTPS

```nginx
server {
    listen 443 ssl;
    server_name todo.example.com;

    ssl_certificate     /path/to/cert.pem;
    ssl_certificate_key /path/to/key.pem;

    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        # Required for MCP SSE streaming
        proxy_buffering off;
        proxy_cache off;
    }
}
```

Note: `proxy_buffering off` is important for MCP's server-sent events to work correctly.

## Dependencies

| Package | Purpose |
|---------|---------|
| fastapi | Web framework |
| uvicorn | ASGI server |
| sqlalchemy | ORM / database |
| mcp | Model Context Protocol server SDK |

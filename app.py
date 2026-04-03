"""Main FastAPI application.

Combines REST API, admin API, MCP endpoint, and static file serving.
"""

from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse, JSONResponse
from starlette.middleware.cors import CORSMiddleware
from starlette.types import ASGIApp, Receive, Scope, Send
import os

from database import init_db, SessionLocal
from models import User
from auth import current_user_id
from api import router as api_router
from admin import router as admin_router
from mcp_server import mcp


# ── MCP Auth Middleware ──────────────────────────────────
# Wraps the MCP ASGI app to authenticate via API key
# and set the current_user_id context variable.

class MCPAuthMiddleware:
    def __init__(self, app: ASGIApp):
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http":
            headers = dict(scope.get("headers", []))
            auth_header = headers.get(b"authorization", b"").decode()

            if not auth_header.startswith("Bearer "):
                response = JSONResponse(status_code=401, content={"error": "Missing API key"})
                await response(scope, receive, send)
                return

            api_key = auth_header.removeprefix("Bearer ").strip()
            db = SessionLocal()
            try:
                user = db.query(User).filter(User.api_key == api_key, User.is_active.is_(True)).first()
            finally:
                db.close()

            if not user:
                response = JSONResponse(status_code=401, content={"error": "Invalid API key"})
                await response(scope, receive, send)
                return

            token = current_user_id.set(user.id)
            try:
                await self.app(scope, receive, send)
            finally:
                current_user_id.reset(token)
        else:
            await self.app(scope, receive, send)


# ── App lifecycle ────────────────────────────────────────

@asynccontextmanager
async def lifespan(app: FastAPI):
    init_db()
    # Start MCP session manager lifecycle (required for task group)
    async with mcp.session_manager.run():
        yield


# ── Create app ───────────────────────────────────────────

# Configure MCP path before creating the app
mcp.settings.streamable_http_path = "/"
mcp_app = mcp.streamable_http_app()

app = FastAPI(title="Todo Server", lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# REST API + Admin API
app.include_router(api_router)
app.include_router(admin_router)

# MCP endpoint with auth wrapper
app.mount("/mcp", MCPAuthMiddleware(mcp_app))

# Static files
static_dir = os.path.join(os.path.dirname(__file__), "static")
if os.path.isdir(static_dir):
    app.mount("/static", StaticFiles(directory=static_dir), name="static")


# Serve index.html at root
@app.get("/")
async def index():
    index_path = os.path.join(static_dir, "index.html")
    if os.path.exists(index_path):
        return FileResponse(index_path)
    return {"message": "Todo Server is running. Put index.html in static/ for the web UI."}


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("app:app", host="0.0.0.0", port=8000, reload=True)

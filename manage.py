#!/usr/bin/env python3
"""CLI management tool for the Todo Server."""

import sys
from database import init_db, SessionLocal
from models import User, ServerConfig
from auth import generate_api_key


def cmd_init_db():
    """Initialize the database (create tables)."""
    init_db()
    print("Database initialized.")


def cmd_create_user(name: str, admin: bool = False):
    """Create a new user and print their API key."""
    init_db()
    db = SessionLocal()
    key = generate_api_key()
    user = User(name=name, api_key=key, is_admin=admin)
    db.add(user)
    db.commit()
    print(f"User created:")
    print(f"  Name:    {name}")
    print(f"  Admin:   {admin}")
    print(f"  API Key: {key}")
    print()
    print("Add this to Claude Code settings (~/.claude/settings.json):")
    print(f"""
{{
  "mcpServers": {{
    "todo": {{
      "url": "https://YOUR_SERVER/mcp",
      "headers": {{
        "Authorization": "Bearer {key}"
      }}
    }}
  }}
}}""")
    db.close()


def cmd_list_users():
    """List all users."""
    init_db()
    db = SessionLocal()
    users = db.query(User).all()
    if not users:
        print("No users.")
        return
    for u in users:
        status = "active" if u.is_active else "DISABLED"
        role = "admin" if u.is_admin else "user"
        print(f"  [{u.id}] {u.name} ({role}, {status}) key={u.api_key[:12]}...")
    db.close()


def cmd_set_public(enabled: bool):
    """Enable or disable public registration mode."""
    init_db()
    db = SessionLocal()
    cfg = db.query(ServerConfig).first()
    cfg.public_mode = enabled
    db.commit()
    state = "ENABLED" if enabled else "DISABLED"
    print(f"Public registration: {state}")
    db.close()


def usage():
    print("""Usage: python manage.py <command> [args]

Commands:
  init-db                    Initialize the database
  create-user <name>         Create a regular user
  create-user <name> --admin Create an admin user
  list-users                 List all users
  set-public on|off          Enable/disable public registration
""")


if __name__ == "__main__":
    args = sys.argv[1:]
    if not args:
        usage()
        sys.exit(1)

    cmd = args[0]

    if cmd == "init-db":
        cmd_init_db()
    elif cmd == "create-user":
        if len(args) < 2:
            print("Error: provide a user name")
            sys.exit(1)
        name = args[1]
        admin = "--admin" in args
        cmd_create_user(name, admin)
    elif cmd == "list-users":
        cmd_list_users()
    elif cmd == "set-public":
        if len(args) < 2 or args[1] not in ("on", "off"):
            print("Error: use 'on' or 'off'")
            sys.exit(1)
        cmd_set_public(args[1] == "on")
    else:
        print(f"Unknown command: {cmd}")
        usage()
        sys.exit(1)

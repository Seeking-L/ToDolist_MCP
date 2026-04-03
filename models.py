from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, Text, DateTime, ForeignKey
from sqlalchemy.orm import relationship
from database import Base


def _utcnow():
    return datetime.now(timezone.utc)


class ServerConfig(Base):
    __tablename__ = "server_config"

    id = Column(Integer, primary_key=True, default=1)
    server_name = Column(String(100), default="Todo Server")
    public_mode = Column(Boolean, default=False)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), nullable=False)
    api_key = Column(String(64), unique=True, index=True, nullable=False)
    is_admin = Column(Boolean, default=False)
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=_utcnow)

    lists = relationship("TodoList", back_populates="user", cascade="all, delete-orphan")


class TodoList(Base):
    __tablename__ = "lists"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id"), nullable=False)
    title = Column(String(200), nullable=False)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)
    sort_order = Column(Integer, default=0)

    user = relationship("User", back_populates="lists")
    items = relationship(
        "TodoItem", back_populates="list", cascade="all, delete-orphan",
        order_by="TodoItem.sort_order",
    )


class TodoItem(Base):
    __tablename__ = "items"

    id = Column(Integer, primary_key=True, index=True)
    list_id = Column(Integer, ForeignKey("lists.id"), nullable=False)
    text = Column(String(500), nullable=False)
    done = Column(Boolean, default=False)
    note = Column(Text, default="")
    sort_order = Column(Integer, default=0)
    created_at = Column(DateTime, default=_utcnow)
    updated_at = Column(DateTime, default=_utcnow, onupdate=_utcnow)

    list = relationship("TodoList", back_populates="items")

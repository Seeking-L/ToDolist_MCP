import os
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, DeclarativeBase

DB_PATH = os.environ.get("TODO_DB_PATH", os.path.join(os.path.dirname(__file__), "todolist.db"))
DATABASE_URL = f"sqlite:///{DB_PATH}"

engine = create_engine(DATABASE_URL, connect_args={"check_same_thread": False})
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


class Base(DeclarativeBase):
    pass


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def init_db():
    from models import ServerConfig, User, TodoList, TodoItem  # noqa: F401
    Base.metadata.create_all(bind=engine)
    # Migration: add sort_order to lists if missing
    from sqlalchemy import inspect as _sa_inspect, text as _text
    try:
        cols = [c['name'] for c in _sa_inspect(engine).get_columns('lists')]
        if 'sort_order' not in cols:
            with engine.begin() as conn:
                conn.execute(_text("ALTER TABLE lists ADD COLUMN sort_order INTEGER DEFAULT 0"))
    except Exception:
        pass
    db = SessionLocal()
    if not db.query(ServerConfig).first():
        db.add(ServerConfig())
        db.commit()
    db.close()

import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Iterator

from .config import settings

SCHEMA = """
CREATE TABLE IF NOT EXISTS inventory (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    name            TEXT NOT NULL UNIQUE,
    quantity        REAL NOT NULL DEFAULT 0,
    unit            TEXT NOT NULL DEFAULT '个',
    expires_on      TEXT,
    updated_at      TEXT NOT NULL,
    category        TEXT,
    storage         TEXT,
    stored_on       TEXT,
    best_before     TEXT,
    shelf_life_days INTEGER
);

CREATE TABLE IF NOT EXISTS sessions (
    id                  TEXT PRIMARY KEY,
    people              INTEGER,
    avoid               TEXT,
    preference          TEXT,
    last_plan           TEXT,
    last_shopping_list  TEXT,
    created_at          TEXT NOT NULL,
    updated_at          TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS messages (
    id          INTEGER PRIMARY KEY AUTOINCREMENT,
    session_id  TEXT NOT NULL,
    role        TEXT NOT NULL,
    content     TEXT NOT NULL,
    created_at  TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_session ON messages(session_id);

CREATE TABLE IF NOT EXISTS recipes_cache (
    key         TEXT PRIMARY KEY,
    payload     TEXT NOT NULL,
    fetched_at  TEXT NOT NULL
);
"""

# Alpha 的 inventory 表没有这些列，启动时自动 ALTER TABLE 做增量迁移
INVENTORY_MIGRATIONS: tuple[tuple[str, str], ...] = (
    ("category", "TEXT"),
    ("storage", "TEXT"),
    ("stored_on", "TEXT"),
    ("best_before", "TEXT"),
    ("shelf_life_days", "INTEGER"),
)


def _connect() -> sqlite3.Connection:
    Path(settings.db_path).parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(settings.db_path, check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA journal_mode=WAL")
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


@contextmanager
def get_db() -> Iterator[sqlite3.Connection]:
    conn = _connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with get_db() as conn:
        conn.executescript(SCHEMA)
        existing = {row[1] for row in conn.execute("PRAGMA table_info(inventory)").fetchall()}
        for column, decl in INVENTORY_MIGRATIONS:
            if column not in existing:
                conn.execute(f"ALTER TABLE inventory ADD COLUMN {column} {decl}")

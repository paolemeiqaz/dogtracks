"""SQLite 存储：用户、尿意批次、领地、决斗。"""

from __future__ import annotations

import os
import sqlite3
import threading
from typing import Any, Dict, Iterable, List, Optional, Sequence

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    color TEXT NOT NULL,
    created_at REAL NOT NULL,
    coins INTEGER NOT NULL DEFAULT 0,
    token_hash TEXT UNIQUE NOT NULL,
    lat REAL,
    lon REAL,
    accuracy REAL,
    pos_at REAL,
    session_distance REAL NOT NULL DEFAULT 0,
    last_move_lat REAL,
    last_move_lon REAL
);

CREATE TABLE IF NOT EXISTS urine_lots (
    id TEXT PRIMARY KEY,
    user_id TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    amount INTEGER NOT NULL,
    remaining INTEGER NOT NULL,
    source TEXT NOT NULL,
    week_key TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_urine_user ON urine_lots(user_id);

CREATE TABLE IF NOT EXISTS territories (
    id TEXT PRIMARY KEY,
    owner_id TEXT NOT NULL,
    kind TEXT NOT NULL,
    points TEXT NOT NULL,
    area REAL NOT NULL,
    created_at REAL NOT NULL,
    color TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS idx_territory_owner ON territories(owner_id);

CREATE TABLE IF NOT EXISTS duels (
    id TEXT PRIMARY KEY,
    challenger_id TEXT NOT NULL,
    opponent_id TEXT NOT NULL,
    status TEXT NOT NULL,
    created_at REAL NOT NULL,
    expires_at REAL NOT NULL,
    challenger_movement REAL NOT NULL DEFAULT 0,
    opponent_movement REAL NOT NULL DEFAULT 0,
    result TEXT,
    resolved_at REAL
);
CREATE INDEX IF NOT EXISTS idx_duel_opponent ON duels(opponent_id, status);
CREATE INDEX IF NOT EXISTS idx_duel_challenger ON duels(challenger_id, status);
"""


class Store:
    """一个进程内共享的 SQLite 连接 + 可重入锁。"""

    def __init__(self, path: str) -> None:
        os.makedirs(os.path.dirname(os.path.abspath(path)) or ".", exist_ok=True)
        self.path = path
        self._lock = threading.RLock()
        self._conn = sqlite3.connect(path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row
        self._conn.execute("PRAGMA journal_mode=WAL")
        self._conn.execute("PRAGMA synchronous=NORMAL")
        self._conn.executescript(SCHEMA)
        self._conn.commit()

    # ------------------------------------------------------------ 基础
    @property
    def lock(self) -> threading.RLock:
        return self._lock

    def execute(self, sql: str, params: Sequence[Any] = ()) -> sqlite3.Cursor:
        with self._lock:
            cur = self._conn.execute(sql, params)
            self._conn.commit()
            return cur

    def executemany(self, sql: str, rows: Iterable[Sequence[Any]]) -> None:
        with self._lock:
            self._conn.executemany(sql, rows)
            self._conn.commit()

    def query(self, sql: str, params: Sequence[Any] = ()) -> List[sqlite3.Row]:
        with self._lock:
            return list(self._conn.execute(sql, params).fetchall())

    def query_one(self, sql: str, params: Sequence[Any] = ()) -> Optional[sqlite3.Row]:
        rows = self.query(sql, params)
        return rows[0] if rows else None

    def close(self) -> None:
        with self._lock:
            self._conn.close()


def user_row(row: sqlite3.Row) -> Dict[str, Any]:
    return dict(row)

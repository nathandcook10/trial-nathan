"""SQLite storage: every check, every transition, and per-product state."""

import sqlite3
from typing import Optional

SCHEMA = """
CREATE TABLE IF NOT EXISTS checks (
    id          INTEGER PRIMARY KEY,
    ts_pt       TEXT NOT NULL,   -- ISO-8601 Pacific time with offset
    ts_utc      TEXT NOT NULL,   -- ISO-8601 UTC, for sorting
    product     TEXT NOT NULL,
    tcin        TEXT NOT NULL,
    url         TEXT NOT NULL,
    in_stock    TEXT,            -- 'yes' / 'no' / NULL when the check failed
    status      TEXT,            -- raw Target availability status, e.g. IN_STOCK
    http_status INTEGER,
    error       TEXT
);
CREATE INDEX IF NOT EXISTS idx_checks_tcin_ts ON checks (tcin, ts_utc);

CREATE TABLE IF NOT EXISTS transitions (
    id               INTEGER PRIMARY KEY,
    ts_pt            TEXT NOT NULL,  -- when the new state was first observed
    ts_utc           TEXT NOT NULL,
    product          TEXT NOT NULL,
    tcin             TEXT NOT NULL,
    url              TEXT NOT NULL,
    new_state        TEXT NOT NULL,  -- 'in_stock' / 'out_of_stock'
    prev_seen_pt     TEXT,           -- last check that still showed the old state
    prev_seen_utc    TEXT,
    notified         INTEGER NOT NULL DEFAULT 0,
    notify_priority  INTEGER,
    notify_error     TEXT
);
CREATE INDEX IF NOT EXISTS idx_transitions_tcin_ts ON transitions (tcin, ts_utc);

CREATE TABLE IF NOT EXISTS product_state (
    tcin               TEXT PRIMARY KEY,
    product            TEXT NOT NULL,
    url                TEXT NOT NULL,
    in_stock           TEXT,     -- last definite state: 'yes' / 'no'
    last_definite_utc  TEXT,     -- last check that returned a definite state
    consecutive_errors INTEGER NOT NULL DEFAULT 0,
    skip_until_utc     TEXT      -- per-product backoff after repeated errors
);

CREATE TABLE IF NOT EXISTS meta (
    key   TEXT PRIMARY KEY,
    value TEXT
);
"""


def connect(path: str) -> sqlite3.Connection:
    conn = sqlite3.connect(path, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA busy_timeout = 30000")
    conn.executescript(SCHEMA)
    return conn


def get_meta(conn: sqlite3.Connection, key: str) -> Optional[str]:
    row = conn.execute("SELECT value FROM meta WHERE key = ?", (key,)).fetchone()
    return row["value"] if row else None


def set_meta(conn: sqlite3.Connection, key: str, value: Optional[str]) -> None:
    conn.execute(
        "INSERT INTO meta (key, value) VALUES (?, ?) "
        "ON CONFLICT(key) DO UPDATE SET value = excluded.value",
        (key, value),
    )
    conn.commit()


def get_state(conn: sqlite3.Connection, tcin: str) -> Optional[sqlite3.Row]:
    return conn.execute("SELECT * FROM product_state WHERE tcin = ?", (tcin,)).fetchone()


def upsert_state(conn: sqlite3.Connection, tcin: str, **fields) -> None:
    cols = ["tcin"] + list(fields)
    placeholders = ", ".join("?" for _ in cols)
    updates = ", ".join(f"{c} = excluded.{c}" for c in fields)
    conn.execute(
        f"INSERT INTO product_state ({', '.join(cols)}) VALUES ({placeholders}) "
        f"ON CONFLICT(tcin) DO UPDATE SET {updates}",
        [tcin] + list(fields.values()),
    )


def insert_check(conn: sqlite3.Connection, **row) -> None:
    cols = ", ".join(row)
    conn.execute(
        f"INSERT INTO checks ({cols}) VALUES ({', '.join('?' for _ in row)})",
        list(row.values()),
    )


def insert_transition(conn: sqlite3.Connection, **row) -> int:
    cols = ", ".join(row)
    cur = conn.execute(
        f"INSERT INTO transitions ({cols}) VALUES ({', '.join('?' for _ in row)})",
        list(row.values()),
    )
    return cur.lastrowid


def mark_notified(conn, transition_id: int, ok: bool, priority: int, error: Optional[str]) -> None:
    conn.execute(
        "UPDATE transitions SET notified = ?, notify_priority = ?, notify_error = ? WHERE id = ?",
        (1 if ok else 0, priority, error, transition_id),
    )

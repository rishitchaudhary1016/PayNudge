"""SQLite storage: one small file (data/paynudge.db), no server to install."""
from __future__ import annotations

import json
import sqlite3
from datetime import datetime
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS invoices (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_number TEXT NOT NULL,
    invoice_number_norm TEXT NOT NULL,
    client_name TEXT, client_phone TEXT, client_email TEXT,
    invoice_date TEXT, due_date TEXT,
    line_items_json TEXT,
    subtotal_paise INTEGER, tax_paise INTEGER, total_paise INTEGER NOT NULL,
    source_name TEXT, extraction_method TEXT, extraction_json TEXT,
    checks_json TEXT, acknowledged_json TEXT,
    plink_id TEXT, plink_url TEXT, plink_amount_paise INTEGER,
    plink_status TEXT DEFAULT 'not_created',
    status_checked_at TEXT, paid_at TEXT,
    is_demo_data INTEGER DEFAULT 0,
    created_at TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    invoice_id INTEGER, at TEXT NOT NULL, kind TEXT NOT NULL, detail TEXT
);
CREATE TABLE IF NOT EXISTS mock_links (
    id TEXT PRIMARY KEY, amount INTEGER NOT NULL, status TEXT NOT NULL,
    reference_id TEXT, short_url TEXT, payload_json TEXT, created_at TEXT, paid_at TEXT
);
CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT);
"""


def now() -> str:
    return datetime.now().isoformat(timespec="seconds")


def connect(path: str | Path) -> sqlite3.Connection:
    path = Path(path)
    if str(path) != ":memory:":
        path.parent.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(str(path), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.executescript(SCHEMA)
    return conn


def log_event(conn, invoice_id: int | None, kind: str, detail: str = "") -> None:
    conn.execute("INSERT INTO events(invoice_id, at, kind, detail) VALUES (?,?,?,?)", (invoice_id, now(), kind, detail))
    conn.commit()


def insert_invoice(conn, row: dict) -> int:
    row = dict(row)
    row.setdefault("created_at", now())
    for key in ("line_items_json", "extraction_json", "checks_json", "acknowledged_json"):
        if key in row and not isinstance(row[key], str):
            row[key] = json.dumps(row[key], ensure_ascii=False, default=str)
    cols = ",".join(row)
    cur = conn.execute(f"INSERT INTO invoices({cols}) VALUES ({','.join('?' * len(row))})", list(row.values()))
    conn.commit()
    return cur.lastrowid


def update_invoice(conn, invoice_id: int, **fields) -> None:
    sets = ",".join(f"{k}=?" for k in fields)
    conn.execute(f"UPDATE invoices SET {sets} WHERE id=?", [*fields.values(), invoice_id])
    conn.commit()


def get_invoice(conn, invoice_id: int) -> dict | None:
    r = conn.execute("SELECT * FROM invoices WHERE id=?", (invoice_id,)).fetchone()
    return dict(r) if r else None


def list_invoices(conn) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM invoices ORDER BY due_date IS NULL, due_date, id")]


def existing_numbers(conn) -> set[str]:
    return {r[0] for r in conn.execute("SELECT invoice_number_norm FROM invoices")}


def events_for(conn, invoice_id: int) -> list[dict]:
    return [dict(r) for r in conn.execute("SELECT * FROM events WHERE invoice_id=? ORDER BY id", (invoice_id,))]


def get_setting(conn, key: str, default: str = "") -> str:
    r = conn.execute("SELECT value FROM settings WHERE key=?", (key,)).fetchone()
    return r[0] if r else default


def set_setting(conn, key: str, value: str) -> None:
    conn.execute("INSERT INTO settings(key,value) VALUES (?,?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
                 (key, value))
    conn.commit()

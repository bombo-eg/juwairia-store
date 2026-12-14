"""Supabase PostgreSQL adapter for the original Accessories Business Manager.

The original templates and workflows are retained. SQL is executed against the
`abm` compatibility schema created by supabase/accessories-app-compat.sql.
"""
import json
import os
from datetime import datetime
from pathlib import Path

import psycopg
from psycopg.rows import tuple_row
from dotenv import load_dotenv

BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "backups"
load_dotenv(BASE_DIR / ".env")

DATABASE_URL = os.getenv("SUPABASE_DB_URL", "").strip()

DEFAULT_LISTS = {
    "categories": ["Chain", "Ring", "Bracelet", "Earrings", "Gift", "Other"],
    "payment_methods": ["Cash", "COD", "InstaPay", "Bank Transfer", "E-Wallet", "Other"],
    "order_statuses": ["New", "Confirmed", "Preparing", "Shipped", "Delivered", "Cancelled", "Returned"],
    "expense_categories": ["Advertising", "Packaging", "Gifts", "Shipping", "Salaries", "Transportation", "Other"],
    "return_reasons": ["Customer Changed Mind", "Damaged", "Wrong Product", "Wrong Size", "Delivery Issue", "Other"],
    "shipping_companies": ["Bosta", "Mylerz", "Aramex", "J&T Express", "In-house Courier", "Other"],
    "payment_status": ["Paid", "Partially Paid", "Unpaid"],
    "settlement_status": ["Pending", "Collected", "Partially Collected", "Failed", "Returned"],
    "adjustment_types": ["Damage", "Gift", "Adjustment", "Gift Return"],
}


class CompatRow:
    """sqlite3.Row-like mapping supporting both row[0] and row['column']."""
    def __init__(self, names, values):
        self._names = list(names)
        self._values = tuple(values)
        self._map = dict(zip(self._names, self._values))

    def __getitem__(self, key):
        return self._values[key] if isinstance(key, int) else self._map[key]

    def __iter__(self):
        return iter(self._names)

    def __len__(self):
        return len(self._names)

    def keys(self):
        return self._names


class CompatCursor:
    def __init__(self, cursor):
        self._cursor = cursor
        self._names = [d.name for d in cursor.description] if cursor.description else []
        self.lastrowid = None

    def fetchone(self):
        row = self._cursor.fetchone()
        return CompatRow(self._names, row) if row is not None else None

    def fetchall(self):
        return [CompatRow(self._names, row) for row in self._cursor.fetchall()]

    @property
    def rowcount(self):
        return self._cursor.rowcount


class CompatConnection:
    def __init__(self, raw):
        self.raw = raw

    @staticmethod
    def _sql(sql):
        return sql.replace("?", "%s")

    def execute(self, sql, params=()):
        cur = self.raw.cursor()
        cur.execute(self._sql(sql), tuple(params or ()))
        return CompatCursor(cur)

    def commit(self):
        self.raw.commit()

    def rollback(self):
        self.raw.rollback()

    def close(self):
        self.raw.close()


def get_conn():
    if not DATABASE_URL:
        raise RuntimeError(
            "SUPABASE_DB_URL is missing. Copy the Supabase PostgreSQL connection string into accessories_app/.env."
        )
    raw = psycopg.connect(DATABASE_URL, row_factory=tuple_row, connect_timeout=15)
    raw.execute("SET search_path TO abm, public")
    return CompatConnection(raw)


def init_db():
    """Validate connectivity; schema creation is intentionally handled by SQL migration."""
    conn = get_conn()
    try:
        row = conn.execute("SELECT current_database() AS db, to_regclass('abm.products') AS manager_view").fetchone()
        if not row["manager_view"]:
            raise RuntimeError("Supabase migration is missing. Run supabase/accessories-app-compat.sql in the JUWAIRIA project SQL Editor first.")
        return row["db"]
    finally:
        conn.close()


def get_list(list_name):
    conn = get_conn()
    try:
        rows = conn.execute(
            "SELECT value FROM settings_lists WHERE list_name=? ORDER BY id", (list_name,)
        ).fetchall()
        return [r["value"] for r in rows]
    finally:
        conn.close()


def backup_db(keep=30):
    """Create a local JSON snapshot of manager records and linked storefront records."""
    conn = get_conn()
    try:
        tables = {
            "products": "SELECT * FROM products ORDER BY id",
            "suppliers": "SELECT * FROM suppliers ORDER BY id",
            "purchases": "SELECT * FROM purchases ORDER BY id",
            "orders": "SELECT * FROM orders ORDER BY id",
            "order_items": "SELECT * FROM order_items ORDER BY id",
            "expenses": "SELECT * FROM expenses ORDER BY id",
            "returns": "SELECT * FROM returns ORDER BY id",
            "stock_adjustments": "SELECT * FROM stock_adjustments ORDER BY id",
            "capital": "SELECT * FROM capital ORDER BY id",
            "settings_lists": "SELECT * FROM settings_lists ORDER BY id",
        }
        payload = {"created_at": datetime.now().isoformat(), "tables": {}}
        for name, query in tables.items():
            payload["tables"][name] = [dict(row._map) for row in conn.execute(query).fetchall()]
    finally:
        conn.close()
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y-%m-%d_%H%M%S")
    dest = BACKUP_DIR / f"supabase_snapshot_{stamp}.json"
    dest.write_text(json.dumps(payload, ensure_ascii=False, indent=2, default=str), encoding="utf-8")
    files = sorted(BACKUP_DIR.glob("supabase_snapshot_*.json"))
    for old in files[:-keep]:
        try:
            old.unlink()
        except OSError:
            pass
    return str(dest)

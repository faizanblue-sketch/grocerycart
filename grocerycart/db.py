"""Postgres (Neon) access: connection pool, schema, ID generator and first-run seeding.

Configuration (first one found wins):
  * .streamlit/secrets.toml   ->  DATABASE_URL = "postgresql://..."
  * environment variable      ->  DATABASE_URL
Optional: APP_TIMEZONE (default Asia/Qatar).
"""
from __future__ import annotations

import contextlib
import os
from zoneinfo import ZoneInfo

import bcrypt
import streamlit as st
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool

import catalog_import
from icons import category_icon, guess_icon


def cfg(name: str, default=None):
    """Read a setting from Streamlit secrets, then from the environment."""
    try:
        if name in st.secrets:
            return st.secrets[name]
    except Exception:  # no secrets file at all
        pass
    return os.environ.get(name, default)


def app_tz() -> ZoneInfo:
    try:
        return ZoneInfo(str(cfg("APP_TIMEZONE", "Asia/Qatar")))
    except Exception:
        return ZoneInfo("UTC")


def dsn() -> str:
    url = cfg("DATABASE_URL")
    if not url:
        raise RuntimeError("DATABASE_URL is not set.")
    return str(url).strip()


@st.cache_resource(show_spinner=False)
def _pool(url: str) -> ConnectionPool:
    # Neon suspends idle compute and may sit behind PgBouncer, so: validate connections before use,
    # recycle them, and do not use server-side prepared statements.
    return ConnectionPool(
        url, min_size=1, max_size=6, max_idle=120, max_lifetime=1800, timeout=30,
        check=ConnectionPool.check_connection,
        kwargs={"row_factory": dict_row, "prepare_threshold": None, "connect_timeout": 15},
        open=True,
    )


@contextlib.contextmanager
def tx():
    """One transaction: commits when the block ends, rolls back if it raises."""
    with _pool(dsn()).connection() as conn:
        yield conn


def q(sql: str, params=(), *, conn=None) -> list[dict]:
    if conn is not None:
        return conn.execute(sql, params).fetchall()
    with tx() as c:
        return c.execute(sql, params).fetchall()


def q1(sql: str, params=(), *, conn=None) -> dict | None:
    rows = q(sql, params, conn=conn)
    return rows[0] if rows else None


def run(sql: str, params=(), *, conn=None) -> int:
    if conn is not None:
        return conn.execute(sql, params).rowcount
    with tx() as c:
        return c.execute(sql, params).rowcount


# ---------------------------------------------------------------- passwords
def hash_pw(password: str) -> str:
    return bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt(rounds=12)).decode("ascii")


def check_pw(password: str, hashed: str) -> bool:
    try:
        return bcrypt.checkpw(password.encode("utf-8"), hashed.encode("ascii"))
    except (ValueError, TypeError):
        return False


# ---------------------------------------------------------------- IDs
def next_seq(conn, table: str, col: str, prefix: str, width: int = 3) -> str:
    """Next sequential ID such as UID_003 or GC_001_ITEM_012. Serialised with an advisory lock so two
    people creating things at the same moment never get the same ID."""
    conn.execute("SELECT pg_advisory_xact_lock(hashtext(%s))", (f"{table}.{col}",))
    n = len(prefix)
    like = prefix.replace("\\", "\\\\").replace("_", "\\_").replace("%", "\\%") + "%"
    row = conn.execute(
        f"SELECT MAX(CAST(SUBSTRING({col} FROM %s) AS BIGINT)) AS m FROM {table} "
        f"WHERE {col} LIKE %s AND SUBSTRING({col} FROM %s) ~ '^[0-9]{{1,12}}$'",
        (n + 1, like, n + 1)).fetchone()
    return f"{prefix}{(row['m'] or 0) + 1:0{width}d}"


SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    uid TEXT PRIMARY KEY,
    username TEXT NOT NULL,
    display_name TEXT NOT NULL DEFAULT '',
    password_hash TEXT NOT NULL,
    is_admin BOOLEAN NOT NULL DEFAULT FALSE,
    is_active BOOLEAN NOT NULL DEFAULT TRUE,
    must_change_password BOOLEAN NOT NULL DEFAULT TRUE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    last_login TIMESTAMPTZ
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_users_username ON users (lower(username));

CREATE TABLE IF NOT EXISTS sessions (
    token_hash TEXT PRIMARY KEY,
    uid TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    expires_at TIMESTAMPTZ NOT NULL
);

CREATE TABLE IF NOT EXISTS grocerycategory (
    gc_id TEXT PRIMARY KEY,
    parent_id TEXT REFERENCES grocerycategory(gc_id) ON DELETE CASCADE,
    category_name TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS items (
    item_id TEXT PRIMARY KEY,
    gc_id TEXT NOT NULL REFERENCES grocerycategory(gc_id) ON DELETE CASCADE,
    item_name TEXT NOT NULL,
    icon TEXT NOT NULL DEFAULT '',
    image_data BYTEA,
    image_mime TEXT,
    image_ver INTEGER NOT NULL DEFAULT 0,
    created_by TEXT REFERENCES users(uid) ON DELETE SET NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_items_name ON items (gc_id, lower(item_name));

CREATE TABLE IF NOT EXISTS uom (
    uom_id TEXT PRIMARY KEY,
    unit_name TEXT NOT NULL,
    label TEXT NOT NULL DEFAULT ''
);
CREATE UNIQUE INDEX IF NOT EXISTS ux_uom_name ON uom (lower(unit_name));

CREATE TABLE IF NOT EXISTS item_uom (
    item_id TEXT NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    uom_id TEXT NOT NULL REFERENCES uom(uom_id) ON DELETE CASCADE,
    position INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY (item_id, uom_id)
);

CREATE TABLE IF NOT EXISTS cart (
    cart_id TEXT PRIMARY KEY,
    uid TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
    title TEXT NOT NULL DEFAULT '',
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    version INTEGER NOT NULL DEFAULT 1
);
CREATE INDEX IF NOT EXISTS ix_cart_uid ON cart(uid);

CREATE TABLE IF NOT EXISTS cart_members (
    cart_id TEXT NOT NULL REFERENCES cart(cart_id) ON DELETE CASCADE,
    uid TEXT NOT NULL REFERENCES users(uid) ON DELETE CASCADE,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (cart_id, uid)
);
CREATE INDEX IF NOT EXISTS ix_members_uid ON cart_members(uid);

CREATE TABLE IF NOT EXISTS cartitems (
    ci_id BIGSERIAL PRIMARY KEY,
    cart_id TEXT NOT NULL REFERENCES cart(cart_id) ON DELETE CASCADE,
    item_id TEXT NOT NULL REFERENCES items(item_id) ON DELETE CASCADE,
    uom_id TEXT NOT NULL REFERENCES uom(uom_id) ON DELETE RESTRICT,
    quantity NUMERIC(10,2) NOT NULL CHECK (quantity > 0),
    brand_name TEXT NOT NULL DEFAULT '',
    note TEXT NOT NULL DEFAULT '',
    is_bought BOOLEAN NOT NULL DEFAULT FALSE,
    bought_by TEXT REFERENCES users(uid) ON DELETE SET NULL,
    bought_at TIMESTAMPTZ,
    added_by TEXT REFERENCES users(uid) ON DELETE SET NULL,
    added_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (cart_id, item_id, uom_id, brand_name)
);
CREATE INDEX IF NOT EXISTS ix_cartitems_cart ON cartitems(cart_id);
CREATE INDEX IF NOT EXISTS ix_cartitems_item ON cartitems(item_id);

CREATE TABLE IF NOT EXISTS audit_log (
    id BIGSERIAL PRIMARY KEY,
    ts TIMESTAMPTZ NOT NULL DEFAULT now(),
    uid TEXT,
    username TEXT,
    action TEXT NOT NULL,
    detail TEXT NOT NULL DEFAULT ''
);
"""


# ---------------------------------------------------------------- catalog import (batched: few round trips)
def import_rows(conn, rows, created_by=None) -> dict:
    """Merge normalised catalog rows (see catalog_import). Existing items are left untouched.
    All inserts are batched so a remote Neon database is not hit once per item."""
    stats = {"items": 0, "skipped": 0, "categories": 0}
    mains, subs = {}, {}
    cat_max = 0
    for r in conn.execute("SELECT gc_id, parent_id, category_name FROM grocerycategory"):
        (subs.__setitem__((r["parent_id"], r["category_name"].lower()), r["gc_id"]) if r["parent_id"]
         else mains.__setitem__(r["category_name"].lower(), r["gc_id"]))
        tail = r["gc_id"][3:]
        cat_max = max(cat_max, int(tail) if tail.isdigit() else 0)
    order = conn.execute("SELECT COALESCE(MAX(sort_order), 0) AS m FROM grocerycategory").fetchone()["m"]

    uoms = {r["unit_name"].lower(): r["uom_id"] for r in conn.execute("SELECT uom_id, unit_name FROM uom")}
    uom_max = max([int(u[4:]) for u in uoms.values() if u[4:].isdigit()] or [0])
    labels = dict(catalog_import.UOMS)

    existing = {(r["gc_id"], r["item_name"].lower()) for r in conn.execute("SELECT gc_id, item_name FROM items")}
    item_max: dict[str, int] = {}
    for r in conn.execute("SELECT item_id, gc_id FROM items"):
        tail = r["item_id"][len(r["gc_id"]) + 6:]
        if tail.isdigit():
            item_max[r["gc_id"]] = max(item_max.get(r["gc_id"], 0), int(tail))

    new_cats, new_uoms, new_items, new_links = [], [], [], []
    for row in rows:
        mname, sname = row["main"], row["sub"]
        mid = mains.get(mname.lower())
        if not mid:
            cat_max += 1; order += 1
            mid = f"GC_{cat_max:03d}"
            new_cats.append((mid, None, mname, category_icon(mname), order))
            mains[mname.lower()] = mid
        sid = subs.get((mid, sname.lower()))
        if not sid:
            cat_max += 1; order += 1
            sid = f"GC_{cat_max:03d}"
            new_cats.append((sid, mid, sname, guess_icon(sname, sname, mname), order))
            subs[(mid, sname.lower())] = sid
        if (sid, row["name"].lower()) in existing:
            stats["skipped"] += 1
            continue
        existing.add((sid, row["name"].lower()))
        item_max[sid] = item_max.get(sid, 0) + 1
        item_id = f"{sid}_ITEM_{item_max[sid]:03d}"
        new_items.append((item_id, sid, row["name"], guess_icon(row["name"], sname, mname), created_by))
        for pos, unit in enumerate(dict.fromkeys(row["uoms"])):
            uid = uoms.get(unit.lower())
            if not uid:
                uom_max += 1
                uid = f"UOM_{uom_max:03d}"
                new_uoms.append((uid, unit, labels.get(unit, unit)))
                uoms[unit.lower()] = uid
            new_links.append((item_id, uid, pos))
        stats["items"] += 1

    with conn.cursor() as cur:
        # parents before children: main categories have parent_id None and are listed first per row
        cur.executemany("INSERT INTO grocerycategory (gc_id, parent_id, category_name, icon, sort_order) "
                        "VALUES (%s,%s,%s,%s,%s)", sorted(new_cats, key=lambda c: c[1] is not None))
        cur.executemany("INSERT INTO uom (uom_id, unit_name, label) VALUES (%s,%s,%s)", new_uoms)
        cur.executemany("INSERT INTO items (item_id, gc_id, item_name, icon, created_by) VALUES (%s,%s,%s,%s,%s)", new_items)
        cur.executemany("INSERT INTO item_uom (item_id, uom_id, position) VALUES (%s,%s,%s)", new_links)
    stats["categories"] = len(new_cats)
    return stats


def _seed(conn):
    if not conn.execute("SELECT 1 FROM uom LIMIT 1").fetchone():
        with conn.cursor() as cur:
            cur.executemany("INSERT INTO uom (uom_id, unit_name, label) VALUES (%s,%s,%s)",
                            [(f"UOM_{i:03d}", u, lab) for i, (u, lab) in enumerate(catalog_import.UOMS, 1)])
    if not conn.execute("SELECT 1 FROM grocerycategory LIMIT 1").fetchone():
        base = os.path.dirname(os.path.abspath(__file__))
        import_rows(conn, catalog_import.load_seed(base))
    if not conn.execute("SELECT 1 FROM users LIMIT 1").fetchone():
        for uid, name, disp, pw, admin in (("UID_001", "admin", "Administrator", "admin123", True),
                                           ("UID_002", "standard_user", "Standard User", "user123", False)):
            conn.execute("INSERT INTO users (uid, username, display_name, password_hash, is_admin, must_change_password) "
                         "VALUES (%s,%s,%s,%s,%s,TRUE)", (uid, name, disp, hash_pw(pw), admin))


@st.cache_resource(show_spinner="Preparing the database (first start only)…")
def init_db(url: str) -> bool:
    """Create tables and seed data. Safe to run on every start and from several sessions at once."""
    with _pool(url).connection() as conn:
        conn.execute("SELECT pg_advisory_xact_lock(hashtext('grocart_init'))")
        conn.execute(SCHEMA)
        _seed(conn)
    return True

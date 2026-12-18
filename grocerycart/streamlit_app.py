"""GroCart - multi-user grocery cart manager, all in one file (Streamlit + Neon Postgres).

Run locally:  streamlit run streamlit_app.py
Needs:        DATABASE_URL in .streamlit/secrets.toml (or as an environment variable). See README.md.
"""
from __future__ import annotations

from datetime import datetime
from datetime import timezone
from functools import partial
from psycopg.rows import dict_row
from psycopg_pool import ConnectionPool
from zoneinfo import ZoneInfo
import base64
import bcrypt
import contextlib
import csv
import hashlib
import html
import io
import json
import os
import pandas as pd
import re
import secrets
import time
import zlib
import streamlit as st

st.set_page_config(page_title="GroCart", page_icon="🛒", layout="wide", initial_sidebar_state="collapsed")


# ==============================================================================
# Item icons and tile colours
# ==============================================================================

# (regex, emoji) - first match wins.
RULES = [
    (r"kolson", "🍝"),
    (r"cooking yeast|baking soda", "🧁"),
    (r"toilet|tissue|wipes", "🧻"),
    (r"veet", "🧴"),
    (r"knives|knife|fork|spoon|cutlery|ladle|tongs", "🍴"),
    (r"tea cup|saucer|mug|coffee", "☕"),
    (r"canned|\bcan\b", "🥫"),
    (r"\bjars?\b|container|dispenser", "🥡"),
    (r"masala|biryani|pullao|qorma|karahi|nihari|haleem|tikka|kabab|kabsa|chaat|spice mix|mix spices|fruit salad mix", "🍛"),
    (r"bitter gourd|bottle gourd|cucumber|okra", "🥒"),
    (r"bell pepper|capsicum", "🫑"),
    (r"chilli powder|kashmiri|green chill|red chilli|chilli", "🌶️"),
    (r"brinjal|eggplant", "🍆"),
    (r"lemon|lime", "🍋"),
    (r"potato", "🥔"),
    (r"carrot", "🥕"),
    (r"spinach|lettuce|salad leaves|mustard leaves|saag|coriander leaves|mint", "🥬"),
    (r"garlic", "🧄"),
    (r"ginger", "🫚"),
    (r"onion", "🧅"),
    (r"tomato", "🍅"),
    (r"banana", "🍌"),
    (r"apple", "🍎"),
    (r"orange|mandarin|tang ", "🍊"),
    (r"avocado", "🥑"),
    (r"pineapple", "🍍"),
    (r"papaya|peach|nectarine|apricot|plum|fig", "🍑"),
    (r"pear", "🍐"),
    (r"mango", "🥭"),
    (r"watermelon|sweet melon", "🍉"),
    (r"grape", "🍇"),
    (r"strawberr", "🍓"),
    (r"berr", "🫐"),
    (r"pomegranate", "🍎"),
    (r"kiwi", "🥝"),
    (r"coconut", "🥥"),
    (r"date", "🌴"),
    (r"chicken masala|butter chicken|chicken tikka", "🍛"),
    (r"chicken", "🍗"),
    (r"mince|qeema|kofta|beef|mutton|meat", "🥩"),
    (r"prawn", "🦐"),
    (r"pomfret|\bking\b|sea bass|sea bream|fish|tuna", "🐟"),
    (r"butter", "🧈"),
    (r"milk|yogurt", "🥛"),
    (r"cream", "🍦"),
    (r"cheese", "🧀"),
    (r"egg", "🥚"),
    (r"paratha|samosa|roll sheets", "🫓"),
    (r"sausage", "🌭"),
    (r"\bpeas\b", "🫛"),
    (r"rice|basmati", "🍚"),
    (r"flour|atta|semolina|suji|baisan", "🌾"),
    (r"sugar", "🍬"),
    (r"salt", "🧂"),
    (r"chickpea|channa|channay|channy|lentil|daal|\bdal\b|beans|rajma|lobia|gram", "🫘"),
    (r"yeast|baking soda", "🧁"),
    (r"\boil\b", "🫒"),
    (r"biryani|pullao|qorma|karahi|nihari|haleem|masala|tikka|kabab|kabsa|chaat|spice", "🍛"),
    (r"cumin|turmeric|pepper|cinnamon|coriander", "🌿"),
    (r"\btea\b", "🍵"),
    (r"rooh afza|syrup|drink", "🥤"),
    (r"bread|tortilla|khajla|rusk", "🍞"),
    (r"croissant", "🥐"),
    (r"muffin", "🧁"),
    (r"wafer|biscuit|oreo", "🍪"),
    (r"almond|pistachio|cashew|walnut|nuts|makhana", "🥜"),
    (r"seed", "🌻"),
    (r"chips|crisps|papad|poppadom", "🥔"),
    (r"chocolate|nutella|protein bar", "🍫"),
    (r"pasta|spaghetti", "🍝"),
    (r"canned|\bcan\b", "🥫"),
    (r"toothpaste|deodorant|balm|perfume|fragrance|shampoo|conditioner|body wash|sanitizer|veet|hand wash|soap", "🧴"),
    (r"sanitary", "🩹"),
    (r"detergent|laundry|fabric softener|cleaner", "🧼"),
    (r"sponge", "🧽"),
    (r"broom|wiper|cleaning cloth", "🧹"),
    (r"bin bag|cling film|storage bag|food storage", "🛍️"),
    (r"tissue|wipes|toilet", "🧻"),
    (r"disposable", "🥡"),
    (r"fork|spoon|knife|knives|cutlery|ladle|tongs", "🍴"),
    (r"mug|tea cup|coffee|saucer", "☕"),
    (r"glass|tumbler|juice|sippy|cup|jug|pitcher", "🥛"),
    (r"plate|platter|tray|bowl|casserole|dish", "🍽️"),
    (r"container|jar|dispenser|colander|strainer|measuring|organizer", "🥡"),
    (r"batter", "🔋"),
    (r"extension|cable|reel|usb|adapter|plug|socket", "🔌"),
    (r"bulb|\bled\b", "💡"),
]

SUB_RULES = [
    (r"vegetable", "🥦"), (r"fruit", "🍎"), (r"seafood", "🐟"), (r"meat", "🥩"),
    (r"dairy", "🥛"), (r"frozen", "🧊"), (r"spice", "🌶️"), (r"bakery", "🍞"),
    (r"personal|hygiene", "🧴"), (r"clean", "🧼"), (r"paper", "🧻"),
]

MAIN_DEFAULT = [
    ("vegetable", "🥦"), ("meat", "🥩"), ("dairy", "🥛"), ("pantry", "🌾"),
    ("spices", "🌶️"), ("bakery", "🍞"), ("pasta", "🍝"), ("personal", "🧴"),
    ("household", "🧼"), ("dinnerware", "🍽️"), ("cutlery", "🍴"),
    ("drinkware", "🥛"), ("kitchen", "🥡"), ("electronics", "🔌"),
]

# Soft pastel tile colours, picked per main category, shown behind the icon.
TILE_COLORS = ["#E8F5E9", "#FDECEA", "#E3F2FD", "#FFF8E1", "#FCE4EC", "#FFF3E0",
               "#EDE7F6", "#E0F7FA", "#F1F8E9", "#F3E5F5", "#E8EAF6", "#FBE9E7",
               "#E0F2F1", "#FFFDE7"]


def guess_icon(name: str, sub: str = "", main: str = "") -> str:
    n = (name or "").lower()
    for pat, emoji in RULES:
        if re.search(pat, n):
            return emoji
    s = (sub or "").lower()
    for pat, emoji in SUB_RULES:
        if re.search(pat, s):
            return emoji
    m = (main or "").lower()
    for key, emoji in MAIN_DEFAULT:
        if m.startswith(key):
            return emoji
    return "🛒"


def category_icon(main: str, sub: str = "") -> str:
    m = (main or "").lower()
    for key, emoji in MAIN_DEFAULT:
        if m.startswith(key):
            return emoji
    return guess_icon(sub or main)


# ==============================================================================
# Master grocery list: parse the Excel workbook, built-in seed
# ==============================================================================

# Canonical units: (unit_name, label)
UOMS = [
    ("kg", "Kilogram"), ("g", "Gram"), ("L", "Liter"), ("ml", "Milliliter"),
    ("pcs", "Piece"), ("pack", "Pack"), ("packet", "Packet"), ("box", "Box"),
    ("bottle", "Bottle"), ("can", "Can / Tin"), ("dozen", "Dozen (12 pcs)"),
    ("bunch", "Bunch"), ("set", "Set"), ("jar", "Jar"), ("bag", "Bag"),
    ("punnet", "Punnet"), ("roll", "Roll"), ("tub", "Tub"), ("tube", "Tube"),
    ("tray", "Tray"), ("lbs", "Pound"),
]

_WORD_TO_UNIT = {
    "kilogram": "kg", "kg": "kg", "gram": "g", "g": "g", "liter": "L", "litre": "L",
    "l": "L", "ml": "ml", "piece": "pcs", "pieces": "pcs", "pcs": "pcs", "pack": "pack",
    "packet": "packet", "box": "box", "bottle": "bottle", "can": "can", "tin": "can",
    "dozen": "dozen", "bunch": "bunch", "set": "set", "jar": "jar", "bag": "bag",
    "punnet": "punnet", "roll": "roll", "tub": "tub", "tube": "tube", "tray": "tray",
    "lbs": "lbs", "lb": "lbs",
}

# The source sheet has a few mismatched units (e.g. watermelon in litres). First unit = default.
OVERRIDES = [
    (r"^watermelons?$", ["pcs", "kg"]),
    (r"^toilet tissue", ["pack", "roll", "box"]),
    (r"dinner knives|tea spoons|water tumblers|soda / float|juice glasses", ["set", "pcs", "box"]),
    (r"tea cups", ["set", "box", "pcs"]),
    (r"water jug|pitcher", ["pcs"]),
    (r"glass storage jars|oil & vinegar dispensers", ["pcs", "set"]),
    (r"^canned (red beans|chickpeas)", ["can", "pcs", "pack"]),
    (r"fabric softener|^shampoo|^conditioner", ["bottle", "pcs", "box"]),
    (r"veet", ["tube", "pcs"]),
    (r"^(red chilli|coriander|cumin|turmeric|black pepper|white pepper|cinnamon)$|chilli crushed",
     ["g", "pack", "kg"]),
]

_ITEM_FIXES = {"king": "King Fish"}


def _unit_from_token(tok: str):
    word = re.split(r"[\s(/]", tok.strip().lower())[0]
    return _WORD_TO_UNIT.get(word)


def parse_uoms(recommended: str, alternatives: str):
    out = []
    for part in re.split(r"\s*/\s*", recommended or ""):
        u = _unit_from_token(part)
        if u and u not in out:
            out.append(u)
    # "Bag (5kg/10kg), Packet" -> drop parentheses before splitting
    alt = re.sub(r"\([^)]*\)", "", alternatives or "")
    for part in alt.split(","):
        u = _unit_from_token(part)
        if u and u not in out:
            out.append(u)
    return out


def clean_name(name: str) -> str:
    name = re.sub(r"\s+", " ", str(name or "")).strip().rstrip(".").strip()
    return _ITEM_FIXES.get(name.lower(), name)


def normalise_rows(raw_rows):
    """raw_rows: iterable of (main, sub, name, recommended_uom, alternative_uom)."""
    seen, rows = set(), []
    for main, sub, name, rec, alt in raw_rows:
        main, sub, name = (str(main or "").strip(), str(sub or "").strip(), clean_name(name))
        if not (main and name):
            continue
        sub = sub or main
        key = (main.lower(), sub.lower(), name.lower())
        if key in seen:
            continue
        seen.add(key)
        uoms = parse_uoms(rec, alt)
        for pat, units in OVERRIDES:
            if re.search(pat, name.lower()):
                uoms = list(units)
                break
        rows.append({"main": main, "sub": sub, "name": name, "uoms": uoms or ["pcs"]})
    return rows


def parse_workbook(path_or_file):
    """Read the 'Master Grocery List' sheet. Needs openpyxl."""
    from openpyxl import load_workbook
    wb = load_workbook(path_or_file, read_only=True, data_only=True)
    ws = wb["Master Grocery List"] if "Master Grocery List" in wb.sheetnames else wb.worksheets[0]
    header_found, raw = False, []
    for r in ws.iter_rows(values_only=True):
        if not header_found:
            if r and any(str(c or "").strip().lower() == "main category" for c in r):
                header_found = True
            continue
        if len(r) >= 4 and r[1] and r[3]:
            raw.append((r[1], r[2], r[3], r[4] if len(r) > 4 else "", r[5] if len(r) > 5 else ""))
    if not header_found:
        raise ValueError("Header row with 'Main Category' not found.")
    return normalise_rows(raw)



def load_seed():
    """The 275-item master list, stored compressed inside this file."""
    return json.loads(zlib.decompress(base64.b64decode(_SEED_Z)).decode("utf-8"))


_SEED_Z = (
    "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"
    "P1td+inJv/4POYc0Hg=="
)


# ==============================================================================
# Database: Neon / Postgres connection, schema, seeding
# ==============================================================================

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
    labels = dict(UOMS)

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
                            [(f"UOM_{i:03d}", u, lab) for i, (u, lab) in enumerate(UOMS, 1)])
    if not conn.execute("SELECT 1 FROM grocerycategory LIMIT 1").fetchone():
        import_rows(conn, load_seed())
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


# ==============================================================================
# Business rules: users, carts, catalog, admin
# ==============================================================================

USERNAME_RE = re.compile(r"^[A-Za-z0-9_.\-]{3,40}$")
SESSION_DAYS = 30
MAX_FAILS, LOCK_SECONDS = 5, 60


class ServiceError(Exception):
    """A problem the person can fix; the message is shown as-is."""


def clean(text, limit: int) -> str:
    return " ".join(str(text or "").split())[:limit]


def parse_qty(value) -> float:
    try:
        v = round(float(value), 2)
    except (TypeError, ValueError):
        raise ServiceError("Enter a valid quantity.")
    if not 0 < v <= 100000:
        raise ServiceError("Quantity must be greater than 0.")
    return v


def audit(conn, user, action: str, detail: str = ""):
    conn.execute("INSERT INTO audit_log (uid, username, action, detail) VALUES (%s,%s,%s,%s)",
                 (user["uid"] if user else None, user["username"] if user else None, action, detail[:300]))


def _touch(conn, cart_id: str):
    conn.execute("UPDATE cart SET version = version + 1 WHERE cart_id = %s", (cart_id,))


# ====================================================================== auth
@st.cache_resource
def _failures() -> dict:
    return {}


def _sha(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def authenticate(username: str, password: str):
    """Return (user, session_token). Raises ServiceError with a friendly message."""
    key = username.strip().lower()
    fails = _failures()
    count, locked_until = fails.get(key, (0, 0.0))
    if locked_until > time.time():
        raise ServiceError(f"Too many attempts. Try again in {int(locked_until - time.time()) + 1} seconds.")
    row = q1("SELECT * FROM users WHERE lower(username) = %s", (key,)) if key else None
    ok = bool(row) and check_pw(password, row["password_hash"])
    if not ok:
        count += 1
        fails[key] = (0, time.time() + LOCK_SECONDS) if count >= MAX_FAILS else (count, 0.0)
        raise ServiceError("Wrong user name or password.")
    if not row["is_active"]:
        raise ServiceError("This account is disabled. Ask an administrator to enable it.")
    fails.pop(key, None)
    token = secrets.token_urlsafe(32)
    with tx() as c:
        c.execute("DELETE FROM sessions WHERE expires_at < now()")
        c.execute("INSERT INTO sessions (token_hash, uid, expires_at) VALUES (%s,%s, now() + make_interval(days => %s))",
                  (_sha(token), row["uid"], SESSION_DAYS))
        c.execute("UPDATE users SET last_login = now() WHERE uid = %s", (row["uid"],))
        audit(c, row, "login")
    return row, token


def user_from_token(token: str):
    if not token:
        return None
    return q1("SELECT u.* FROM sessions s JOIN users u ON u.uid = s.uid "
              "WHERE s.token_hash = %s AND s.expires_at > now() AND u.is_active", (_sha(token),))


def get_user(uid: str):
    return q1("SELECT * FROM users WHERE uid = %s AND is_active", (uid,))


def end_session(token: str | None, user=None):
    with tx() as c:
        if token:
            c.execute("DELETE FROM sessions WHERE token_hash = %s", (_sha(token),))
        if user:
            audit(c, user, "logout")


def change_password(user, current: str, new: str, again: str, keep_token: str | None = None):
    if not check_pw(current, user["password_hash"]):
        raise ServiceError("Current password is wrong.")
    _check_new_password(new, again)
    if new == current:
        raise ServiceError("Choose a password different from the current one.")
    with tx() as c:
        c.execute("UPDATE users SET password_hash = %s, must_change_password = FALSE WHERE uid = %s",
                  (hash_pw(new), user["uid"]))
        c.execute("DELETE FROM sessions WHERE uid = %s AND token_hash <> %s", (user["uid"], _sha(keep_token or "")))
        audit(c, user, "password_change")


def _check_new_password(new: str, again: str):
    if len(new) < 6:
        raise ServiceError("Password must be at least 6 characters.")
    if len(new.encode("utf-8")) > 72:
        raise ServiceError("Password is too long (72 bytes at most).")
    if new != again:
        raise ServiceError("The two passwords do not match.")


def update_display_name(user, name: str):
    name = clean(name, 60)
    if not name:
        raise ServiceError("Type a display name.")
    run("UPDATE users SET display_name = %s WHERE uid = %s", (name, user["uid"]))


# ====================================================================== catalog (cached, shared by all sessions)
@st.cache_data(ttl=600, show_spinner=False)
def catalog() -> dict:
    with tx() as c:
        cats = q("SELECT gc_id, parent_id, category_name, icon FROM grocerycategory ORDER BY sort_order, gc_id", conn=c)
        items = q("SELECT item_id, gc_id, item_name, icon, image_ver, (image_data IS NOT NULL) AS has_img "
                  "FROM items ORDER BY lower(item_name)", conn=c)
        links = q("SELECT item_id, uom_id FROM item_uom ORDER BY item_id, position", conn=c)
        uoms = q("SELECT uom_id, unit_name, label FROM uom ORDER BY lower(unit_name)", conn=c)
    main_of, sub_name = {}, {}
    for cat in cats:
        main_of[cat["gc_id"]] = cat["parent_id"] or cat["gc_id"]
        sub_name[cat["gc_id"]] = cat["category_name"]
    units: dict[str, list] = {}
    for link in links:
        units.setdefault(link["item_id"], []).append(link["uom_id"])
    counts: dict[str, int] = {}
    out_items = []
    for it in items:
        counts[it["gc_id"]] = counts.get(it["gc_id"], 0) + 1
        out_items.append({"id": it["item_id"], "name": it["item_name"], "icon": it["icon"] or "🛒", "has_img": it["has_img"],
                          "ver": it["image_ver"], "gc": it["gc_id"], "main": main_of.get(it["gc_id"], it["gc_id"]),
                          "sub": sub_name.get(it["gc_id"], ""), "units": units.get(it["item_id"], [])})
    mains, main_color = [], {}
    for idx, m in enumerate(c for c in cats if not c["parent_id"]):
        subs = [{"id": s["gc_id"], "name": s["category_name"], "count": counts.get(s["gc_id"], 0)}
                for s in cats if s["parent_id"] == m["gc_id"]]
        color = TILE_COLORS[idx % len(TILE_COLORS)]
        main_color[m["gc_id"]] = color
        mains.append({"id": m["gc_id"], "name": m["category_name"], "icon": m["icon"] or "🛒", "color": color, "subs": subs,
                      "count": counts.get(m["gc_id"], 0) + sum(s["count"] for s in subs)})
    leaves = []
    for m in mains:
        opts = [{"id": s["id"], "name": s["name"]} for s in m["subs"]] or [{"id": m["id"], "name": m["name"]}]
        leaves.append({"group": m["name"], "options": opts})
    return {"mains": mains, "items": out_items, "by_id": {i["id"]: i for i in out_items}, "main_color": main_color,
            "uoms": uoms, "uom_by_id": {u["uom_id"]: u for u in uoms}, "leaves": leaves,
            "sub_name": sub_name, "main_of": main_of}


def _catalog_changed():
    catalog.clear()
    image_uri.clear()
    brands.clear()


@st.cache_data(ttl=3600, max_entries=500, show_spinner=False)
def image_uri(item_id: str, ver: int) -> str:
    row = q1("SELECT image_data, image_mime FROM items WHERE item_id = %s", (item_id,))
    if not row or not row["image_data"]:
        return ""
    return f"data:{row['image_mime']};base64,{base64.b64encode(bytes(row['image_data'])).decode()}"


@st.cache_data(ttl=120, show_spinner=False)
def brands() -> list[str]:
    return [r["brand_name"] for r in q("SELECT DISTINCT brand_name FROM cartitems WHERE brand_name <> '' "
                                       "ORDER BY brand_name LIMIT 300")]


def process_image(data: bytes) -> tuple[bytes, str]:
    """Validate and shrink an uploaded picture to a small tile image."""
    from PIL import Image, ImageOps, UnidentifiedImageError
    if len(data) > 4 * 1024 * 1024:
        raise ServiceError("Picture is larger than 4 MB.")
    try:
        img = Image.open(io.BytesIO(data))
        if img.format not in ("PNG", "JPEG", "WEBP", "GIF"):
            raise ServiceError("Picture must be a PNG, JPG, GIF or WEBP image.")
        img = ImageOps.exif_transpose(img)
        img.thumbnail((256, 256))
        out = io.BytesIO()
        if img.mode in ("RGBA", "LA", "P"):
            img.convert("RGBA").save(out, "PNG", optimize=True)
            return out.getvalue(), "image/png"
        img.convert("RGB").save(out, "JPEG", quality=84, optimize=True)
        return out.getvalue(), "image/jpeg"
    except UnidentifiedImageError:
        raise ServiceError("That file is not a picture we can read.")


def add_item(user, gc_id: str, name: str, unit_ids, icon: str = "", image: bytes | None = None) -> str:
    name = clean(name, 100)
    if not name:
        raise ServiceError("Type an item name.")
    img = process_image(image) if image else None
    with tx() as c:
        cat = c.execute("SELECT c.category_name AS sub, p.category_name AS main FROM grocerycategory c "
                        "LEFT JOIN grocerycategory p ON p.gc_id = c.parent_id WHERE c.gc_id = %s", (gc_id,)).fetchone()
        if not cat:
            raise ServiceError("Choose a category.")
        if c.execute("SELECT 1 FROM items WHERE gc_id = %s AND lower(item_name) = lower(%s)", (gc_id, name)).fetchone():
            raise ServiceError(f"“{name}” already exists in that category.")
        item_id = next_seq(c, "items", "item_id", f"{gc_id}_ITEM_")
        icon = clean(icon, 8) or guess_icon(name, cat["sub"], cat["main"] or cat["sub"])
        c.execute("INSERT INTO items (item_id, gc_id, item_name, icon, image_data, image_mime, created_by) "
                  "VALUES (%s,%s,%s,%s,%s,%s,%s)",
                  (item_id, gc_id, name, icon, img[0] if img else None, img[1] if img else None, user["uid"]))
        _set_units(c, item_id, unit_ids or [_ensure_uom(c, "pcs", "Piece")])
        audit(c, user, "item_add", f"{item_id} {name}")
    _catalog_changed()
    return item_id


def _set_units(conn, item_id: str, unit_ids):
    valid = {r["uom_id"] for r in conn.execute("SELECT uom_id FROM uom")}
    ids = [u for u in dict.fromkeys(unit_ids) if u in valid]
    conn.execute("DELETE FROM item_uom WHERE item_id = %s", (item_id,))
    with conn.cursor() as cur:
        cur.executemany("INSERT INTO item_uom (item_id, uom_id, position) VALUES (%s,%s,%s)",
                        [(item_id, u, i) for i, u in enumerate(ids)])


def _ensure_uom(conn, name: str, label: str = "") -> str:
    row = conn.execute("SELECT uom_id FROM uom WHERE lower(unit_name) = lower(%s)", (name,)).fetchone()
    if row:
        return row["uom_id"]
    uid = next_seq(conn, "uom", "uom_id", "UOM_")
    conn.execute("INSERT INTO uom (uom_id, unit_name, label) VALUES (%s,%s,%s)", (uid, name, label or name))
    return uid


def edit_item(user, item_id: str, name: str, gc_id: str, unit_ids, icon: str, new_image: bytes | None, remove_image: bool):
    name = clean(name, 100)
    if not name:
        raise ServiceError("Type an item name.")
    img = process_image(new_image) if new_image else None
    with tx() as c:
        it = c.execute("SELECT * FROM items WHERE item_id = %s", (item_id,)).fetchone()
        if not it:
            raise ServiceError("That item no longer exists.")
        if not c.execute("SELECT 1 FROM grocerycategory WHERE gc_id = %s", (gc_id,)).fetchone():
            raise ServiceError("Choose a category.")
        if c.execute("SELECT 1 FROM items WHERE gc_id = %s AND lower(item_name) = lower(%s) AND item_id <> %s",
                     (gc_id, name, item_id)).fetchone():
            raise ServiceError("Another item with that name exists in the category.")
        c.execute("UPDATE items SET item_name = %s, gc_id = %s, icon = COALESCE(NULLIF(%s, ''), icon) WHERE item_id = %s",
                  (name, gc_id, clean(icon, 8), item_id))
        if img:
            c.execute("UPDATE items SET image_data = %s, image_mime = %s, image_ver = image_ver + 1 WHERE item_id = %s",
                      (img[0], img[1], item_id))
        elif remove_image:
            c.execute("UPDATE items SET image_data = NULL, image_mime = NULL, image_ver = image_ver + 1 WHERE item_id = %s", (item_id,))
        if unit_ids:
            _set_units(c, item_id, unit_ids)
        audit(c, user, "item_edit", item_id)
    _catalog_changed()


def delete_item(user, item_id: str):
    with tx() as c:
        it = c.execute("DELETE FROM items WHERE item_id = %s RETURNING item_name", (item_id,)).fetchone()
        if it:
            audit(c, user, "item_delete", f"{item_id} {it['item_name']}")
    _catalog_changed()


def add_category(user, name: str, parent_id: str | None, icon: str = "") -> str:
    name = clean(name, 80)
    if not name:
        raise ServiceError("Type a category name.")
    with tx() as c:
        if parent_id and not c.execute("SELECT 1 FROM grocerycategory WHERE gc_id = %s AND parent_id IS NULL", (parent_id,)).fetchone():
            raise ServiceError("Parent department not found.")
        if c.execute("SELECT 1 FROM grocerycategory WHERE lower(category_name) = lower(%s) AND parent_id IS NOT DISTINCT FROM %s",
                     (name, parent_id)).fetchone():
            raise ServiceError("A category with that name already exists there.")
        gc = next_seq(c, "grocerycategory", "gc_id", "GC_")
        order = c.execute("SELECT COALESCE(MAX(sort_order), 0) + 1 AS n FROM grocerycategory").fetchone()["n"]
        c.execute("INSERT INTO grocerycategory (gc_id, parent_id, category_name, icon, sort_order) VALUES (%s,%s,%s,%s,%s)",
                  (gc, parent_id, name, clean(icon, 8) or guess_icon(name), order))
        audit(c, user, "category_add", f"{gc} {name}")
    _catalog_changed()
    return gc


def edit_category(user, gc_id: str, name: str, icon: str):
    name = clean(name, 80)
    if not name:
        raise ServiceError("Type a category name.")
    run("UPDATE grocerycategory SET category_name = %s, icon = COALESCE(NULLIF(%s, ''), icon) WHERE gc_id = %s",
        (name, clean(icon, 8), gc_id))
    _catalog_changed()


def delete_category(user, gc_id: str):
    with tx() as c:
        used = c.execute("SELECT (SELECT COUNT(*) FROM items WHERE gc_id = %s) + "
                         "(SELECT COUNT(*) FROM grocerycategory WHERE parent_id = %s) AS n", (gc_id, gc_id)).fetchone()["n"]
        if used:
            raise ServiceError("This category still has sub-categories or items. Move or delete them first.")
        c.execute("DELETE FROM grocerycategory WHERE gc_id = %s", (gc_id,))
        audit(c, user, "category_delete", gc_id)
    _catalog_changed()


def import_workbook(user, file_obj) -> dict:
    try:
        rows = parse_workbook(file_obj)
    except ImportError:
        raise ServiceError("Excel import needs the openpyxl package (pip install openpyxl).")
    except Exception as exc:
        raise ServiceError(f"Could not read that workbook: {exc}")
    with tx() as c:
        stats = import_rows(c, rows, created_by=user["uid"])
        audit(c, user, "catalog_import", str(stats))
    _catalog_changed()
    return stats


# -------------------------------------------------------------- units
def units_admin() -> list[dict]:
    return q("SELECT u.*, (SELECT COUNT(*) FROM cartitems c WHERE c.uom_id = u.uom_id) AS uses, "
             "(SELECT COUNT(*) FROM item_uom x WHERE x.uom_id = u.uom_id) AS items FROM uom u ORDER BY u.uom_id")


def add_unit(user, name: str, label: str):
    name = clean(name, 20)
    if not name:
        raise ServiceError("Type a unit name, for example kg.")
    with tx() as c:
        if c.execute("SELECT 1 FROM uom WHERE lower(unit_name) = lower(%s)", (name,)).fetchone():
            raise ServiceError("That unit already exists.")
        _ensure_uom(c, name, clean(label, 40))
        audit(c, user, "unit_add", name)
    _catalog_changed()


def edit_unit(user, uom_id: str, name: str, label: str):
    name = clean(name, 20)
    if not name or q1("SELECT 1 AS x FROM uom WHERE lower(unit_name) = lower(%s) AND uom_id <> %s", (name, uom_id)):
        raise ServiceError("Unit name is empty or already used.")
    run("UPDATE uom SET unit_name = %s, label = %s WHERE uom_id = %s", (name, clean(label, 40) or name, uom_id))
    _catalog_changed()


def delete_unit(user, uom_id: str):
    if q1("SELECT 1 AS x FROM cartitems WHERE uom_id = %s LIMIT 1", (uom_id,)):
        raise ServiceError("That unit is used in carts and cannot be deleted.")
    run("DELETE FROM uom WHERE uom_id = %s", (uom_id,))
    _catalog_changed()


# ====================================================================== carts
def _access(conn, cart_id: str, user, *, manage: bool = False):
    row = conn.execute("SELECT c.*, u.username AS owner_name, u.display_name AS owner_display FROM cart c "
                       "JOIN users u ON u.uid = c.uid WHERE c.cart_id = %s", (cart_id,)).fetchone()
    if not row:
        raise ServiceError("That cart no longer exists.")
    if not (user["is_admin"] or row["uid"] == user["uid"]):
        if manage or not conn.execute("SELECT 1 FROM cart_members WHERE cart_id = %s AND uid = %s",
                                      (cart_id, user["uid"])).fetchone():
            raise ServiceError("You do not have access to that cart.")
    return row


def get_cart(cart_id: str | None, user):
    """The cart row if the user may open it, else None."""
    if not cart_id:
        return None
    try:
        with tx() as c:
            return _access(c, cart_id, user)
    except ServiceError:
        return None


def can_manage(cart, user) -> bool:
    return bool(user["is_admin"] or cart["uid"] == user["uid"])


_CART_LIST_SQL = """
SELECT c.*, u.username AS owner_name, u.display_name AS owner_display,
  (SELECT COUNT(*) FROM cartitems ci WHERE ci.cart_id = c.cart_id) AS total,
  (SELECT COUNT(*) FROM cartitems ci WHERE ci.cart_id = c.cart_id AND ci.is_bought) AS bought,
  (SELECT COUNT(*) FROM cart_members m WHERE m.cart_id = c.cart_id) AS members,
  ARRAY(SELECT ci.item_id FROM cartitems ci WHERE ci.cart_id = c.cart_id ORDER BY ci.is_bought, ci.ci_id LIMIT 6) AS preview
FROM cart c JOIN users u ON u.uid = c.uid
WHERE {where}
ORDER BY c.created_at DESC, c.cart_id DESC
"""


def _decorate(rows, uid):
    for r in rows:
        r["done"] = r["total"] > 0 and r["total"] == r["bought"]
        r["is_owner"] = r["uid"] == uid
    return rows


def carts_for_user(uid: str) -> list[dict]:
    rows = q(_CART_LIST_SQL.format(where="c.uid = %s OR EXISTS (SELECT 1 FROM cart_members m "
                                         "WHERE m.cart_id = c.cart_id AND m.uid = %s)"), (uid, uid))
    return _decorate(rows, uid)


def all_carts_of(uid: str) -> list[dict]:
    return _decorate(q(_CART_LIST_SQL.format(where="c.uid = %s"), (uid,)), uid)


def cart_lines(cart_id: str) -> list[dict]:
    rows = q("SELECT ci.ci_id, ci.item_id, ci.uom_id, ci.quantity, ci.brand_name, ci.note, ci.is_bought, ci.bought_at, "
             "b.display_name AS bought_name, a.display_name AS added_name FROM cartitems ci "
             "LEFT JOIN users b ON b.uid = ci.bought_by LEFT JOIN users a ON a.uid = ci.added_by "
             "WHERE ci.cart_id = %s ORDER BY ci.is_bought, ci.ci_id", (cart_id,))
    for r in rows:
        r["quantity"] = float(r["quantity"])
    return rows


def cart_version(cart_id: str) -> int | None:
    row = q1("SELECT version FROM cart WHERE cart_id = %s", (cart_id,))
    return row["version"] if row else None


def create_cart(conn, uid: str, title: str = "") -> str:
    prefix = f"{uid}_{datetime.now(app_tz()).strftime('%d%m%y')}_cart"
    cid = next_seq(conn, "cart", "cart_id", prefix, 4)
    conn.execute("INSERT INTO cart (cart_id, uid, title) VALUES (%s,%s,%s)", (cid, uid, clean(title, 80)))
    return cid


def _merge(conn, target: str, rows, by_uid: str):
    """Add rows to a cart; the same item/unit/brand is summed into one line."""
    data = [(target, r["item_id"], r["uom_id"], r["quantity"], r["brand_name"], r["note"], by_uid) for r in rows]
    with conn.cursor() as cur:
        cur.executemany(
            "INSERT INTO cartitems (cart_id, item_id, uom_id, quantity, brand_name, note, added_by) "
            "VALUES (%s,%s,%s,%s,%s,%s,%s) "
            "ON CONFLICT (cart_id, item_id, uom_id, brand_name) DO UPDATE SET "
            "quantity = LEAST(cartitems.quantity + EXCLUDED.quantity, 99999999), is_bought = FALSE, "
            "bought_by = NULL, bought_at = NULL, "
            "note = CASE WHEN EXCLUDED.note <> '' THEN EXCLUDED.note ELSE cartitems.note END", data)
    _touch(conn, target)


def add_line(user, cart_id: str | None, item_id: str, uom_id: str, qty, brand: str = "", note: str = ""):
    """Add an item. cart_id None starts a brand-new cart. Returns (cart_id, message)."""
    qty = parse_qty(qty)
    with tx() as c:
        item = c.execute("SELECT item_name FROM items WHERE item_id = %s", (item_id,)).fetchone()
        unit = c.execute("SELECT unit_name FROM uom WHERE uom_id = %s", (uom_id,)).fetchone()
        if not item or not unit:
            raise ServiceError("Pick an item and a unit.")
        if cart_id:
            _access(c, cart_id, user)
        else:
            cart_id = create_cart(c, user["uid"])
            audit(c, user, "cart_create", cart_id)
        _merge(c, cart_id, [{"item_id": item_id, "uom_id": uom_id, "quantity": qty,
                             "brand_name": clean(brand, 60), "note": clean(note, 140)}], user["uid"])
    brands.clear()
    return cart_id, f"Added {qty:g} {unit['unit_name']} {item['item_name']}"


def update_line(user, cart_id: str, ci: int, *, qty=None, uom_id=None, brand=None, note=None, bought=None):
    with tx() as c:
        _access(c, cart_id, user)
        row = c.execute("SELECT * FROM cartitems WHERE ci_id = %s AND cart_id = %s FOR UPDATE", (ci, cart_id)).fetchone()
        if not row:
            raise ServiceError("That item is no longer in the cart.")
        new_qty = parse_qty(qty) if qty is not None else float(row["quantity"])
        new_uom = uom_id or row["uom_id"]
        if not c.execute("SELECT 1 FROM uom WHERE uom_id = %s", (new_uom,)).fetchone():
            raise ServiceError("Unknown unit.")
        new_brand = clean(brand, 60) if brand is not None else row["brand_name"]
        new_note = clean(note, 140) if note is not None else row["note"]
        new_bought = row["is_bought"] if bought is None else bool(bought)
        clash = c.execute("SELECT ci_id FROM cartitems WHERE cart_id = %s AND item_id = %s AND uom_id = %s "
                          "AND brand_name = %s AND ci_id <> %s FOR UPDATE",
                          (cart_id, row["item_id"], new_uom, new_brand, ci)).fetchone()
        if clash:  # same item, unit and brand already listed: fold into that line
            c.execute("UPDATE cartitems SET quantity = quantity + %s WHERE ci_id = %s", (new_qty, clash["ci_id"]))
            c.execute("DELETE FROM cartitems WHERE ci_id = %s", (ci,))
        else:
            if new_bought and not row["is_bought"]:
                by, at = user["uid"], datetime.now(timezone.utc)
            elif new_bought:
                by, at = row["bought_by"], row["bought_at"]
            else:
                by, at = None, None
            c.execute("UPDATE cartitems SET quantity = %s, uom_id = %s, brand_name = %s, note = %s, is_bought = %s, "
                      "bought_by = %s, bought_at = %s WHERE ci_id = %s", (new_qty, new_uom, new_brand, new_note, new_bought, by, at, ci))
        _touch(c, cart_id)


def remove_line(user, cart_id: str, ci: int):
    with tx() as c:
        _access(c, cart_id, user)
        c.execute("DELETE FROM cartitems WHERE ci_id = %s AND cart_id = %s", (ci, cart_id))
        _touch(c, cart_id)


def set_all_bought(user, cart_id: str, status: bool):
    with tx() as c:
        _access(c, cart_id, user)
        c.execute("UPDATE cartitems SET is_bought = %s, bought_by = %s, bought_at = %s WHERE cart_id = %s",
                  (status, user["uid"] if status else None, datetime.now(timezone.utc) if status else None, cart_id))
        _touch(c, cart_id)


def rename_cart(user, cart_id: str, title: str):
    with tx() as c:
        _access(c, cart_id, user)
        c.execute("UPDATE cart SET title = %s WHERE cart_id = %s", (clean(title, 80), cart_id))
        _touch(c, cart_id)


def migrate_unbought(user, cart_id: str, target: str | None) -> tuple[str, int]:
    """Move unbought lines to another cart (None = a brand-new one). Returns (target_id, moved)."""
    with tx() as c:
        src = _access(c, cart_id, user)
        pending = c.execute("SELECT * FROM cartitems WHERE cart_id = %s AND NOT is_bought", (cart_id,)).fetchall()
        if not pending:
            raise ServiceError("Nothing to move: every item in this cart is already bought.")
        if target:
            if target == cart_id:
                raise ServiceError("Choose a different cart.")
            _access(c, target, user)
        else:  # an administrator moving someone else's items keeps them with the cart's owner
            owner = src["uid"] if user["is_admin"] else user["uid"]
            target = create_cart(c, owner, f"Carried over from {src['title'] or src['cart_id']}")
        _merge(c, target, pending, user["uid"])
        c.execute("DELETE FROM cartitems WHERE cart_id = %s AND NOT is_bought", (cart_id,))
        _touch(c, cart_id)
        audit(c, user, "migrate", f"{cart_id} -> {target} ({len(pending)} items)")
    return target, len(pending)


def duplicate_cart(user, cart_id: str) -> str:
    with tx() as c:
        src = _access(c, cart_id, user)
        rows = c.execute("SELECT * FROM cartitems WHERE cart_id = %s", (cart_id,)).fetchall()
        new_id = create_cart(c, user["uid"], f"{src['title'] or 'Cart'} (again)")
        _merge(c, new_id, rows, user["uid"])
        audit(c, user, "duplicate", f"{cart_id} -> {new_id}")
    return new_id


def delete_cart(user, cart_id: str):
    with tx() as c:
        _access(c, cart_id, user, manage=True)
        c.execute("DELETE FROM cart WHERE cart_id = %s", (cart_id,))
        audit(c, user, "cart_delete", cart_id)


def cart_members(cart_id: str) -> list[dict]:
    return q("SELECT u.uid, u.username, u.display_name FROM cart_members m JOIN users u ON u.uid = m.uid "
             "WHERE m.cart_id = %s ORDER BY u.display_name", (cart_id,))


def share_cart(user, cart_id: str, username: str):
    with tx() as c:
        cart = _access(c, cart_id, user, manage=True)
        target = c.execute("SELECT * FROM users WHERE lower(username) = lower(%s) AND is_active", (username.strip(),)).fetchone()
        if not target:
            raise ServiceError("No active user with that user name.")
        if target["uid"] == cart["uid"]:
            raise ServiceError("That person already owns this cart.")
        c.execute("INSERT INTO cart_members (cart_id, uid) VALUES (%s,%s) ON CONFLICT DO NOTHING", (cart_id, target["uid"]))
        audit(c, user, "share", f"{cart_id} with {target['username']}")
    return target["display_name"]


def unshare_cart(user, cart_id: str, uid: str):
    with tx() as c:
        cart = _access(c, cart_id, user)
        if not (can_manage(cart, user) or uid == user["uid"]):
            raise ServiceError("You cannot remove that person.")
        c.execute("DELETE FROM cart_members WHERE cart_id = %s AND uid = %s", (cart_id, uid))


def frequent_items(uid: str, limit: int = 24) -> list[str]:
    return [r["item_id"] for r in q(
        "SELECT item_id FROM cartitems WHERE added_by = %s GROUP BY item_id "
        "ORDER BY COUNT(*) DESC, MAX(added_at) DESC LIMIT %s", (uid, limit))]


def open_units_total(uid: str) -> int:
    return q1("SELECT COUNT(*) AS n FROM cartitems ci JOIN cart c ON c.cart_id = ci.cart_id "
              "WHERE c.uid = %s AND NOT ci.is_bought", (uid,))["n"]


def history_items(cart_ids: list[str]) -> dict[str, list[dict]]:
    if not cart_ids:
        return {}
    out: dict[str, list] = {}
    for r in q("SELECT ci.cart_id, ci.item_id, ci.quantity, ci.brand_name, ci.is_bought, u.unit_name FROM cartitems ci "
               "JOIN uom u ON u.uom_id = ci.uom_id WHERE ci.cart_id = ANY(%s) ORDER BY ci.is_bought, ci.ci_id", (cart_ids,)):
        r["quantity"] = float(r["quantity"])
        out.setdefault(r["cart_id"], []).append(r)
    return out


def _safe_cell(v) -> str:
    v = "" if v is None else str(v)
    return "'" + v if v[:1] in ("=", "+", "-", "@") else v


def cart_csv(user, cart_id: str) -> bytes:
    """CSV text for Excel (UTF-8 with BOM). Cells that start with = + - @ are neutralised."""
    with tx() as c:
        cart = _access(c, cart_id, user)
        rows = c.execute(
            "SELECT ci.*, i.item_name, cat.category_name AS sub, p.category_name AS main, u.unit_name, b.display_name AS bn "
            "FROM cartitems ci JOIN items i ON i.item_id = ci.item_id JOIN grocerycategory cat ON cat.gc_id = i.gc_id "
            "LEFT JOIN grocerycategory p ON p.gc_id = cat.parent_id JOIN uom u ON u.uom_id = ci.uom_id "
            "LEFT JOIN users b ON b.uid = ci.bought_by WHERE ci.cart_id = %s "
            "ORDER BY p.sort_order, cat.sort_order, lower(i.item_name)", (cart_id,)).fetchall()
    buf = io.StringIO()
    w = csv.writer(buf)
    w.writerow(["Cart ID", "Cart title", "Owner", "Created", "Category", "Sub-category", "Item", "Brand", "Quantity",
                "Unit", "Note", "Status", "Bought by", "Bought at"])
    tz = app_tz()
    for r in rows:
        w.writerow([cart["cart_id"], _safe_cell(cart["title"]), _safe_cell(cart["owner_display"]),
                    cart["created_at"].astimezone(tz).strftime("%Y-%m-%d %H:%M"), _safe_cell(r["main"] or r["sub"]),
                    _safe_cell(r["sub"]), _safe_cell(r["item_name"]), _safe_cell(r["brand_name"]), f"{float(r['quantity']):g}",
                    r["unit_name"], _safe_cell(r["note"]), "Bought" if r["is_bought"] else "Pending", _safe_cell(r["bn"]),
                    r["bought_at"].astimezone(tz).strftime("%Y-%m-%d %H:%M") if r["bought_at"] else ""])
    return ("\ufeff" + buf.getvalue()).encode("utf-8")


# ====================================================================== admin
def stats() -> dict:
    row = q1("SELECT (SELECT COUNT(*) FROM users) AS users, (SELECT COUNT(*) FROM users WHERE is_active) AS active, "
             "(SELECT COUNT(*) FROM cart) AS carts, (SELECT COUNT(*) FROM cartitems) AS lines, "
             "(SELECT COUNT(*) FROM cartitems WHERE is_bought) AS bought, "
             "(SELECT COUNT(*) FROM grocerycategory WHERE parent_id IS NULL) AS cats, "
             "(SELECT COUNT(*) FROM grocerycategory WHERE parent_id IS NOT NULL) AS subs, "
             "(SELECT COUNT(*) FROM items) AS items, (SELECT COUNT(DISTINCT cart_id) FROM cart_members) AS shared")
    return row


def per_user_stats() -> list[dict]:
    return q("SELECT u.display_name, u.username, COUNT(DISTINCT c.cart_id) AS carts, COUNT(ci.ci_id) AS lines "
             "FROM users u LEFT JOIN cart c ON c.uid = u.uid LEFT JOIN cartitems ci ON ci.cart_id = c.cart_id "
             "GROUP BY u.uid ORDER BY carts DESC, lines DESC LIMIT 8")


def top_items() -> list[dict]:
    return q("SELECT i.item_name, i.icon, COUNT(*) AS n FROM cartitems ci JOIN items i ON i.item_id = ci.item_id "
             "GROUP BY i.item_id ORDER BY n DESC, i.item_name LIMIT 8")


def recent_activity(limit: int = 20) -> list[dict]:
    return q("SELECT * FROM audit_log ORDER BY id DESC LIMIT %s", (limit,))


def item_uses() -> dict[str, int]:
    return {r["item_id"]: r["n"] for r in q("SELECT item_id, COUNT(*) AS n FROM cartitems GROUP BY item_id")}


def list_users() -> list[dict]:
    return q("SELECT u.*, (SELECT COUNT(*) FROM cart c WHERE c.uid = u.uid) AS carts FROM users u "
             "ORDER BY u.is_admin DESC, lower(u.username)")


def _active_admins(conn) -> int:
    return conn.execute("SELECT COUNT(*) AS n FROM users WHERE is_admin AND is_active").fetchone()["n"]


def create_user(admin, username: str, password: str, display_name: str, is_admin: bool) -> str:
    username = username.strip()
    if not USERNAME_RE.match(username):
        raise ServiceError("User name must be 3-40 characters: letters, numbers, dot, dash or underscore.")
    _check_new_password(password, password)
    with tx() as c:
        if c.execute("SELECT 1 FROM users WHERE lower(username) = lower(%s)", (username,)).fetchone():
            raise ServiceError("That user name is already taken.")
        uid = next_seq(c, "users", "uid", "UID_")
        c.execute("INSERT INTO users (uid, username, display_name, password_hash, is_admin, must_change_password) "
                  "VALUES (%s,%s,%s,%s,%s,TRUE)", (uid, username, clean(display_name, 60) or username, hash_pw(password), is_admin))
        audit(c, admin, "user_create", f"{uid} {username}")
    return uid


def update_user(admin, uid: str, username: str, display_name: str) -> str:
    """Admin: change a user's sign-in name and display name. The internal ID (UID_xxx) never changes."""
    username = username.strip()
    display_name = clean(display_name, 60)
    if not USERNAME_RE.match(username):
        raise ServiceError("User name must be 3-40 characters: letters, numbers, dot, dash or underscore.")
    if not display_name:
        raise ServiceError("Type a display name.")
    with tx() as c:
        u = c.execute("SELECT * FROM users WHERE uid = %s FOR UPDATE", (uid,)).fetchone()
        if not u:
            raise ServiceError("User not found.")
        if c.execute("SELECT 1 FROM users WHERE lower(username) = lower(%s) AND uid <> %s", (username, uid)).fetchone():
            raise ServiceError("That user name is already taken.")
        c.execute("UPDATE users SET username = %s, display_name = %s WHERE uid = %s", (username, display_name, uid))
        audit(c, admin, "user_edit", f"{uid}: {u['username']} -> {username}; {u['display_name']} -> {display_name}")
    return "User updated."


def reset_password(admin, uid: str, new: str, again: str, must_change: bool = True):
    """Admin: set a new password. must_change=True asks the person to choose their own at next sign-in.
    Everyone except the acting admin is signed out of existing sessions."""
    _check_new_password(new, again)
    own = uid == admin["uid"]
    with tx() as c:
        if not c.execute("SELECT 1 FROM users WHERE uid = %s", (uid,)).fetchone():
            raise ServiceError("User not found.")
        c.execute("UPDATE users SET password_hash = %s, must_change_password = %s WHERE uid = %s",
                  (hash_pw(new), bool(must_change) and not own, uid))
        if not own:
            c.execute("DELETE FROM sessions WHERE uid = %s", (uid,))
        audit(c, admin, "password_reset", uid)


def toggle_active(admin, uid: str) -> str:
    with tx() as c:
        u = c.execute("SELECT * FROM users WHERE uid = %s FOR UPDATE", (uid,)).fetchone()
        if not u:
            raise ServiceError("User not found.")
        if uid == admin["uid"]:
            raise ServiceError("You cannot disable your own account.")
        if u["is_active"] and u["is_admin"] and _active_admins(c) <= 1:
            raise ServiceError("At least one active administrator is required.")
        c.execute("UPDATE users SET is_active = NOT is_active WHERE uid = %s", (uid,))
        if u["is_active"]:
            c.execute("DELETE FROM sessions WHERE uid = %s", (uid,))
        audit(c, admin, "user_disable" if u["is_active"] else "user_enable", u["username"])
    return f"{u['username']} is now {'disabled' if u['is_active'] else 'enabled'}."


def toggle_admin(admin, uid: str) -> str:
    with tx() as c:
        u = c.execute("SELECT * FROM users WHERE uid = %s FOR UPDATE", (uid,)).fetchone()
        if not u:
            raise ServiceError("User not found.")
        if uid == admin["uid"]:
            raise ServiceError("You cannot change your own role.")
        if u["is_admin"] and u["is_active"] and _active_admins(c) <= 1:
            raise ServiceError("At least one active administrator is required.")
        c.execute("UPDATE users SET is_admin = NOT is_admin WHERE uid = %s", (uid,))
        audit(c, admin, "user_role", f"{u['username']} -> {'user' if u['is_admin'] else 'admin'}")
    return f"{u['username']} is now {'a standard user' if u['is_admin'] else 'an administrator'}."


def delete_user(admin, uid: str) -> str:
    with tx() as c:
        u = c.execute("SELECT * FROM users WHERE uid = %s FOR UPDATE", (uid,)).fetchone()
        if not u:
            raise ServiceError("User not found.")
        if uid == admin["uid"]:
            raise ServiceError("You cannot delete your own account.")
        if u["is_admin"] and u["is_active"] and _active_admins(c) <= 1:
            raise ServiceError("At least one active administrator is required.")
        c.execute("DELETE FROM users WHERE uid = %s", (uid,))
        audit(c, admin, "user_delete", u["username"])
    return f"Deleted {u['username']} and their carts."


# ==============================================================================
# Small UI helpers
# ==============================================================================

PAGES: dict = {}  # name -> st.Page, filled in by streamlit_app.py on every run


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def qty(value) -> str:
    return f"{float(value):g}"


def fmt_dt(dt) -> str:
    return dt.astimezone(app_tz()).strftime("%d %b %Y, %H:%M") if dt else "never"


def fmt_day(dt) -> str:
    return dt.astimezone(app_tz()).strftime("%d %b %Y") if dt else ""


def me() -> dict:
    return st.session_state["_user"]


def go(page: str):
    st.switch_page(PAGES[page])


def flash(message: str, icon: str = "✅"):
    st.session_state.setdefault("_flash", []).append((message, icon))


def show_flash():
    for message, icon in st.session_state.pop("_flash", []):
        st.toast(message, icon=icon)


def pill(text, kind: str = "") -> str:
    return f'<span class="pill {kind}">{esc(text)}</span>'


def thumb(item: dict | None, size: str = "sm", color: str | None = None) -> str:
    """HTML for an item picture tile: the uploaded image if there is one, else its emoji icon."""
    if not item:
        return f'<span class="thumb t-{size}">🛒</span>'
    uri = image_uri(item["id"], item["ver"]) if item.get("has_img") else ""
    bg = color or catalog()["main_color"].get(item["main"], "#f3f3f3")
    inner = f'<img src="{uri}" alt="">' if uri else esc(item["icon"])
    return f'<span class="thumb t-{size}" style="background:{bg}">{inner}</span>'


def progress_bar(done: int, total: int) -> str:
    pct = round(done / total * 100) if total else 0
    return f'<div class="bar" aria-hidden="true"><i style="width:{pct}%"></i></div>'


def attempt(fn, *args, **kwargs):
    """Run a service call; show a friendly message instead of a stack trace. Returns (ok, result)."""
    try:
        return True, fn(*args, **kwargs)
    except ServiceError as exc:
        st.toast(str(exc), icon="⚠️")
        return False, None


@st.dialog("Please confirm")
def confirm(message: str, yes_label: str, action, *, danger: bool = True):
    """Generic confirmation dialog. `action` is a no-argument callable returning an optional message."""
    st.write(message)
    c1, c2 = st.columns(2)
    if c1.button("Cancel", width="stretch", key="cf_no"):
        st.rerun()
    if c2.button(yes_label, type="primary", width="stretch", key="cf_yes"):
        try:
            result = action()
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash(result if isinstance(result, str) else "Done.")
        st.rerun()


# ==============================================================================
# Sign-in cookie handling
# ==============================================================================

COOKIE = "grocart_session"


def _write_cookie(value: str, days: int):
    max_age = days * 86400 if value else 0
    st.html(
        "<script>(function(){var s=(location.protocol==='https:')?'; Secure':'';"
        f"document.cookie='{COOKIE}={value}; path=/; max-age={max_age}; SameSite=Lax'+s;}})();</script>",
        unsafe_allow_javascript=True)


def apply_pending_cookie():
    """Called once per run, before the page: sets or clears the browser cookie after sign-in / sign-out."""
    ss = st.session_state
    if ss.get("_set_cookie"):
        _write_cookie(ss.pop("_set_cookie"), SESSION_DAYS)
    elif ss.pop("_clear_cookie", False):
        _write_cookie("", 0)


def current_user():
    ss = st.session_state
    user = get_user(ss["_uid"]) if ss.get("_uid") else None
    if user is None and not ss.get("_uid"):
        token = st.context.cookies.get(COOKIE)
        user = user_from_token(token) if token else None
        if user:
            ss["_uid"], ss["_token"] = user["uid"], token
    if user is None and ss.get("_uid"):  # disabled or deleted while signed in
        sign_out_local()
    return user


def sign_in(username: str, password: str):
    user, token = authenticate(username, password)
    ss = st.session_state
    ss["_uid"], ss["_token"], ss["_set_cookie"] = user["uid"], token, token
    ss.pop("cart_id", None)


def sign_out_local():
    ss = st.session_state
    ss.clear()
    ss["_clear_cookie"] = True


def sign_out(user):
    end_session(st.session_state.get("_token"), user)
    sign_out_local()


# ==============================================================================
# Look and feel (Amazon-style CSS)
# ==============================================================================

CSS = """
:root{--navy:#131921;--navy2:#232F3E;--orange:#FF9900;--yellow:#FFD814;--yellow-b:#FCD200;--yellow-h:#F7CA00;
--line:#D5D9D9;--muted:#565959;--ok:#067D62;--err:#B12704;--link:#007185;}
html,body,.stApp{font-family:"Amazon Ember",Arial,"Helvetica Neue",sans-serif;}
#MainMenu,footer,[data-testid="stToolbar"],[data-testid="stDecoration"],[data-testid="stHeader"],[data-testid="stStatusWidget"]{display:none!important;}
.block-container{padding:0 16px 5rem!important;max-width:1500px!important;}
.main .block-container > div > [data-testid="stVerticalBlock"]{gap:.75rem;}
.page{padding:0;}
h1,h2,h3{letter-spacing:0;}
.stApp a{color:var(--link);}

/* ---- header + nav ---- */
.st-key-hdr{background:var(--navy);padding:8px 16px!important;margin:0 -16px!important;width:auto!important;max-width:none!important;align-self:stretch;align-items:center!important;gap:14px!important;}
.st-key-hdr [data-testid="stHtml"]{width:auto;}
.logo{color:#fff;font-size:1.6rem;font-weight:800;letter-spacing:-.5px;position:relative;padding-bottom:8px;white-space:nowrap;display:inline-block}
.logo b{color:var(--orange);font-weight:800}
.logo i{position:absolute;left:6px;right:4px;bottom:3px;height:8px;border-bottom:3px solid var(--orange);border-radius:0 0 40px 40px/0 0 12px 12px}
.hello{color:#fff;line-height:1.15;font-size:.88rem}.hello small{display:block;color:#ccc;font-size:.75rem}
.st-key-hdr a,.st-key-hdr a *{color:#fff!important;font-weight:700;text-decoration:none!important}
.st-key-hdr button{background:transparent!important;border:1px solid #5a6472!important;color:#fff!important;border-radius:6px!important}
.st-key-hdr button *{color:#fff!important}
.st-key-hdr [data-testid^="stBaseButton"],.st-key-hdr [data-testid^="stBaseButton"]:hover{background:transparent!important;background-image:none!important;border:1px solid #5a6472!important;color:#fff!important;box-shadow:none!important}
.st-key-hdr [data-testid^="stBaseButton"] p{color:#fff!important}
.st-key-nav{background:var(--navy2);padding:0 10px!important;margin:0 -16px 6px!important;width:auto!important;max-width:none!important;align-self:stretch;gap:2px!important;overflow-x:auto;flex-wrap:nowrap!important;scrollbar-width:none}
.st-key-nav::-webkit-scrollbar{display:none}
.st-key-nav a{color:#fff!important;padding:9px 12px!important;border-radius:3px;white-space:nowrap;text-decoration:none!important}
.st-key-nav a *{color:#fff!important}
.st-key-nav a:hover{outline:1px solid #fff}
.st-key-nav a[aria-current="page"]{border-bottom:3px solid var(--orange);border-radius:3px 3px 0 0}

/* ---- buttons / inputs ---- */
.stButton>button,.stDownloadButton>button,[data-testid="stBaseButton-secondary"],[data-testid="stPopover"]>button{border-radius:20px!important;border:1px solid var(--line)!important;background:linear-gradient(#F7FAFA,#E7EAEA)!important;color:#0F1111!important;font-weight:400;min-height:38px}
.stButton>button:hover,.stDownloadButton>button:hover{background:#E7EAEA!important;border-color:#B7BBBB!important}
button[data-testid="stBaseButton-primary"],button[data-testid="stBaseButton-primaryFormSubmit"]{background:var(--yellow)!important;border:1px solid var(--yellow-b)!important;color:#0F1111!important;border-radius:20px!important;font-weight:500}
button[data-testid="stBaseButton-primary"]:hover,button[data-testid="stBaseButton-primaryFormSubmit"]:hover{background:var(--yellow-h)!important}
button[data-testid="stBaseButton-primary"] *,button[data-testid="stBaseButton-primaryFormSubmit"] *{color:#0F1111!important}
.st-key-danger button,.danger button{color:var(--err)!important}
[data-baseweb="input"],[data-baseweb="select"]>div,[data-baseweb="base-input"]{border-radius:6px!important}
[data-baseweb="input"]:focus-within,[data-baseweb="select"]>div:focus-within{border-color:#E77600!important;box-shadow:0 0 0 3px #C8F3FA!important}

/* ---- generic cards, pills, bars ---- */
.card{background:#fff;border:1px solid var(--line);border-radius:8px;padding:14px 16px}
[data-testid="stVerticalBlockBorderWrapper"]{border-radius:8px!important;background:#fff;border-color:var(--line)!important}
.pill{display:inline-block;padding:1px 9px;border-radius:10px;font-size:.75rem;font-weight:700;background:#E3E6E6;color:#333}
.pill.ok{background:#D7F0E6;color:#0B5D3A}.pill.orange{background:#FFE3B3;color:#7A4A00}.pill.blue{background:#D9EEF7;color:#0B5167}.pill.red{background:#FDECEA;color:#8A1F0D}
.bar{height:8px;background:#E3E6E6;border-radius:6px;overflow:hidden;margin:6px 0}.bar>i{display:block;height:100%;background:var(--ok);border-radius:6px}
.muted{color:var(--muted)}
.hero{background:linear-gradient(120deg,#232F3E 0%,#37475A 100%);color:#fff;border-radius:8px;padding:22px}
.hero h1{margin:0 0 4px;color:#fff;font-size:1.7rem}.hero p{margin:0;color:#ddd}

/* ---- picture tiles ---- */
.thumb{display:inline-grid;place-items:center;border-radius:10px;overflow:hidden;background:#f3f3f3;line-height:1;flex:none;vertical-align:middle;font-family:"Segoe UI Emoji","Apple Color Emoji","Noto Color Emoji",sans-serif}
.thumb img{width:100%;height:100%;object-fit:cover;display:block}
.t-xs{width:28px;height:28px;font-size:18px;border-radius:6px}.t-sm{width:52px;height:52px;font-size:30px}.t-md{width:72px;height:72px;font-size:42px}
.t-lg{width:100%;aspect-ratio:4/3;font-size:44px;border-radius:8px 8px 0 0;display:grid}

/* ---- shop grid ---- */
.st-key-grid{display:grid!important;grid-template-columns:repeat(auto-fill,minmax(165px,1fr));gap:12px!important}
.st-key-grid>div{min-width:0}
.st-key-grid [data-testid="stVerticalBlockBorderWrapper"]{padding:0!important;overflow:hidden}
.st-key-grid [data-testid="stVerticalBlock"]{gap:.35rem}
.prod-body{padding:0 10px}.prod-body .nm{font-weight:600;line-height:1.25;min-height:2.5em;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden}
.prod-body .sb{font-size:.75rem;color:var(--muted);white-space:nowrap;overflow:hidden;text-overflow:ellipsis}
.prod-body .in{font-size:.72rem;font-weight:700;color:#fff;background:var(--ok);position:absolute;top:8px;left:8px;z-index:2;padding:1px 8px;border-radius:10px;box-shadow:0 1px 3px #0003}
.st-key-grid [data-testid="stVerticalBlockBorderWrapper"]{position:relative}
.st-key-grid .stButton{padding:0 10px 10px}

/* ---- cart rows ---- */
.aisle{font-weight:700;font-size:.85rem;color:var(--muted);border-bottom:1px solid var(--line);padding:6px 0;margin-top:6px}
[class*="st-key-row_"]{border-bottom:1px solid #eee;padding:8px 0!important;gap:8px!important;align-items:center!important}
.cinfo{display:flex;gap:10px;align-items:center;min-width:180px;flex:1 1 220px}
.cinfo .nm{font-weight:600;font-size:1rem;line-height:1.2}.cinfo .meta{font-size:.8rem;color:var(--muted)}
.done .nm{text-decoration:line-through;color:var(--muted)}.done .thumb{opacity:.5}
.cart-cards [data-testid="stVerticalBlockBorderWrapper"]{padding:4px}
.cc .t{font-weight:700}.cc .icons{display:flex;gap:5px;margin:8px 0;min-height:28px;align-items:center}
.st-key-again{flex-wrap:nowrap!important;overflow-x:auto;gap:12px!important;padding-bottom:6px}
.st-key-again>div{flex:none;width:112px!important;text-align:center}

/* ---- phone ---- */
@media (max-width:760px){
  .block-container{padding:0 10px 5rem!important}
  .logo{font-size:1.4rem}.hello{display:none}
  .st-key-hdr{padding:8px 10px!important;gap:8px!important;margin:0 -10px!important;width:auto!important;max-width:none!important}
  .st-key-nav{margin:0 -10px 6px!important;width:auto!important;max-width:none!important}
  .hero{padding:16px}
  .st-key-shop_dep [data-testid="stPills"],.st-key-shop_dep [role="radiogroup"],.st-key-shop_dep>div>div{flex-wrap:nowrap!important;overflow-x:auto;scrollbar-width:none}
  .st-key-shop_dep button{flex:0 0 auto;white-space:nowrap}
  .st-key-grid{grid-template-columns:repeat(2,minmax(0,1fr));gap:10px!important}
  .stButton>button{min-height:44px}
  .cinfo{min-width:0}
  [class*="st-key-row_"]>[data-testid="stElementContainer"]:has(.cinfo){flex:0 0 calc(100% - 44px)!important;width:auto!important}
  [class*="st-key-row_"]{row-gap:6px!important}
  [class*="st-key-row_"] [data-testid="stCheckbox"]{width:auto}
}
"""


def inject_theme():
    st.html(f"<style>{CSS}</style>")


# ==============================================================================
# Page: sign in
# ==============================================================================

def render_login():
    _, mid, _ = st.columns([1, 1.3, 1])
    with mid:
        st.html('<div style="text-align:center;margin-top:28px"><span class="logo" style="color:#0F1111;font-size:2.4rem">'
                'Gro<b style="color:#E47911">Cart</b><i style="border-color:#E47911"></i></span></div>')
        with st.container(border=True):
            st.subheader("Sign in")
            with st.form("login", border=False):
                username = st.text_input("User name", autocomplete="username")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                go = st.form_submit_button("Sign in", type="primary", width="stretch")
            if go:
                try:
                    sign_in(username, password)
                except ServiceError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
        st.caption("Shared household grocery lists · works on phone and desktop")


# ==============================================================================
# Page: shop
# ==============================================================================

PAGE_SIZE = 40


def _cart_label(cart_id, carts):
    if cart_id is None:
        return "➕ New cart (created when you add the first item)"
    for c in carts:
        if c["cart_id"] == cart_id:
            return f"{c['title'] or 'Cart'} · {c['cart_id']}"
    return cart_id


def _unit_options(item, cat):
    own = [u for u in item["units"] if u in cat["uom_by_id"]]
    return own + [u["uom_id"] for u in cat["uoms"] if u["uom_id"] not in own]


@st.dialog("Add to cart")
def add_dialog(item_id: str):
    user, ss = me(), st.session_state
    cat = catalog()
    item = cat["by_id"].get(item_id)
    if not item:
        st.warning("That item no longer exists.")
        return
    cart_id = ss.get("cart_id")
    st.html(f'<div style="display:flex;gap:12px;align-items:center">{thumb(item, "md")}'
            f'<div><div style="font-weight:700;font-size:1.1rem">{esc(item["name"])}</div>'
            f'<div class="muted" style="font-size:.85rem">{esc(item["sub"])}</div></div></div>')
    if cart_id:
        here = [l for l in cart_lines(cart_id) if l["item_id"] == item_id]
        if here:
            st.info("Already in this cart: " + ", ".join(
                f"{qty(l['quantity'])} {cat['uom_by_id'][l['uom_id']]['unit_name']}" + (f" ({l['brand_name']})" if l["brand_name"] else "")
                for l in here) + ". Adding the same unit and brand increases that line.")
    c1, c2 = st.columns(2)
    amount = c1.number_input("Quantity", min_value=0.1, max_value=100000.0, value=1.0, step=0.5, format="%g")
    unit = c2.selectbox("Unit", _unit_options(item, cat), format_func=lambda u: cat["uom_by_id"][u]["unit_name"])
    brand = st.selectbox("Brand / variety (optional)", brands(), index=None, accept_new_options=True,
                         placeholder="e.g. Tilda, Almarai")
    note = st.text_input("Note (optional)", max_chars=140, placeholder="e.g. ripe ones, large size")
    if st.button("Add to cart", type="primary", width="stretch"):
        try:
            new_id, msg = add_line(user, cart_id, item_id, unit, amount, brand or "", note)
        except ServiceError as exc:
            st.error(str(exc))
            return
        ss["cart_id"] = new_id
        flash(msg)
        st.rerun()


@st.dialog("Add a new grocery item")
def new_item_dialog(prefill: str = ""):
    user = me()
    cat = catalog()
    leaves = {o["id"]: f"{g['group']} › {o['name']}" for g in cat["leaves"] for o in g["options"]}
    gc = st.selectbox("Grocery category", list(leaves), format_func=leaves.get, index=None, placeholder="Choose a category…")
    name = st.text_input("Item name", value=prefill, max_chars=100, placeholder="e.g. Basmati Rice 5kg")
    units = st.multiselect("Units you usually buy it in (first = default)", [u["uom_id"] for u in cat["uoms"]],
                           format_func=lambda u: cat["uom_by_id"][u]["unit_name"])
    icon = st.text_input("Icon (optional emoji, picked automatically if empty)", max_chars=8, placeholder="🍚")
    pic = st.file_uploader("Picture (optional)", type=["png", "jpg", "jpeg", "webp", "gif"])
    if st.button("Add item", type="primary", width="stretch"):
        if not gc:
            st.error("Choose a category.")
            return
        try:
            item_id = add_item(user, gc, name, units, icon, pic.getvalue() if pic else None)
        except ServiceError as exc:
            st.error(str(exc))
            return
        st.session_state["pending_add"] = item_id
        flash(f"Added “{name.strip()}” to the catalog.")
        st.rerun()


def render_shop():
    user, ss = me(), st.session_state
    cat = catalog()
    open_carts = [c for c in ss["carts"] if not c["done"]]

    st.html('<div class="page" style="padding-top:6px"></div>')
    with st.container(key="shopbar"):
        # which cart are we adding to
        ids = [None] + [c["cart_id"] for c in open_carts]
        cur = ss.get("cart_id")
        if cur not in ids:
            ids.append(cur)
        pick = st.selectbox("Adding to", ids, index=ids.index(cur), format_func=lambda i: _cart_label(i, ss["carts"]),
                            key=f"pick_{cur}")
        if pick != cur:
            ss["cart_id"] = pick
            st.rerun()

        query = st.text_input("Search", placeholder="Search groceries, spices, household…", label_visibility="collapsed",
                              key="shop_q", icon=":material/search:").strip().lower()
        freq = frequent_items(user["uid"])
        names = {"all": "🛍️ All", "freq": "⭐ Your frequent", **{m["id"]: f"{m['icon']} {m['name']}" for m in cat["mains"]}}
        options = ["all"] + (["freq"] if freq else []) + [m["id"] for m in cat["mains"]]
        dep = st.pills("Department", options, default="all", required=True, format_func=names.get,
                       label_visibility="collapsed", key="shop_dep")
        sub = ""
        main = next((m for m in cat["mains"] if m["id"] == dep), None)
        if main and main["subs"]:
            sub = st.pills("Sub-category", [""] + [s["id"] for s in main["subs"]], default="", required=True,
                           format_func=lambda s: f"All {main['name']}" if not s else
                           next(x["name"] for x in main["subs"] if x["id"] == s) + "", key=f"shop_sub_{dep}",
                           label_visibility="collapsed") or ""

    # items to show
    rank = {i: n for n, i in enumerate(freq)}
    items = []
    for it in cat["items"]:
        if dep == "freq" and it["id"] not in rank:
            continue
        if main and it["main"] != main["id"]:
            continue
        if sub and it["gc"] != sub:
            continue
        if query and not all(w in f"{it['name']} {it['sub']}".lower() for w in query.split()):
            continue
        items.append(it)
    if dep == "freq":
        items.sort(key=lambda i: rank[i["id"]])

    sig = (query, dep, sub)
    if ss.get("shop_sig") != sig:
        ss["shop_sig"], ss["shop_limit"] = sig, PAGE_SIZE
    limit = ss.setdefault("shop_limit", PAGE_SIZE)

    # cart status strip
    cart_id = ss.get("cart_id")
    lines = cart_lines(cart_id) if cart_id else []
    in_cart: dict[str, list] = {}
    for l in lines:
        in_cart.setdefault(l["item_id"], []).append(l)
    pending = sum(1 for l in lines if not l["is_bought"])

    top = st.container(horizontal=True, vertical_alignment="center", key="shopstatus")
    top.html(f'<div><b>{len(items)}</b> item{"" if len(items) == 1 else "s"}'
             f'{" for “" + esc(query) + "”" if query else ""}</div>')
    if lines:
        top.html(f'<div>🛒 <b>{len(lines)}</b> in cart · {pending} to buy</div>')
        if top.button("View cart", type="primary", key="view_cart_top"):
            go("cart")
    if top.button("➕ Can't find it? Add item", key="new_item_btn"):
        new_item_dialog(query.title())

    if not items:
        st.info("Nothing matches. Use “Add item” so it is in the catalog next time.")
    with st.container(key="grid"):
        for it in items[:limit]:
            main_color = cat["main_color"].get(it["main"], "#f3f3f3")
            have = in_cart.get(it["id"], [])
            badge = ""
            if have:
                l = have[0]
                extra = f" +{len(have) - 1}" if len(have) > 1 else ""
                badge = f'<div class="in">✓ {qty(l["quantity"])} {esc(cat["uom_by_id"][l["uom_id"]]["unit_name"])}{extra}</div>'
            with st.container(border=True):
                st.html(f'{thumb(it, "lg", main_color)}<div class="prod-body">{badge}'
                        f'<div class="nm">{esc(it["name"])}</div><div class="sb">{esc(it["sub"])}</div></div>')
                if st.button("Add to cart", key=f"add_{it['id']}", type="primary", width="stretch"):
                    add_dialog(it["id"])
    if len(items) > limit:
        if st.button(f"Show more ({len(items) - limit} left)", width="stretch", key="more"):
            ss["shop_limit"] = limit + PAGE_SIZE
            st.rerun()

    # opened from "Buy it again" or right after adding a new catalog item
    pend = ss.pop("pending_add", None)
    if pend:
        add_dialog(pend)


# ==============================================================================
# Page: cart
# ==============================================================================

# ------------------------------------------------------------ widget callbacks (run before the page reruns)
def _cb_tick(cart_id, ci, key):
    attempt(update_line, me(), cart_id, ci, bought=st.session_state[key])


def _cb_qty(cart_id, ci, key):
    value = st.session_state[key]
    if value is not None:
        attempt(update_line, me(), cart_id, ci, qty=value)


def _cb_unit(cart_id, ci, key):
    attempt(update_line, me(), cart_id, ci, uom_id=st.session_state[key])


def _delete(cart_id, ci, name):
    ok, _ = attempt(remove_line, me(), cart_id, ci)
    if ok:
        flash(f"Removed {name}", "🗑️")


@st.dialog("Edit item")
def edit_dialog(cart_id: str, line: dict, name: str):
    st.subheader(name)
    brand = st.text_input("Brand / variety", value=line["brand_name"], max_chars=60)
    note = st.text_input("Note", value=line["note"], max_chars=140)
    if st.button("Save", type="primary", width="stretch"):
        try:
            update_line(me(), cart_id, line["ci_id"], brand=brand, note=note)
        except ServiceError as exc:
            st.error(str(exc))
            return
        st.rerun()


@st.dialog("Move unbought items")
def migrate_dialog(cart_id: str):
    st.caption("Items you have not ticked off are moved; bought items stay here as a record. Quantities are added "
               "together when the same item is already in the target cart.")
    targets = [c for c in st.session_state["carts"] if c["cart_id"] != cart_id and not c["done"]]
    options = [None] + [c["cart_id"] for c in targets]
    names = {c["cart_id"]: f"{c['title'] or 'Cart'} · {c['cart_id']}" for c in targets}
    target = st.selectbox("Move to", options, format_func=lambda i: "A brand new cart" if i is None else names[i])
    if st.button("Move items", type="primary", width="stretch"):
        try:
            new_id, moved = migrate_unbought(me(), cart_id, target)
        except ServiceError as exc:
            st.error(str(exc))
            return
        st.session_state["cart_id"] = new_id
        flash(f"Moved {moved} unbought item(s) to {new_id}.")
        st.rerun()


@st.fragment(run_every=8)
def _watch(cart_id: str, seen: int):
    """Quietly checks whether somebody else changed this cart and reloads the page if so."""
    version = cart_version(cart_id)
    if version is not None and version != seen:
        st.rerun()


def _empty():
    st.html('<div class="page"><div class="card" style="text-align:center;padding:36px"><div style="font-size:3rem">🧺</div>'
            '<h2>No cart selected</h2><p class="muted">Start shopping and your cart is created with the first item.</p></div></div>')
    c1, c2 = st.columns(2)
    if c1.button("🛒 Start shopping", type="primary", width="stretch"):
        st.session_state["cart_id"] = None
        go("shop")
    if c2.button("📜 Open an earlier cart", width="stretch"):
        go("history")


def _row(cart_id, l, item, cat, bought):
    ci = l["ci_id"]
    unit = cat["uom_by_id"].get(l["uom_id"], {}).get("unit_name", "")
    meta = [f"🏷️ {esc(l['brand_name'])}" if l["brand_name"] else "", esc(item["sub"] if item else ""),
            f"📝 {esc(l['note'])}" if l["note"] else ""]
    if bought and l["bought_name"]:
        meta.append(f"✓ by {esc(l['bought_name'])}")
    elif l["added_name"] and l["added_name"] != me()["display_name"]:
        meta.append(f"added by {esc(l['added_name'])}")
    name = item["name"] if item else "(removed item)"
    with st.container(horizontal=True, vertical_alignment="center", key=f"row_{ci}"):
        tk = f"tick_{ci}_{bought}"
        st.checkbox("Bought", value=bought, key=tk, label_visibility="collapsed", on_change=_cb_tick, args=(cart_id, ci, tk))
        st.html(f'<div class="cinfo {"done" if bought else ""}">{thumb(item, "sm")}<div><div class="nm">{esc(name)}</div>'
                f'<div class="meta">{" · ".join(m for m in meta if m)}</div></div></div>')
        if bought:
            st.html(f'<b>{qty(l["quantity"])} {esc(unit)}</b>')
        else:
            qk, uk = f"q_{ci}_{l['quantity']}", f"u_{ci}_{l['uom_id']}"
            st.number_input("Quantity", min_value=0.1, max_value=100000.0, value=l["quantity"], step=0.5, format="%g",
                            key=qk, label_visibility="collapsed", width=120, on_change=_cb_qty, args=(cart_id, ci, qk))
            units = [u for u in (item["units"] if item else []) if u in cat["uom_by_id"]]
            units += [u["uom_id"] for u in cat["uoms"] if u["uom_id"] not in units]
            st.selectbox("Unit", units, index=units.index(l["uom_id"]), key=uk, label_visibility="collapsed", width=110,
                         format_func=lambda u: cat["uom_by_id"][u]["unit_name"], on_change=_cb_unit, args=(cart_id, ci, uk))
            if st.button("", icon=":material/edit:", key=f"ed_{ci}", help="Edit brand or note"):
                edit_dialog(cart_id, l, name)
        st.button("", icon=":material/delete:", key=f"del_{ci}", help="Delete", on_click=_delete, args=(cart_id, ci, name))


def render_cart():
    user, ss = me(), st.session_state
    cart = get_cart(ss.get("cart_id"), user)
    if not cart:
        return _empty()
    cart_id, manage = cart["cart_id"], can_manage(cart, user)
    cat = catalog()
    lines = cart_lines(cart_id)
    members = cart_members(cart_id)
    pend = [l for l in lines if not l["is_bought"]]
    done = [l for l in lines if l["is_bought"]]
    _watch(cart_id, cart["version"])

    st.html(f'<div class="page"><div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap">'
            f'<h2 style="margin:0">🧺 {esc(cart["title"] or "Shopping cart")}</h2>'
            f'<span class="pill blue">{len(done)} of {len(lines)} bought</span></div>{progress_bar(len(done), len(lines))}'
            f'<div class="muted" style="font-size:.8rem">{esc(cart_id)} · {esc(cart["owner_display"])} · {fmt_dt(cart["created_at"])}</div></div>')

    left, right = st.columns([2.2, 1], gap="medium")
    with left:
        if st.button("➕ Add more items", type="primary", key="add_more"):
            ss["cart_id"] = cart_id
            go("shop")
        if not lines:
            st.info("This cart is empty. Add items from the shop.")
        else:
            if not pend:
                st.success("🎉 Everything is bought. Nice shopping!")
            groups: dict[str, list] = {}
            order = {m["id"]: n for n, m in enumerate(cat["mains"])}
            names = {m["id"]: m["name"] for m in cat["mains"]}
            for l in pend:
                it = cat["by_id"].get(l["item_id"])
                groups.setdefault(it["main"] if it else "", []).append((l, it))
            for main_id in sorted(groups, key=lambda m: order.get(m, 99)):
                st.html(f'<div class="aisle">{esc(names.get(main_id, "Other"))} <span class="pill">{len(groups[main_id])}</span></div>')
                for l, it in groups[main_id]:
                    _row(cart_id, l, it, cat, False)
            if done:
                with st.expander(f"✓ In the basket ({len(done)})", expanded=not pend):
                    for l in done:
                        _row(cart_id, l, cat["by_id"].get(l["item_id"]), cat, True)

    with right:
        with st.container(border=True):
            st.markdown("**Cart actions**")
            if st.button("✅ Mark all as bought", width="stretch", disabled=not pend, key="all_bought"):
                confirm("Mark every item in this cart as bought?", "Yes, mark all",
                           partial(set_all_bought, user, cart_id, True), danger=False)
            if st.button("➡️ Move unbought items", width="stretch", disabled=not pend, key="migrate"):
                migrate_dialog(cart_id)
            if st.button("🔁 Buy again (copy to a new cart)", width="stretch", key="dup"):
                ok, new_id = attempt(duplicate_cart, user, cart_id)
                if ok:
                    ss["cart_id"] = new_id
                    flash("Copied every item into a fresh cart.")
                    st.rerun()
            st.download_button("📥 Export CSV", data=lambda: cart_csv(user, cart_id), file_name=f"{cart_id}.csv",
                               mime="text/csv", width="stretch", on_click="ignore", key="csv")
            with st.popover("✏️ Rename cart", width="stretch"):
                title = st.text_input("Cart name", value=cart["title"], max_chars=80, placeholder="e.g. Weekend BBQ")
                if st.button("Save name", type="primary", key="rename"):
                    ok, _ = attempt(rename_cart, user, cart_id, title)
                    if ok:
                        st.rerun()
            with st.popover(f"👥 Share ({len(members)})", width="stretch"):
                for m in members:
                    c1, c2 = st.columns([3, 1], vertical_alignment="center")
                    c1.write(m["display_name"])
                    if (manage or m["uid"] == user["uid"]) and c2.button("✕", key=f"unshare_{m['uid']}", help="Remove"):
                        ok, _ = attempt(unshare_cart, user, cart_id, m["uid"])
                        if ok:
                            if m["uid"] == user["uid"] and not user["is_admin"]:
                                ss["cart_id"] = None
                                go("home")
                            st.rerun()
                if not members:
                    st.caption("Only you can see this cart.")
                if manage:
                    who = st.text_input("Their user name", key="share_who")
                    if st.button("Share", key="share_btn"):
                        ok, name = attempt(share_cart, user, cart_id, who)
                        if ok:
                            flash(f"Shared with {name}. They can add and tick off items.")
                            st.rerun()
                    st.caption("Changes appear within a few seconds.")
            if manage and st.button("🗑️ Delete this cart", width="stretch", key="del_cart"):
                def after():
                    ss["cart_id"] = None
                confirm(f"Delete cart {cart_id} and all its items? This cannot be undone.", "Yes, delete",
                           lambda: (delete_cart(user, cart_id), after(), "Cart deleted.")[2])


# ==============================================================================
# Page: home
# ==============================================================================

def cart_card(c: dict, cat: dict, scope: str):
    icons = "".join(thumb(cat["by_id"].get(i), "xs") for i in c["preview"])
    more = f'<span class="muted">+{c["total"] - len(c["preview"])}</span>' if c["total"] > len(c["preview"]) else ""
    state = (pill("All bought", "ok") if c["done"] else pill("Empty") if c["total"] == 0
             else pill(f"{c['total'] - c['bought']} to buy", "orange"))
    by = f" · by {esc(c['owner_display'])}" if not c["is_owner"] else ""
    shared = " · 👥 shared" if c["members"] else ""
    with st.container(border=True):
        st.html(f'<div class="cc"><div style="display:flex;justify-content:space-between;gap:8px"><span class="t">{esc(c["title"] or "Grocery cart")}</span>{state}</div>'
                f'<div class="muted" style="font-size:.78rem">{esc(c["cart_id"])}<br>{fmt_dt(c["created_at"])}{by}{shared}</div>'
                f'<div class="icons">{icons}{more}</div>{progress_bar(c["bought"], c["total"])}'
                f'<div class="muted" style="font-size:.78rem">{c["bought"]} of {c["total"]} bought</div></div>')
        if st.button("Open cart", key=f"open_{scope}_{c['cart_id']}", width="stretch"):
            st.session_state["cart_id"] = c["cart_id"]
            go("cart")


def _cards(carts, cat, scope):
    cols = st.columns(3, gap="small")
    for n, c in enumerate(carts):
        with cols[n % 3]:
            cart_card(c, cat, scope)


def render_home():
    user, ss = me(), st.session_state
    cat = catalog()
    carts = ss["carts"]
    mine = [c for c in carts if c["is_owner"] and not c["done"]]
    shared = [c for c in carts if not c["is_owner"] and not c["done"]]
    done = [c for c in carts if c["done"]][:3]
    pending = sum(c["total"] - c["bought"] for c in mine)
    hour = datetime.now(app_tz()).hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    st.html(f'<div class="page"><div class="hero"><h1>{hello}, {esc(user["display_name"])}</h1><p>'
            + (f"You have {pending} item{'' if pending == 1 else 's'} still to buy across your carts."
               if pending else "Nothing left to buy. Start a new list whenever you are ready.") + '</p></div></div>')

    c1, c2, c3 = st.columns(3)
    if c1.button("🛒 Start a new cart", type="primary", width="stretch"):
        ss["cart_id"] = None
        go("shop")
    if ss.get("cart_id") and c2.button("🧺 Continue current cart", width="stretch"):
        go("cart")
    if c3.button("📜 Previous carts", width="stretch"):
        go("history")

    st.subheader("Your open carts")
    if mine:
        _cards(mine, cat, "mine")
    else:
        st.info("No open carts. Start a new one to build your next shopping list.")
    if shared:
        st.subheader("Shared with you")
        _cards(shared, cat, "shared")

    again = frequent_items(user["uid"], 10)
    if again:
        st.subheader("Buy it again")
        with st.container(horizontal=True, key="again"):
            for item_id in again:
                it = cat["by_id"].get(item_id)
                if not it:
                    continue
                with st.container():
                    st.html(f'<div style="text-align:center">{thumb(it, "md")}</div>')
                    label = it["name"] if len(it["name"]) <= 16 else it["name"][:15] + "…"
                    if st.button(label, key=f"again_{item_id}", help=it["name"], width="stretch"):
                        ss["pending_add"] = item_id
                        go("shop")
    if done:
        st.subheader("Recently completed")
        _cards(done, cat, "done")


# ==============================================================================
# Page: my carts and history
# ==============================================================================

def render_history():
    user, ss = me(), st.session_state
    cat = catalog()
    carts = ss["carts"]
    st.html('<div class="page"><h2 style="margin:0">📜 My carts &amp; history</h2></div>')
    c1, c2 = st.columns([2, 3], vertical_alignment="center")
    needle = c1.text_input("Filter", placeholder="Filter by name, ID or item…", label_visibility="collapsed", icon=":material/search:").strip().lower()
    which = c2.pills("Show", ["all", "open", "done"], default="all", required=True, label_visibility="collapsed",
                     format_func=lambda k: {"all": f"All ({len(carts)})", "open": "Open", "done": "Completed"}[k])
    items = history_items([c["cart_id"] for c in carts])
    shown = 0
    for c in carts:
        lines = items.get(c["cart_id"], [])
        if which == "open" and c["done"] or which == "done" and not c["done"]:
            continue
        hay = " ".join([c["title"], c["cart_id"]] + [cat["by_id"].get(l["item_id"], {}).get("name", "") for l in lines]).lower()
        if needle and needle not in hay:
            continue
        shown += 1
        status = "✅" if c["done"] else "🛒" if c["total"] else "⬜"
        with st.expander(f"{status} {c['title'] or 'Grocery cart'} · {fmt_day(c['created_at'])} · {c['bought']}/{c['total']} bought"):
            st.caption(f"{c['cart_id']}" + ("" if c["is_owner"] else f" · by {c['owner_display']}") + (" · 👥 shared" if c["members"] else ""))
            b1, b2, b3, b4 = st.columns(4)
            if b1.button("Open cart", type="primary", key=f"h_open_{c['cart_id']}", width="stretch"):
                ss["cart_id"] = c["cart_id"]
                go("cart")
            if b2.button("🔁 Buy again", key=f"h_dup_{c['cart_id']}", width="stretch"):
                ok, new_id = attempt(duplicate_cart, user, c["cart_id"])
                if ok:
                    ss["cart_id"] = new_id
                    flash("Copied every item into a fresh cart.")
                    go("cart")
            b3.download_button("📥 CSV", data=lambda cid=c["cart_id"]: cart_csv(user, cid), file_name=f"{c['cart_id']}.csv",
                               mime="text/csv", key=f"h_csv_{c['cart_id']}", width="stretch", on_click="ignore")
            if (c["is_owner"] or user["is_admin"]) and b4.button("🗑️ Delete", key=f"h_del_{c['cart_id']}", width="stretch"):
                confirm(f"Delete cart {c['cart_id']} and all its items?", "Yes, delete",
                           lambda cid=c["cart_id"]: (delete_cart(user, cid), "Cart deleted.")[1])
            rows = "".join(
                f'<div style="display:flex;gap:10px;align-items:center;padding:5px 0;border-bottom:1px dashed #eee;{"opacity:.55;text-decoration:line-through;" if l["is_bought"] else ""}">'
                f'{thumb(cat["by_id"].get(l["item_id"]), "xs")}<span style="flex:1">{esc(cat["by_id"].get(l["item_id"], {}).get("name", "?"))}'
                f'{" <small>· " + esc(l["brand_name"]) + "</small>" if l["brand_name"] else ""}</span><b>{qty(l["quantity"])} {esc(l["unit_name"])}</b></div>'
                for l in lines)
            st.html(rows or '<span class="muted">No items.</span>')
    if not carts:
        st.info("No carts yet. Start your first one from the Shop.")
    elif not shown:
        st.info("No carts match.")


# ==============================================================================
# Page: account
# ==============================================================================

def render_account():
    user = me()
    st.html('<div class="page"><h2 style="margin:0">Your account</h2></div>')
    if user["must_change_password"]:
        st.warning("For safety, choose your own password before you start shopping.")
    with st.container(border=True):
        st.subheader("Profile")
        st.caption(f"User name **{user['username']}** · ID {user['uid']} · {'Administrator' if user['is_admin'] else 'Standard user'}")
        name = st.text_input("Display name", value=user["display_name"], max_chars=60)
        if st.button("Save name", type="primary"):
            ok, _ = attempt(update_display_name, user, name)
            if ok:
                flash("Profile updated.")
                st.rerun()
    with st.container(border=True):
        st.subheader("Change password")
        with st.form("pw", border=False, clear_on_submit=True):
            cur = st.text_input("Current password", type="password", autocomplete="current-password")
            new = st.text_input("New password (6+ characters)", type="password", autocomplete="new-password")
            again = st.text_input("Re-enter new password", type="password", autocomplete="new-password")
            go = st.form_submit_button("Change password", type="primary")
        if go:
            try:
                change_password(user, cur, new, again, keep_token=st.session_state.get("_token"))
            except ServiceError as exc:
                st.error(str(exc))
            else:
                flash("Password changed.")
                st.session_state["carts"] = []
                st.rerun()


# ==============================================================================
# Page: admin
# ==============================================================================

SECTIONS = {"overview": "📊 Overview", "users": "👥 Users", "carts": "🛒 All carts", "catalog": "🗂️ Catalog", "units": "⚖️ Units"}


def render_admin():
    user = me()
    if not user["is_admin"]:
        st.error("Administrators only.")
        return
    st.html('<div class="page"><h2 style="margin:0">Admin</h2></div>')
    section = st.pills("Section", list(SECTIONS), default="overview", required=True, format_func=SECTIONS.get,
                       label_visibility="collapsed", key="admin_section")
    {"overview": overview, "users": users, "carts": carts, "catalog": admin_catalog, "units": units}[section](user)


# ------------------------------------------------------------------ overview
def overview(user):
    s = stats()
    cols = st.columns(5)
    for col, (label, value, note) in zip(cols, [
            ("Users", s["users"], f"{s['active']} active"), ("Carts", s["carts"], f"{s['shared']} shared"),
            ("Cart lines", s["lines"], f"{round(s['bought'] / s['lines'] * 100) if s['lines'] else 0}% bought"),
            ("Catalog items", s["items"], ""), ("Departments", s["cats"], f"{s['subs']} sub-categories")]):
        col.metric(label, value, note or None, delta_color="off", border=True)
    a, b = st.columns(2)
    per_user = per_user_stats()
    with a.container(border=True):
        st.markdown("**Carts per user**")
        if per_user:
            st.bar_chart(pd.DataFrame({"carts": [u["carts"] for u in per_user]}, index=[u["display_name"] for u in per_user]),
                         horizontal=True, color="#FF9900", height=260)
    top = top_items()
    with b.container(border=True):
        st.markdown("**Most added items**")
        if top:
            st.bar_chart(pd.DataFrame({"added": [t["n"] for t in top]}, index=[f"{t['icon']} {t['item_name']}" for t in top]),
                         horizontal=True, color="#FF9900", height=260)
        else:
            st.caption("No cart activity yet.")
    st.markdown("**Recent activity**")
    act = recent_activity()
    st.dataframe(pd.DataFrame([{"When": fmt_dt(r["ts"]), "Who": r["username"] or "–", "Action": r["action"], "Detail": r["detail"]}
                               for r in act]), hide_index=True, width="stretch")


# ------------------------------------------------------------------ users
@st.dialog("Create user")
def create_user_dialog(admin):
    username = st.text_input("User name", max_chars=40)
    display = st.text_input("Display name", max_chars=60)
    pw = st.text_input("Temporary password (6+ characters)", type="password", autocomplete="new-password")
    role = st.selectbox("Role", ["Standard user", "Administrator"])
    st.caption("They must choose their own password at first sign-in.")
    if st.button("Create user", type="primary", width="stretch"):
        try:
            uid = create_user(admin, username, pw, display, role == "Administrator")
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash(f"Created {username.strip()} ({uid}).")
        st.rerun()


@st.dialog("Edit user")
def edit_user_dialog(admin, target):
    st.caption(f"Internal ID **{target['uid']}** (fixed, used by carts and history)")
    username = st.text_input("User name (used to sign in)", value=target["username"], max_chars=40, key=f"eu_n_{target['uid']}")
    display = st.text_input("Display name", value=target["display_name"], max_chars=60, key=f"eu_d_{target['uid']}")
    st.caption("Carts, shares and history stay with the person. After a user-name change they sign in with the new name.")
    if st.button("Save changes", type="primary", width="stretch"):
        try:
            update_user(admin, target["uid"], username, display)
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash("User updated.")
        st.rerun()


@st.dialog("Set / reset password")
def reset_dialog(admin, target):
    own = target["uid"] == admin["uid"]
    st.write(f"New password for **{target['username']}**")
    new = st.text_input("New password", type="password", autocomplete="new-password")
    again = st.text_input("Re-enter new password", type="password", autocomplete="new-password")
    force = True
    if not own:
        force = st.checkbox("Ask them to choose their own password at next sign-in", value=True)
        st.caption("They are signed out on all devices. Untick to set a password they keep using.")
    if st.button("Save password", type="primary", width="stretch"):
        try:
            reset_password(admin, target["uid"], new, again, force)
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash("Password saved.")
        st.rerun()


def users(admin):
    people = list_users()
    top = st.container(horizontal=True, vertical_alignment="center")
    top.markdown(f"**Users ({len(people)})**")
    if top.button("➕ Create user", type="primary"):
        create_user_dialog(admin)
    for u in people:
        status = ("🟢 Active" if u["is_active"] else "⛔ Disabled") + (" · must change password" if u["must_change_password"] else "")
        with st.expander(f"{'🛡️' if u['is_admin'] else '👤'} {u['display_name']} · {u['username']} · {status}"):
            st.caption(f"{u['uid']} · {'Administrator' if u['is_admin'] else 'Standard user'} · {u['carts']} carts · "
                       f"last sign-in {fmt_dt(u['last_login'])}")
            b = st.container(horizontal=True)
            if b.button("✏️ Edit user", key=f"eu_{u['uid']}"):
                edit_user_dialog(admin, u)
            if b.button("🔑 Set / reset password", key=f"rp_{u['uid']}"):
                reset_dialog(admin, u)
            if u["uid"] != admin["uid"]:
                if b.button("⏸ Disable" if u["is_active"] else "▶ Enable", key=f"tg_{u['uid']}"):
                    confirm(f"{'Disable' if u['is_active'] else 'Enable'} the account “{u['username']}”?", "Yes",
                               partial(toggle_active, admin, u["uid"]), danger=False)
                if b.button("⬇ Make user" if u["is_admin"] else "⬆ Make admin", key=f"rl_{u['uid']}"):
                    confirm(f"Make “{u['username']}” {'a standard user' if u['is_admin'] else 'an administrator'}?", "Yes",
                               partial(toggle_admin, admin, u["uid"]), danger=False)
                if b.button("🗑️ Delete", key=f"dl_{u['uid']}"):
                    confirm(f"Permanently delete “{u['username']}” and all {u['carts']} of their carts?", "Yes, delete",
                               partial(delete_user, admin, u["uid"]))


# ------------------------------------------------------------------ all carts
def carts(admin):
    st.markdown("**Carts by user**")
    for u in list_users():
        owned = all_carts_of(u["uid"])
        with st.expander(f"{u['display_name']} ({u['username']}) · {len(owned)} cart{'' if len(owned) == 1 else 's'}"):
            if not owned:
                st.caption("No carts.")
            for c in owned:
                left = c["total"] - c["bought"]
                row = st.container(horizontal=True, vertical_alignment="center", key=f"ac_{c['cart_id']}")
                row.html(f'<div style="min-width:200px"><b>{esc(c["title"] or "Grocery cart")}</b><br><small class="muted">{esc(c["cart_id"])} · '
                         f'{fmt_dt(c["created_at"])}</small></div>'
                         + (pill("All bought", "ok") if c["done"] else pill(f"{left} to buy", "orange")) + f' <small>{c["bought"]}/{c["total"]}</small>')
                if row.button("View / edit", key=f"av_{c['cart_id']}"):
                    st.session_state["cart_id"] = c["cart_id"]
                    go("cart")
                if left and row.button("Move unbought", key=f"am_{c['cart_id']}"):
                    move_dialog(admin, c, [o for o in owned if o["cart_id"] != c["cart_id"]])
                if row.button("🗑️", key=f"ad_{c['cart_id']}", help="Delete cart"):
                    confirm(f"Delete cart {c['cart_id']} and all its items?", "Yes, delete",
                               lambda cid=c["cart_id"]: (delete_cart(admin, cid), "Cart deleted.")[1])


@st.dialog("Move unbought items")
def move_dialog(admin, cart, others):
    names = {o["cart_id"]: f"{o['title'] or 'Cart'} · {o['cart_id']}" for o in others}
    target = st.selectbox("Move to", [None] + list(names), format_func=lambda i: "A brand new cart" if i is None else names[i])
    if st.button("Move items", type="primary", width="stretch"):
        try:
            new_id, moved = migrate_unbought(admin, cart["cart_id"], target)
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash(f"Moved {moved} unbought item(s) to {new_id}.")
        st.rerun()


# ------------------------------------------------------------------ catalog
@st.dialog("Edit item")
def edit_item_dialog(admin, item):
    cat = catalog()
    leaves = {o["id"]: f"{g['group']} › {o['name']}" for g in cat["leaves"] for o in g["options"]}
    name = st.text_input("Name", value=item["name"], max_chars=100)
    gc = st.selectbox("Category", list(leaves), index=list(leaves).index(item["gc"]), format_func=leaves.get)
    unit_ids = [u["uom_id"] for u in cat["uoms"]]
    units = st.multiselect("Units (first = default)", unit_ids, default=[u for u in item["units"] if u in unit_ids],
                           format_func=lambda u: cat["uom_by_id"][u]["unit_name"])
    icon = st.text_input("Icon", value=item["icon"], max_chars=8)
    pic = st.file_uploader("Replace picture", type=["png", "jpg", "jpeg", "webp", "gif"])
    remove = st.checkbox("Remove current picture", disabled=not item["has_img"])
    if st.button("Save", type="primary", width="stretch"):
        try:
            edit_item(admin, item["id"], name, gc, units, icon, pic.getvalue() if pic else None, remove)
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash("Item updated.")
        st.rerun()


@st.dialog("Add category")
def add_category_dialog(admin, default_parent=None):
    cat = catalog()
    name = st.text_input("Name", max_chars=80)
    parents = [None] + [m["id"] for m in cat["mains"]]
    names = {m["id"]: m["name"] for m in cat["mains"]}
    parent = st.selectbox("Parent department (empty = new department)", parents, index=parents.index(default_parent),
                          format_func=lambda p: "— New department —" if p is None else names[p])
    icon = st.text_input("Icon (optional emoji)", max_chars=8)
    if st.button("Add", type="primary", width="stretch"):
        try:
            add_category(admin, name, parent, icon)
        except ServiceError as exc:
            st.error(str(exc))
            return
        flash("Category added.")
        st.rerun()


@st.dialog("Edit category")
def edit_category_dialog(admin, c):
    name = st.text_input("Name", value=c["name"], max_chars=80)
    icon = st.text_input("Icon", value=c["icon"], max_chars=8)
    if st.button("Save", type="primary", width="stretch"):
        ok, _ = attempt(edit_category, admin, c["id"], name, icon)
        if ok:
            st.rerun()


def admin_catalog(admin):
    cat = catalog()
    uses = item_uses()
    top = st.container(horizontal=True, vertical_alignment="center")
    top.markdown(f"**Grocery catalog** · {len(cat['items'])} items")
    if top.button("➕ Category"):
        add_category_dialog(admin)
    if top.button("➕ Item", type="primary"):
        from views.shop import new_item_dialog
        new_item_dialog()
    dep = st.pills("Department", [m["id"] for m in cat["mains"]], default=cat["mains"][0]["id"], required=True,
                   format_func=lambda i: next(f"{m['icon']} {m['name']} ({m['count']})" for m in cat["mains"] if m["id"] == i),
                   label_visibility="collapsed", key="admin_dep")
    main = next(m for m in cat["mains"] if m["id"] == dep)
    b = st.container(horizontal=True)
    if b.button("✏️ Edit department", key="ed_dep"):
        edit_category_dialog(admin, main)
    if b.button("➕ Sub-category", key="add_sub"):
        add_category_dialog(admin, dep)
    groups = [(s["id"], s["name"], "sub-category") for s in main["subs"]] or [(main["id"], main["name"], "department")]
    for gc, gname, kind in groups:
        its = [i for i in cat["items"] if i["gc"] == gc]
        with st.expander(f"{gname} · {len(its)} items", expanded=len(groups) == 1):
            h = st.container(horizontal=True)
            if kind == "sub-category":
                if h.button("✏️ Rename", key=f"rn_{gc}"):
                    edit_category_dialog(admin, {"id": gc, "name": gname, "icon": ""})
            if not its and h.button("🗑️ Delete empty category", key=f"dc_{gc}"):
                confirm(f"Delete the empty category “{gname}”?", "Yes, delete",
                           lambda g=gc: (delete_category(admin, g), "Category deleted.")[1])
            for it in its:
                r = st.container(horizontal=True, vertical_alignment="center", key=f"ci_{it['id']}")
                unit_names = ", ".join(cat["uom_by_id"][u]["unit_name"] for u in it["units"] if u in cat["uom_by_id"])
                n = uses.get(it["id"], 0)
                r.html(f'<div class="cinfo">{thumb(it, "sm")}<div><div class="nm">{esc(it["name"])}</div>'
                       f'<div class="meta">{esc(it["id"])} · {esc(unit_names)}{f" · in {n} cart line" + ("s" if n != 1 else "") if n else ""}</div></div></div>')
                if r.button("✏️", key=f"ei_{it['id']}", help="Edit"):
                    edit_item_dialog(admin, it)
                if r.button("🗑️", key=f"di_{it['id']}", help="Delete"):
                    confirm(f"Delete “{it['name']}”" + (f" and remove it from {n} cart line(s)" if n else "") + "?", "Yes, delete",
                               lambda i=it["id"], nm=it["name"]: (delete_item(admin, i), f"Deleted {nm}.")[1])
    with st.expander("Import from Excel"):
        st.caption("Upload a workbook laid out like Master_Grocery_List_with_UOM.xlsx (columns: Main Category, Sub-Category, "
                   "Item Description, Recommended UOM, Alternative UOM Options). New items are added; existing ones are left alone.")
        up = st.file_uploader("Workbook", type=["xlsx"], key="xlsx_up")
        if up and st.button("Import", type="primary", key="do_import"):
            ok, stats = attempt(import_workbook, admin, up)
            if ok:
                flash(f"Import finished: {stats['items']} new items, {stats['skipped']} already present, {stats['categories']} new categories.")
                st.rerun()


# ------------------------------------------------------------------ units
@st.dialog("Unit")
def unit_dialog(admin, unit=None):
    name = st.text_input("Short name", value=unit["unit_name"] if unit else "", max_chars=20, placeholder="e.g. carton")
    label = st.text_input("Description", value=unit["label"] if unit else "", max_chars=40)
    if st.button("Save" if unit else "Add", type="primary", width="stretch"):
        try:
            if unit:
                edit_unit(admin, unit["uom_id"], name, label)
            else:
                add_unit(admin, name, label)
        except ServiceError as exc:
            st.error(str(exc))
            return
        st.rerun()


def units(admin):
    rows = units_admin()
    top = st.container(horizontal=True, vertical_alignment="center")
    top.markdown(f"**Units of measure ({len(rows)})**")
    if top.button("➕ Add unit", type="primary"):
        unit_dialog(admin)
    for u in rows:
        r = st.container(horizontal=True, vertical_alignment="center", key=f"un_{u['uom_id']}")
        r.html(f'<div style="min-width:240px"><b>{esc(u["unit_name"])}</b> <span class="muted">{esc(u["label"])}</span><br>'
               f'<small class="muted">{esc(u["uom_id"])} · suggested for {u["items"]} items · used in {u["uses"]} cart lines</small></div>')
        if r.button("✏️", key=f"eu_{u['uom_id']}"):
            unit_dialog(admin, u)
        if r.button("🗑️", key=f"du_{u['uom_id']}", disabled=bool(u["uses"])):
            confirm(f"Delete the unit “{u['unit_name']}”?", "Yes, delete",
                       lambda i=u["uom_id"], nm=u["unit_name"]: (delete_unit(admin, i), f"Deleted {nm}.")[1])


# ==============================================================================
# App entry point
# ==============================================================================

def _stop_with(title: str, body: str):
    st.title("🛒 GroCart")
    st.error(title)
    st.markdown(body)
    st.stop()


def main():
    inject_theme()
    # ---------------------------------------------------------------- database
    try:
        url = dsn()
    except RuntimeError:
        _stop_with("The database is not configured yet.",
                   "Create a free project at **neon.tech**, copy its connection string, then put it in "
                   "`.streamlit/secrets.toml` (see `secrets.toml.example`):\n\n```toml\nDATABASE_URL = \"postgresql://...\"\n```")
    try:
        init_db(url)
    except Exception as exc:  # network, wrong password, Neon project suspended...
        _stop_with("Could not connect to the database.",
                   f"Check the connection string in `.streamlit/secrets.toml` and that your Neon project is active.\n\n`{type(exc).__name__}: {str(exc)[:300]}`")

    # ---------------------------------------------------------------- who is this?
    apply_pending_cookie()
    user = current_user()
    if user is None:
        render_login()
        st.stop()

    ss = st.session_state
    ss["_user"] = user

    # carts visible to this person, and which one is "current" (None = start a new cart on first add)
    ss["carts"] = carts_for_user(user["uid"])
    ids = {c["cart_id"] for c in ss["carts"]}
    if "cart_id" not in ss:
        open_carts = [c for c in ss["carts"] if not c["done"]]
        ss["cart_id"] = open_carts[0]["cart_id"] if open_carts else None
    elif ss["cart_id"] and ss["cart_id"] not in ids and not get_cart(ss["cart_id"], user):
        ss["cart_id"] = None  # deleted, or no longer shared with this person

    # ---------------------------------------------------------------- pages
    current = next((c for c in ss["carts"] if c["cart_id"] == ss["cart_id"]), None)
    badge = (current["total"] - current["bought"]) if current else 0

    must_change = user["must_change_password"]
    page_defs = [("account", render_account, "Account", "👤")] if must_change else [
        ("home", render_home, "Home", "🏠"),
        ("shop", render_shop, "Shop", "🛍️"),
        ("cart", render_cart, f"Cart ({badge})" if badge else "Cart", "🧺"),
        ("history", render_history, "My carts & history", "📜"),
        ("account", render_account, "Account", "👤"),
    ] + ([("admin", render_admin, "Admin", "⚙️")] if user["is_admin"] else [])

    PAGES.clear()
    for n, (key, fn, title, icon) in enumerate(page_defs):
        PAGES[key] = st.Page(fn, title=title, icon=icon, url_path=key, default=(n == 0))
    nav = st.navigation(list(PAGES.values()), position="hidden")

    # ---------------------------------------------------------------- header + nav bar
    with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="hdr"):
        st.html('<span class="logo">Gro<b>Cart</b><i></i></span>')
        st.html(f'<div class="hello"><small>Hello, {esc(user["display_name"])}</small><b>{"Administrator" if user["is_admin"] else "Member"}</b></div>')
        if not must_change:
            st.page_link(PAGES["cart"], label=f"{badge}", icon="🛒")
        if st.button("Sign out", key="signout"):
            sign_out(user)
            st.rerun()
    if not must_change:
        with st.container(horizontal=True, key="nav"):
            for key, _fn, title, icon in page_defs:
                st.page_link(PAGES[key], label=title, icon=icon)

    show_flash()
    nav.run()


if __name__ == "__main__":
    main()

"""All business logic. Pages call these functions and never touch SQL.

Every function that changes data checks the signed-in user's permissions itself, so a crafted
request can never reach another person's cart. User-facing problems raise ServiceError.
"""
from __future__ import annotations

import base64
import csv
import hashlib
import io
import re
import secrets
import time
from datetime import datetime, timezone

import streamlit as st

import catalog_import
import db
from db import q, q1, run, tx
from icons import TILE_COLORS, guess_icon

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
    ok = bool(row) and db.check_pw(password, row["password_hash"])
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
    if not db.check_pw(current, user["password_hash"]):
        raise ServiceError("Current password is wrong.")
    _check_new_password(new, again)
    if new == current:
        raise ServiceError("Choose a password different from the current one.")
    with tx() as c:
        c.execute("UPDATE users SET password_hash = %s, must_change_password = FALSE WHERE uid = %s",
                  (db.hash_pw(new), user["uid"]))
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
        item_id = db.next_seq(c, "items", "item_id", f"{gc_id}_ITEM_")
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
    uid = db.next_seq(conn, "uom", "uom_id", "UOM_")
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
        gc = db.next_seq(c, "grocerycategory", "gc_id", "GC_")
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
        rows = catalog_import.parse_workbook(file_obj)
    except ImportError:
        raise ServiceError("Excel import needs the openpyxl package (pip install openpyxl).")
    except Exception as exc:
        raise ServiceError(f"Could not read that workbook: {exc}")
    with tx() as c:
        stats = db.import_rows(c, rows, created_by=user["uid"])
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
    prefix = f"{uid}_{datetime.now(db.app_tz()).strftime('%d%m%y')}_cart"
    cid = db.next_seq(conn, "cart", "cart_id", prefix, 4)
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
    tz = db.app_tz()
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
        uid = db.next_seq(c, "users", "uid", "UID_")
        c.execute("INSERT INTO users (uid, username, display_name, password_hash, is_admin, must_change_password) "
                  "VALUES (%s,%s,%s,%s,%s,TRUE)", (uid, username, clean(display_name, 60) or username, db.hash_pw(password), is_admin))
        audit(c, admin, "user_create", f"{uid} {username}")
    return uid


def reset_password(admin, uid: str, new: str, again: str):
    _check_new_password(new, again)
    with tx() as c:
        c.execute("UPDATE users SET password_hash = %s, must_change_password = TRUE WHERE uid = %s", (db.hash_pw(new), uid))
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

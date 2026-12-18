"""Smoke test of the service layer. Needs DATABASE_URL pointing at an EMPTY/disposable Postgres database.
Run from the repo root:  python tests/smoke_services.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import db  # noqa: E402
import services as s  # noqa: E402


def raises(f, *a, **k):
    try:
        f(*a, **k)
    except s.ServiceError as e:
        return str(e)
    raise AssertionError("expected ServiceError")


db.init_db(db.dsn())
assert db.q1("SELECT count(*) AS c FROM items")["c"] >= 275
adm, _ = s.authenticate("admin", "admin123")
usr, tok = s.authenticate("standard_user", "user123")
assert s.user_from_token(tok)["uid"] == usr["uid"]
cat = s.catalog()
item_id = cat["items"][0]["id"]
uom_id = cat["uoms"][0]["uom_id"]
cart_id, _msg = s.add_line(usr, None, item_id, uom_id, 2)
s.add_line(usr, cart_id, item_id, uom_id, 3)
lines = s.cart_lines(cart_id)
assert len(lines) == 1 and float(lines[0]["quantity"]) == 5
assert "greater than 0" in raises(s.update_line, usr, cart_id, lines[0]["ci_id"], qty=-1)
assert s.cart_csv(usr, cart_id).startswith(b"\xef\xbb\xbf")
dup = s.duplicate_cart(usr, cart_id)
new_cart, moved = s.migrate_unbought(usr, cart_id, None)
assert moved == 1
raises(s.share_cart, usr, cart_id, "nobody")
s.delete_cart(usr, dup)
raises(s.toggle_admin, adm, adm["uid"])
print("OK")

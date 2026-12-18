"""GroCart - multi-user grocery cart manager (Streamlit + Neon Postgres).

Run locally:   streamlit run streamlit_app.py
"""
import streamlit as st

st.set_page_config(page_title="GroCart", page_icon="🛒", layout="wide", initial_sidebar_state="collapsed")

import auth  # noqa: E402
import db  # noqa: E402
import services  # noqa: E402
import theme  # noqa: E402
import ui  # noqa: E402
from views import account, admin, cart, history, home, login, shop  # noqa: E402

theme.inject()


def _stop_with(title: str, body: str):
    st.title("🛒 GroCart")
    st.error(title)
    st.markdown(body)
    st.stop()


# ---------------------------------------------------------------- database
try:
    url = db.dsn()
except RuntimeError:
    _stop_with("The database is not configured yet.",
               "Create a free project at **neon.tech**, copy its connection string, then put it in "
               "`.streamlit/secrets.toml` (see `secrets.toml.example`):\n\n```toml\nDATABASE_URL = \"postgresql://...\"\n```")
try:
    db.init_db(url)
except Exception as exc:  # network, wrong password, Neon project suspended...
    _stop_with("Could not connect to the database.",
               f"Check the connection string in `.streamlit/secrets.toml` and that your Neon project is active.\n\n`{type(exc).__name__}: {str(exc)[:300]}`")

# ---------------------------------------------------------------- who is this?
auth.apply_pending_cookie()
user = auth.current_user()
if user is None:
    login.render()
    st.stop()

ss = st.session_state
ss["_user"] = user

# carts visible to this person, and which one is "current" (None = start a new cart on first add)
ss["carts"] = services.carts_for_user(user["uid"])
ids = {c["cart_id"] for c in ss["carts"]}
if "cart_id" not in ss:
    open_carts = [c for c in ss["carts"] if not c["done"]]
    ss["cart_id"] = open_carts[0]["cart_id"] if open_carts else None
elif ss["cart_id"] and ss["cart_id"] not in ids and not services.get_cart(ss["cart_id"], user):
    ss["cart_id"] = None  # deleted, or no longer shared with this person

# ---------------------------------------------------------------- pages
current = next((c for c in ss["carts"] if c["cart_id"] == ss["cart_id"]), None)
badge = (current["total"] - current["bought"]) if current else 0

must_change = user["must_change_password"]
page_defs = [("account", account.render, "Account", "👤")] if must_change else [
    ("home", home.render, "Home", "🏠"),
    ("shop", shop.render, "Shop", "🛍️"),
    ("cart", cart.render, f"Cart ({badge})" if badge else "Cart", "🧺"),
    ("history", history.render, "My carts & history", "📜"),
    ("account", account.render, "Account", "👤"),
] + ([("admin", admin.render, "Admin", "⚙️")] if user["is_admin"] else [])

ui.PAGES.clear()
for n, (key, fn, title, icon) in enumerate(page_defs):
    ui.PAGES[key] = st.Page(fn, title=title, icon=icon, url_path=key, default=(n == 0))
nav = st.navigation(list(ui.PAGES.values()), position="hidden")

# ---------------------------------------------------------------- header + nav bar
with st.container(horizontal=True, vertical_alignment="center", horizontal_alignment="distribute", key="hdr"):
    st.html('<span class="logo">Gro<b>Cart</b><i></i></span>')
    st.html(f'<div class="hello"><small>Hello, {ui.esc(user["display_name"])}</small><b>{"Administrator" if user["is_admin"] else "Member"}</b></div>')
    if not must_change:
        st.page_link(ui.PAGES["cart"], label=f"{badge}", icon="🛒")
    if st.button("Sign out", key="signout"):
        auth.sign_out(user)
        st.rerun()
if not must_change:
    with st.container(horizontal=True, key="nav"):
        for key, _fn, title, icon in page_defs:
            st.page_link(ui.PAGES[key], label=title, icon=icon)

ui.show_flash()
nav.run()

from datetime import datetime

import streamlit as st

import db
import services
import ui
from ui import esc


def cart_card(c: dict, cat: dict, scope: str):
    icons = "".join(ui.thumb(cat["by_id"].get(i), "xs") for i in c["preview"])
    more = f'<span class="muted">+{c["total"] - len(c["preview"])}</span>' if c["total"] > len(c["preview"]) else ""
    state = (ui.pill("All bought", "ok") if c["done"] else ui.pill("Empty") if c["total"] == 0
             else ui.pill(f"{c['total'] - c['bought']} to buy", "orange"))
    by = f" · by {esc(c['owner_display'])}" if not c["is_owner"] else ""
    shared = " · 👥 shared" if c["members"] else ""
    with st.container(border=True):
        st.html(f'<div class="cc"><div style="display:flex;justify-content:space-between;gap:8px"><span class="t">{esc(c["title"] or "Grocery cart")}</span>{state}</div>'
                f'<div class="muted" style="font-size:.78rem">{esc(c["cart_id"])}<br>{ui.fmt_dt(c["created_at"])}{by}{shared}</div>'
                f'<div class="icons">{icons}{more}</div>{ui.progress_bar(c["bought"], c["total"])}'
                f'<div class="muted" style="font-size:.78rem">{c["bought"]} of {c["total"]} bought</div></div>')
        if st.button("Open cart", key=f"open_{scope}_{c['cart_id']}", width="stretch"):
            st.session_state["cart_id"] = c["cart_id"]
            ui.go("cart")


def _cards(carts, cat, scope):
    cols = st.columns(3, gap="small")
    for n, c in enumerate(carts):
        with cols[n % 3]:
            cart_card(c, cat, scope)


def render():
    user, ss = ui.me(), st.session_state
    cat = services.catalog()
    carts = ss["carts"]
    mine = [c for c in carts if c["is_owner"] and not c["done"]]
    shared = [c for c in carts if not c["is_owner"] and not c["done"]]
    done = [c for c in carts if c["done"]][:3]
    pending = sum(c["total"] - c["bought"] for c in mine)
    hour = datetime.now(db.app_tz()).hour
    hello = "Good morning" if hour < 12 else "Good afternoon" if hour < 18 else "Good evening"
    st.html(f'<div class="page"><div class="hero"><h1>{hello}, {esc(user["display_name"])}</h1><p>'
            + (f"You have {pending} item{'' if pending == 1 else 's'} still to buy across your carts."
               if pending else "Nothing left to buy. Start a new list whenever you are ready.") + '</p></div></div>')

    c1, c2, c3 = st.columns(3)
    if c1.button("🛒 Start a new cart", type="primary", width="stretch"):
        ss["cart_id"] = None
        ui.go("shop")
    if ss.get("cart_id") and c2.button("🧺 Continue current cart", width="stretch"):
        ui.go("cart")
    if c3.button("📜 Previous carts", width="stretch"):
        ui.go("history")

    st.subheader("Your open carts")
    if mine:
        _cards(mine, cat, "mine")
    else:
        st.info("No open carts. Start a new one to build your next shopping list.")
    if shared:
        st.subheader("Shared with you")
        _cards(shared, cat, "shared")

    again = services.frequent_items(user["uid"], 10)
    if again:
        st.subheader("Buy it again")
        with st.container(horizontal=True, key="again"):
            for item_id in again:
                it = cat["by_id"].get(item_id)
                if not it:
                    continue
                with st.container():
                    st.html(f'<div style="text-align:center">{ui.thumb(it, "md")}</div>')
                    label = it["name"] if len(it["name"]) <= 16 else it["name"][:15] + "…"
                    if st.button(label, key=f"again_{item_id}", help=it["name"], width="stretch"):
                        ss["pending_add"] = item_id
                        ui.go("shop")
    if done:
        st.subheader("Recently completed")
        _cards(done, cat, "done")

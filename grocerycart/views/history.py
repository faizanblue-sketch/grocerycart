import streamlit as st

import services
import ui
from ui import esc, qty


def render():
    user, ss = ui.me(), st.session_state
    cat = services.catalog()
    carts = ss["carts"]
    st.html('<div class="page"><h2 style="margin:0">📜 My carts &amp; history</h2></div>')
    c1, c2 = st.columns([2, 3], vertical_alignment="center")
    needle = c1.text_input("Filter", placeholder="Filter by name, ID or item…", label_visibility="collapsed", icon=":material/search:").strip().lower()
    which = c2.pills("Show", ["all", "open", "done"], default="all", required=True, label_visibility="collapsed",
                     format_func=lambda k: {"all": f"All ({len(carts)})", "open": "Open", "done": "Completed"}[k])
    items = services.history_items([c["cart_id"] for c in carts])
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
        with st.expander(f"{status} {c['title'] or 'Grocery cart'} · {ui.fmt_day(c['created_at'])} · {c['bought']}/{c['total']} bought"):
            st.caption(f"{c['cart_id']}" + ("" if c["is_owner"] else f" · by {c['owner_display']}") + (" · 👥 shared" if c["members"] else ""))
            b1, b2, b3, b4 = st.columns(4)
            if b1.button("Open cart", type="primary", key=f"h_open_{c['cart_id']}", width="stretch"):
                ss["cart_id"] = c["cart_id"]
                ui.go("cart")
            if b2.button("🔁 Buy again", key=f"h_dup_{c['cart_id']}", width="stretch"):
                ok, new_id = ui.attempt(services.duplicate_cart, user, c["cart_id"])
                if ok:
                    ss["cart_id"] = new_id
                    ui.flash("Copied every item into a fresh cart.")
                    ui.go("cart")
            b3.download_button("📥 CSV", data=lambda cid=c["cart_id"]: services.cart_csv(user, cid), file_name=f"{c['cart_id']}.csv",
                               mime="text/csv", key=f"h_csv_{c['cart_id']}", width="stretch", on_click="ignore")
            if (c["is_owner"] or user["is_admin"]) and b4.button("🗑️ Delete", key=f"h_del_{c['cart_id']}", width="stretch"):
                ui.confirm(f"Delete cart {c['cart_id']} and all its items?", "Yes, delete",
                           lambda cid=c["cart_id"]: (services.delete_cart(user, cid), "Cart deleted.")[1])
            rows = "".join(
                f'<div style="display:flex;gap:10px;align-items:center;padding:5px 0;border-bottom:1px dashed #eee;{"opacity:.55;text-decoration:line-through;" if l["is_bought"] else ""}">'
                f'{ui.thumb(cat["by_id"].get(l["item_id"]), "xs")}<span style="flex:1">{esc(cat["by_id"].get(l["item_id"], {}).get("name", "?"))}'
                f'{" <small>· " + esc(l["brand_name"]) + "</small>" if l["brand_name"] else ""}</span><b>{qty(l["quantity"])} {esc(l["unit_name"])}</b></div>'
                for l in lines)
            st.html(rows or '<span class="muted">No items.</span>')
    if not carts:
        st.info("No carts yet. Start your first one from the Shop.")
    elif not shown:
        st.info("No carts match.")

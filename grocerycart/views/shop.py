"""Shop: browse the catalog Amazon-style and add items to the selected cart."""
import streamlit as st

import services
import ui
from ui import esc, qty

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
    user, ss = ui.me(), st.session_state
    cat = services.catalog()
    item = cat["by_id"].get(item_id)
    if not item:
        st.warning("That item no longer exists.")
        return
    cart_id = ss.get("cart_id")
    st.html(f'<div style="display:flex;gap:12px;align-items:center">{ui.thumb(item, "md")}'
            f'<div><div style="font-weight:700;font-size:1.1rem">{esc(item["name"])}</div>'
            f'<div class="muted" style="font-size:.85rem">{esc(item["sub"])}</div></div></div>')
    if cart_id:
        here = [l for l in services.cart_lines(cart_id) if l["item_id"] == item_id]
        if here:
            st.info("Already in this cart: " + ", ".join(
                f"{qty(l['quantity'])} {cat['uom_by_id'][l['uom_id']]['unit_name']}" + (f" ({l['brand_name']})" if l["brand_name"] else "")
                for l in here) + ". Adding the same unit and brand increases that line.")
    c1, c2 = st.columns(2)
    amount = c1.number_input("Quantity", min_value=0.1, max_value=100000.0, value=1.0, step=0.5, format="%g")
    unit = c2.selectbox("Unit", _unit_options(item, cat), format_func=lambda u: cat["uom_by_id"][u]["unit_name"])
    brand = st.selectbox("Brand / variety (optional)", services.brands(), index=None, accept_new_options=True,
                         placeholder="e.g. Tilda, Almarai")
    note = st.text_input("Note (optional)", max_chars=140, placeholder="e.g. ripe ones, large size")
    if st.button("Add to cart", type="primary", width="stretch"):
        try:
            new_id, msg = services.add_line(user, cart_id, item_id, unit, amount, brand or "", note)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        ss["cart_id"] = new_id
        ui.flash(msg)
        st.rerun()


@st.dialog("Add a new grocery item")
def new_item_dialog(prefill: str = ""):
    user = ui.me()
    cat = services.catalog()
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
            item_id = services.add_item(user, gc, name, units, icon, pic.getvalue() if pic else None)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        st.session_state["pending_add"] = item_id
        ui.flash(f"Added “{name.strip()}” to the catalog.")
        st.rerun()


def render():
    user, ss = ui.me(), st.session_state
    cat = services.catalog()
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
        freq = services.frequent_items(user["uid"])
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
    lines = services.cart_lines(cart_id) if cart_id else []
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
            ui.go("cart")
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
                st.html(f'{ui.thumb(it, "lg", main_color)}<div class="prod-body">{badge}'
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

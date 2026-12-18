"""Cart page: shopping mode, tick items off, edit quantities, live updates from other people."""
from functools import partial

import streamlit as st

import services
import ui
from ui import esc, qty


# ------------------------------------------------------------ widget callbacks (run before the page reruns)
def _cb_tick(cart_id, ci, key):
    ui.attempt(services.update_line, ui.me(), cart_id, ci, bought=st.session_state[key])


def _cb_qty(cart_id, ci, key):
    value = st.session_state[key]
    if value is not None:
        ui.attempt(services.update_line, ui.me(), cart_id, ci, qty=value)


def _cb_unit(cart_id, ci, key):
    ui.attempt(services.update_line, ui.me(), cart_id, ci, uom_id=st.session_state[key])


def _delete(cart_id, ci, name):
    ok, _ = ui.attempt(services.remove_line, ui.me(), cart_id, ci)
    if ok:
        ui.flash(f"Removed {name}", "🗑️")


@st.dialog("Edit item")
def edit_dialog(cart_id: str, line: dict, name: str):
    st.subheader(name)
    brand = st.text_input("Brand / variety", value=line["brand_name"], max_chars=60)
    note = st.text_input("Note", value=line["note"], max_chars=140)
    if st.button("Save", type="primary", width="stretch"):
        try:
            services.update_line(ui.me(), cart_id, line["ci_id"], brand=brand, note=note)
        except services.ServiceError as exc:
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
            new_id, moved = services.migrate_unbought(ui.me(), cart_id, target)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        st.session_state["cart_id"] = new_id
        ui.flash(f"Moved {moved} unbought item(s) to {new_id}.")
        st.rerun()


@st.fragment(run_every=8)
def _watch(cart_id: str, seen: int):
    """Quietly checks whether somebody else changed this cart and reloads the page if so."""
    version = services.cart_version(cart_id)
    if version is not None and version != seen:
        st.rerun()


def _empty():
    st.html('<div class="page"><div class="card" style="text-align:center;padding:36px"><div style="font-size:3rem">🧺</div>'
            '<h2>No cart selected</h2><p class="muted">Start shopping and your cart is created with the first item.</p></div></div>')
    c1, c2 = st.columns(2)
    if c1.button("🛒 Start shopping", type="primary", width="stretch"):
        st.session_state["cart_id"] = None
        ui.go("shop")
    if c2.button("📜 Open an earlier cart", width="stretch"):
        ui.go("history")


def _row(cart_id, l, item, cat, bought):
    ci = l["ci_id"]
    unit = cat["uom_by_id"].get(l["uom_id"], {}).get("unit_name", "")
    meta = [f"🏷️ {esc(l['brand_name'])}" if l["brand_name"] else "", esc(item["sub"] if item else ""),
            f"📝 {esc(l['note'])}" if l["note"] else ""]
    if bought and l["bought_name"]:
        meta.append(f"✓ by {esc(l['bought_name'])}")
    elif l["added_name"] and l["added_name"] != ui.me()["display_name"]:
        meta.append(f"added by {esc(l['added_name'])}")
    name = item["name"] if item else "(removed item)"
    with st.container(horizontal=True, vertical_alignment="center", key=f"row_{ci}"):
        tk = f"tick_{ci}_{bought}"
        st.checkbox("Bought", value=bought, key=tk, label_visibility="collapsed", on_change=_cb_tick, args=(cart_id, ci, tk))
        st.html(f'<div class="cinfo {"done" if bought else ""}">{ui.thumb(item, "sm")}<div><div class="nm">{esc(name)}</div>'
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


def render():
    user, ss = ui.me(), st.session_state
    cart = services.get_cart(ss.get("cart_id"), user)
    if not cart:
        return _empty()
    cart_id, manage = cart["cart_id"], services.can_manage(cart, user)
    cat = services.catalog()
    lines = services.cart_lines(cart_id)
    members = services.cart_members(cart_id)
    pend = [l for l in lines if not l["is_bought"]]
    done = [l for l in lines if l["is_bought"]]
    _watch(cart_id, cart["version"])

    st.html(f'<div class="page"><div style="display:flex;justify-content:space-between;align-items:baseline;gap:10px;flex-wrap:wrap">'
            f'<h2 style="margin:0">🧺 {esc(cart["title"] or "Shopping cart")}</h2>'
            f'<span class="pill blue">{len(done)} of {len(lines)} bought</span></div>{ui.progress_bar(len(done), len(lines))}'
            f'<div class="muted" style="font-size:.8rem">{esc(cart_id)} · {esc(cart["owner_display"])} · {ui.fmt_dt(cart["created_at"])}</div></div>')

    left, right = st.columns([2.2, 1], gap="medium")
    with left:
        if st.button("➕ Add more items", type="primary", key="add_more"):
            ss["cart_id"] = cart_id
            ui.go("shop")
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
                ui.confirm("Mark every item in this cart as bought?", "Yes, mark all",
                           partial(services.set_all_bought, user, cart_id, True), danger=False)
            if st.button("➡️ Move unbought items", width="stretch", disabled=not pend, key="migrate"):
                migrate_dialog(cart_id)
            if st.button("🔁 Buy again (copy to a new cart)", width="stretch", key="dup"):
                ok, new_id = ui.attempt(services.duplicate_cart, user, cart_id)
                if ok:
                    ss["cart_id"] = new_id
                    ui.flash("Copied every item into a fresh cart.")
                    st.rerun()
            st.download_button("📥 Export CSV", data=lambda: services.cart_csv(user, cart_id), file_name=f"{cart_id}.csv",
                               mime="text/csv", width="stretch", on_click="ignore", key="csv")
            with st.popover("✏️ Rename cart", width="stretch"):
                title = st.text_input("Cart name", value=cart["title"], max_chars=80, placeholder="e.g. Weekend BBQ")
                if st.button("Save name", type="primary", key="rename"):
                    ok, _ = ui.attempt(services.rename_cart, user, cart_id, title)
                    if ok:
                        st.rerun()
            with st.popover(f"👥 Share ({len(members)})", width="stretch"):
                for m in members:
                    c1, c2 = st.columns([3, 1], vertical_alignment="center")
                    c1.write(m["display_name"])
                    if (manage or m["uid"] == user["uid"]) and c2.button("✕", key=f"unshare_{m['uid']}", help="Remove"):
                        ok, _ = ui.attempt(services.unshare_cart, user, cart_id, m["uid"])
                        if ok:
                            if m["uid"] == user["uid"] and not user["is_admin"]:
                                ss["cart_id"] = None
                                ui.go("home")
                            st.rerun()
                if not members:
                    st.caption("Only you can see this cart.")
                if manage:
                    who = st.text_input("Their user name", key="share_who")
                    if st.button("Share", key="share_btn"):
                        ok, name = ui.attempt(services.share_cart, user, cart_id, who)
                        if ok:
                            ui.flash(f"Shared with {name}. They can add and tick off items.")
                            st.rerun()
                    st.caption("Changes appear within a few seconds.")
            if manage and st.button("🗑️ Delete this cart", width="stretch", key="del_cart"):
                def after():
                    ss["cart_id"] = None
                ui.confirm(f"Delete cart {cart_id} and all its items? This cannot be undone.", "Yes, delete",
                           lambda: (services.delete_cart(user, cart_id), after(), "Cart deleted.")[2])

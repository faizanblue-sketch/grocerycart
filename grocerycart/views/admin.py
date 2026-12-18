"""Administrator area."""
from functools import partial

import pandas as pd
import streamlit as st

import services
import ui
from ui import esc

SECTIONS = {"overview": "📊 Overview", "users": "👥 Users", "carts": "🛒 All carts", "catalog": "🗂️ Catalog", "units": "⚖️ Units"}


def render():
    user = ui.me()
    if not user["is_admin"]:
        st.error("Administrators only.")
        return
    st.html('<div class="page"><h2 style="margin:0">Admin</h2></div>')
    section = st.pills("Section", list(SECTIONS), default="overview", required=True, format_func=SECTIONS.get,
                       label_visibility="collapsed", key="admin_section")
    {"overview": overview, "users": users, "carts": carts, "catalog": catalog, "units": units}[section](user)


# ------------------------------------------------------------------ overview
def overview(user):
    s = services.stats()
    cols = st.columns(5)
    for col, (label, value, note) in zip(cols, [
            ("Users", s["users"], f"{s['active']} active"), ("Carts", s["carts"], f"{s['shared']} shared"),
            ("Cart lines", s["lines"], f"{round(s['bought'] / s['lines'] * 100) if s['lines'] else 0}% bought"),
            ("Catalog items", s["items"], ""), ("Departments", s["cats"], f"{s['subs']} sub-categories")]):
        col.metric(label, value, note or None, delta_color="off", border=True)
    a, b = st.columns(2)
    per_user = services.per_user_stats()
    with a.container(border=True):
        st.markdown("**Carts per user**")
        if per_user:
            st.bar_chart(pd.DataFrame({"carts": [u["carts"] for u in per_user]}, index=[u["display_name"] for u in per_user]),
                         horizontal=True, color="#FF9900", height=260)
    top = services.top_items()
    with b.container(border=True):
        st.markdown("**Most added items**")
        if top:
            st.bar_chart(pd.DataFrame({"added": [t["n"] for t in top]}, index=[f"{t['icon']} {t['item_name']}" for t in top]),
                         horizontal=True, color="#FF9900", height=260)
        else:
            st.caption("No cart activity yet.")
    st.markdown("**Recent activity**")
    act = services.recent_activity()
    st.dataframe(pd.DataFrame([{"When": ui.fmt_dt(r["ts"]), "Who": r["username"] or "–", "Action": r["action"], "Detail": r["detail"]}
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
            uid = services.create_user(admin, username, pw, display, role == "Administrator")
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        ui.flash(f"Created {username.strip()} ({uid}).")
        st.rerun()


@st.dialog("Reset password")
def reset_dialog(admin, target):
    st.write(f"New password for **{target['username']}**")
    new = st.text_input("New password", type="password", autocomplete="new-password")
    again = st.text_input("Re-enter new password", type="password", autocomplete="new-password")
    st.caption("The user is signed out everywhere and must choose their own password at the next sign-in.")
    if st.button("Reset password", type="primary", width="stretch"):
        try:
            services.reset_password(admin, target["uid"], new, again)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        ui.flash("Password reset.")
        st.rerun()


def users(admin):
    people = services.list_users()
    top = st.container(horizontal=True, vertical_alignment="center")
    top.markdown(f"**Users ({len(people)})**")
    if top.button("➕ Create user", type="primary"):
        create_user_dialog(admin)
    for u in people:
        status = ("🟢 Active" if u["is_active"] else "⛔ Disabled") + (" · must change password" if u["must_change_password"] else "")
        with st.expander(f"{'🛡️' if u['is_admin'] else '👤'} {u['display_name']} · {u['username']} · {status}"):
            st.caption(f"{u['uid']} · {'Administrator' if u['is_admin'] else 'Standard user'} · {u['carts']} carts · "
                       f"last sign-in {ui.fmt_dt(u['last_login'])}")
            b = st.container(horizontal=True)
            if b.button("🔑 Reset password", key=f"rp_{u['uid']}"):
                reset_dialog(admin, u)
            if u["uid"] != admin["uid"]:
                if b.button("⏸ Disable" if u["is_active"] else "▶ Enable", key=f"tg_{u['uid']}"):
                    ui.confirm(f"{'Disable' if u['is_active'] else 'Enable'} the account “{u['username']}”?", "Yes",
                               partial(services.toggle_active, admin, u["uid"]), danger=False)
                if b.button("⬇ Make user" if u["is_admin"] else "⬆ Make admin", key=f"rl_{u['uid']}"):
                    ui.confirm(f"Make “{u['username']}” {'a standard user' if u['is_admin'] else 'an administrator'}?", "Yes",
                               partial(services.toggle_admin, admin, u["uid"]), danger=False)
                if b.button("🗑️ Delete", key=f"dl_{u['uid']}"):
                    ui.confirm(f"Permanently delete “{u['username']}” and all {u['carts']} of their carts?", "Yes, delete",
                               partial(services.delete_user, admin, u["uid"]))


# ------------------------------------------------------------------ all carts
def carts(admin):
    st.markdown("**Carts by user**")
    for u in services.list_users():
        owned = services.all_carts_of(u["uid"])
        with st.expander(f"{u['display_name']} ({u['username']}) · {len(owned)} cart{'' if len(owned) == 1 else 's'}"):
            if not owned:
                st.caption("No carts.")
            for c in owned:
                left = c["total"] - c["bought"]
                row = st.container(horizontal=True, vertical_alignment="center", key=f"ac_{c['cart_id']}")
                row.html(f'<div style="min-width:200px"><b>{esc(c["title"] or "Grocery cart")}</b><br><small class="muted">{esc(c["cart_id"])} · '
                         f'{ui.fmt_dt(c["created_at"])}</small></div>'
                         + (ui.pill("All bought", "ok") if c["done"] else ui.pill(f"{left} to buy", "orange")) + f' <small>{c["bought"]}/{c["total"]}</small>')
                if row.button("View / edit", key=f"av_{c['cart_id']}"):
                    st.session_state["cart_id"] = c["cart_id"]
                    ui.go("cart")
                if left and row.button("Move unbought", key=f"am_{c['cart_id']}"):
                    move_dialog(admin, c, [o for o in owned if o["cart_id"] != c["cart_id"]])
                if row.button("🗑️", key=f"ad_{c['cart_id']}", help="Delete cart"):
                    ui.confirm(f"Delete cart {c['cart_id']} and all its items?", "Yes, delete",
                               lambda cid=c["cart_id"]: (services.delete_cart(admin, cid), "Cart deleted.")[1])


@st.dialog("Move unbought items")
def move_dialog(admin, cart, others):
    names = {o["cart_id"]: f"{o['title'] or 'Cart'} · {o['cart_id']}" for o in others}
    target = st.selectbox("Move to", [None] + list(names), format_func=lambda i: "A brand new cart" if i is None else names[i])
    if st.button("Move items", type="primary", width="stretch"):
        try:
            new_id, moved = services.migrate_unbought(admin, cart["cart_id"], target)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        ui.flash(f"Moved {moved} unbought item(s) to {new_id}.")
        st.rerun()


# ------------------------------------------------------------------ catalog
@st.dialog("Edit item")
def edit_item_dialog(admin, item):
    cat = services.catalog()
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
            services.edit_item(admin, item["id"], name, gc, units, icon, pic.getvalue() if pic else None, remove)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        ui.flash("Item updated.")
        st.rerun()


@st.dialog("Add category")
def add_category_dialog(admin, default_parent=None):
    cat = services.catalog()
    name = st.text_input("Name", max_chars=80)
    parents = [None] + [m["id"] for m in cat["mains"]]
    names = {m["id"]: m["name"] for m in cat["mains"]}
    parent = st.selectbox("Parent department (empty = new department)", parents, index=parents.index(default_parent),
                          format_func=lambda p: "— New department —" if p is None else names[p])
    icon = st.text_input("Icon (optional emoji)", max_chars=8)
    if st.button("Add", type="primary", width="stretch"):
        try:
            services.add_category(admin, name, parent, icon)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        ui.flash("Category added.")
        st.rerun()


@st.dialog("Edit category")
def edit_category_dialog(admin, c):
    name = st.text_input("Name", value=c["name"], max_chars=80)
    icon = st.text_input("Icon", value=c["icon"], max_chars=8)
    if st.button("Save", type="primary", width="stretch"):
        ok, _ = ui.attempt(services.edit_category, admin, c["id"], name, icon)
        if ok:
            st.rerun()


def catalog(admin):
    cat = services.catalog()
    uses = services.item_uses()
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
                ui.confirm(f"Delete the empty category “{gname}”?", "Yes, delete",
                           lambda g=gc: (services.delete_category(admin, g), "Category deleted.")[1])
            for it in its:
                r = st.container(horizontal=True, vertical_alignment="center", key=f"ci_{it['id']}")
                unit_names = ", ".join(cat["uom_by_id"][u]["unit_name"] for u in it["units"] if u in cat["uom_by_id"])
                n = uses.get(it["id"], 0)
                r.html(f'<div class="cinfo">{ui.thumb(it, "sm")}<div><div class="nm">{esc(it["name"])}</div>'
                       f'<div class="meta">{esc(it["id"])} · {esc(unit_names)}{f" · in {n} cart line" + ("s" if n != 1 else "") if n else ""}</div></div></div>')
                if r.button("✏️", key=f"ei_{it['id']}", help="Edit"):
                    edit_item_dialog(admin, it)
                if r.button("🗑️", key=f"di_{it['id']}", help="Delete"):
                    ui.confirm(f"Delete “{it['name']}”" + (f" and remove it from {n} cart line(s)" if n else "") + "?", "Yes, delete",
                               lambda i=it["id"], nm=it["name"]: (services.delete_item(admin, i), f"Deleted {nm}.")[1])
    with st.expander("Import from Excel"):
        st.caption("Upload a workbook laid out like Master_Grocery_List_with_UOM.xlsx (columns: Main Category, Sub-Category, "
                   "Item Description, Recommended UOM, Alternative UOM Options). New items are added; existing ones are left alone.")
        up = st.file_uploader("Workbook", type=["xlsx"], key="xlsx_up")
        if up and st.button("Import", type="primary", key="do_import"):
            ok, stats = ui.attempt(services.import_workbook, admin, up)
            if ok:
                ui.flash(f"Import finished: {stats['items']} new items, {stats['skipped']} already present, {stats['categories']} new categories.")
                st.rerun()


# ------------------------------------------------------------------ units
@st.dialog("Unit")
def unit_dialog(admin, unit=None):
    name = st.text_input("Short name", value=unit["unit_name"] if unit else "", max_chars=20, placeholder="e.g. carton")
    label = st.text_input("Description", value=unit["label"] if unit else "", max_chars=40)
    if st.button("Save" if unit else "Add", type="primary", width="stretch"):
        try:
            if unit:
                services.edit_unit(admin, unit["uom_id"], name, label)
            else:
                services.add_unit(admin, name, label)
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        st.rerun()


def units(admin):
    rows = services.units_admin()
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
            ui.confirm(f"Delete the unit “{u['unit_name']}”?", "Yes, delete",
                       lambda i=u["uom_id"], nm=u["unit_name"]: (services.delete_unit(admin, i), f"Deleted {nm}.")[1])

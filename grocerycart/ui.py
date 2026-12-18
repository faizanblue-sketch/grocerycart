"""Small helpers shared by all pages."""
from __future__ import annotations

import html

import streamlit as st

import db
import services

PAGES: dict = {}  # name -> st.Page, filled in by streamlit_app.py on every run


def esc(value) -> str:
    return html.escape(str(value if value is not None else ""), quote=True)


def qty(value) -> str:
    return f"{float(value):g}"


def fmt_dt(dt) -> str:
    return dt.astimezone(db.app_tz()).strftime("%d %b %Y, %H:%M") if dt else "never"


def fmt_day(dt) -> str:
    return dt.astimezone(db.app_tz()).strftime("%d %b %Y") if dt else ""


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
    uri = services.image_uri(item["id"], item["ver"]) if item.get("has_img") else ""
    bg = color or services.catalog()["main_color"].get(item["main"], "#f3f3f3")
    inner = f'<img src="{uri}" alt="">' if uri else esc(item["icon"])
    return f'<span class="thumb t-{size}" style="background:{bg}">{inner}</span>'


def progress_bar(done: int, total: int) -> str:
    pct = round(done / total * 100) if total else 0
    return f'<div class="bar" aria-hidden="true"><i style="width:{pct}%"></i></div>'


def attempt(fn, *args, **kwargs):
    """Run a service call; show a friendly message instead of a stack trace. Returns (ok, result)."""
    try:
        return True, fn(*args, **kwargs)
    except services.ServiceError as exc:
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
        except services.ServiceError as exc:
            st.error(str(exc))
            return
        flash(result if isinstance(result, str) else "Done.")
        st.rerun()

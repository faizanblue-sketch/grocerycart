"""Sign-in that survives page reloads.

A random token is stored (hashed) in the database and in a browser cookie. On every new browser
session we look the cookie up, so people stay signed in on their phone for 30 days.
"""
from __future__ import annotations

import streamlit as st

import services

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
        _write_cookie(ss.pop("_set_cookie"), services.SESSION_DAYS)
    elif ss.pop("_clear_cookie", False):
        _write_cookie("", 0)


def current_user():
    ss = st.session_state
    user = services.get_user(ss["_uid"]) if ss.get("_uid") else None
    if user is None and not ss.get("_uid"):
        token = st.context.cookies.get(COOKIE)
        user = services.user_from_token(token) if token else None
        if user:
            ss["_uid"], ss["_token"] = user["uid"], token
    if user is None and ss.get("_uid"):  # disabled or deleted while signed in
        sign_out_local()
    return user


def sign_in(username: str, password: str):
    user, token = services.authenticate(username, password)
    ss = st.session_state
    ss["_uid"], ss["_token"], ss["_set_cookie"] = user["uid"], token, token
    ss.pop("cart_id", None)


def sign_out_local():
    ss = st.session_state
    ss.clear()
    ss["_clear_cookie"] = True


def sign_out(user):
    services.end_session(st.session_state.get("_token"), user)
    sign_out_local()

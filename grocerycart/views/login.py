import streamlit as st

import auth
import services


def render():
    _, mid, _ = st.columns([1, 1.3, 1])
    with mid:
        st.html('<div style="text-align:center;margin-top:28px"><span class="logo" style="color:#0F1111;font-size:2.4rem">'
                'Gro<b style="color:#E47911">Cart</b><i style="border-color:#E47911"></i></span></div>')
        with st.container(border=True):
            st.subheader("Sign in")
            with st.form("login", border=False):
                username = st.text_input("User name", autocomplete="username")
                password = st.text_input("Password", type="password", autocomplete="current-password")
                go = st.form_submit_button("Sign in", type="primary", width="stretch")
            if go:
                try:
                    auth.sign_in(username, password)
                except services.ServiceError as exc:
                    st.error(str(exc))
                else:
                    st.rerun()
        st.caption("Shared household grocery lists · works on phone and desktop")

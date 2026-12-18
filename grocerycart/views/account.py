import streamlit as st

import services
import ui


def render():
    user = ui.me()
    st.html('<div class="page"><h2 style="margin:0">Your account</h2></div>')
    if user["must_change_password"]:
        st.warning("For safety, choose your own password before you start shopping.")
    with st.container(border=True):
        st.subheader("Profile")
        st.caption(f"User name **{user['username']}** · ID {user['uid']} · {'Administrator' if user['is_admin'] else 'Standard user'}")
        name = st.text_input("Display name", value=user["display_name"], max_chars=60)
        if st.button("Save name", type="primary"):
            ok, _ = ui.attempt(services.update_display_name, user, name)
            if ok:
                ui.flash("Profile updated.")
                st.rerun()
    with st.container(border=True):
        st.subheader("Change password")
        with st.form("pw", border=False, clear_on_submit=True):
            cur = st.text_input("Current password", type="password", autocomplete="current-password")
            new = st.text_input("New password (6+ characters)", type="password", autocomplete="new-password")
            again = st.text_input("Re-enter new password", type="password", autocomplete="new-password")
            go = st.form_submit_button("Change password", type="primary")
        if go:
            try:
                services.change_password(user, cur, new, again, keep_token=st.session_state.get("_token"))
            except services.ServiceError as exc:
                st.error(str(exc))
            else:
                ui.flash("Password changed.")
                st.session_state["carts"] = []
                st.rerun()

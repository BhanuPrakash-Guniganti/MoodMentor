"""Unified top application bar and vertical sidebar navigation for MoodMentor."""

from __future__ import annotations

import html
from collections.abc import Callable
from typing import Any

import streamlit as st

from moodmentor.dashboard.icons import lucide_svg

USER_PAGES = [
    "Main Dashboard",
    "Text Analysis",
    "Recommendations",
    "Analysis History",
    "Emotional Trends",
    "Feedback Analytics",
    "Settings & Privacy",
]
USER_NAV_ICONS = [
    "dashboard",
    "analyze",
    "sparkles",
    "history",
    "trends",
    "feedback",
    "settings",
]
USER_GROUP_STARTS = [4, 7]

ADMIN_PAGES = [
    "Dashboard",
    "User Management",
    "Emotion Analytics",
    "Recommendation Management",
    "Feedback Management",
    "AI Model Monitoring",
    "Reports and Analytics",
    "Security and System",
    "Admin Profile",
]
ADMIN_NAV_ICONS = [
    "dashboard",
    "users",
    "activity",
    "sparkles",
    "feedback",
    "cpu",
    "reports",
    "shield",
    "user",
]
ADMIN_GROUP_STARTS = [2, 6, 9]


def render_top_navbar(
    *,
    page_title: str,
    breadcrumb_root: str,
    panel_subtitle: str = "Emotional Tone & Well-Being",
    user: dict[str, Any] | None = None,
    public_badge: str | None = None,
) -> None:
    """Render the consistent top application bar across Login, User, and Admin views."""
    safe_root = html.escape(breadcrumb_root)
    safe_page = html.escape(page_title)
    safe_sub = html.escape(panel_subtitle)
    brand_svg = lucide_svg("brand", size=18, color="#FFFFFF", stroke_width=2.0)

    if user is not None:
        role_raw = str(user.get("role", "user")).lower()
        role_label = role_raw.upper()
        badge_cls = "mm-role-badge" if role_raw == "admin" else "mm-role-badge mm-role-badge-user"
        safe_email = html.escape(str(user.get("email", "")))
        user_svg = lucide_svg("user", size=13, color="currentColor", stroke_width=2.0)
        right_markup = (
            f'<span class="{badge_cls}">{html.escape(role_label)}</span>'
            f'<span class="mm-user-pill">{user_svg}<span>{safe_email}</span></span>'
        )
    else:
        lock_svg = lucide_svg("lock", size=12, color="currentColor", stroke_width=2.0)
        badge_text = html.escape(public_badge or "Protected Portal")
        right_markup = f'<span class="mm-role-badge-public">{lock_svg}<span>{badge_text}</span></span>'

    st.markdown(
        f"""
        <div class="mm-topbar">
            <div class="mm-topbar-left">
                <div class="mm-topbar-logo">{brand_svg}</div>
                <div class="mm-topbar-brand-wrap">
                    <div class="mm-topbar-brand">MoodMentor</div>
                    <div class="mm-topbar-sub">{safe_sub}</div>
                </div>
            </div>
            <div class="mm-topbar-center">
                <div class="mm-breadcrumb">MoodMentor / {safe_root} / <span>{safe_page}</span></div>
                <div class="mm-topbar-page">{safe_page}</div>
            </div>
            <div class="mm-topbar-right">
                {right_markup}
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_sidebar_navigation(
    *,
    user: dict[str, Any],
    panel_label: str,
    nav_label: str,
    pages: list[str],
    radio_key: str,
    logout_button_key: str,
    on_logout: Callable[[], None],
    footer_note: str | None = None,
) -> str:
    """Render the unified vertical sidebar with branding, nav links, and single Logout button."""
    safe_email = html.escape(str(user.get("email", "")))
    safe_role = html.escape(str(user.get("role", "user")).upper())
    safe_panel = html.escape(panel_label)
    brand_svg = lucide_svg("brand", size=18, color="#FFFFFF", stroke_width=2.0)

    with st.sidebar:
        st.markdown(
            f"""
            <div class="mm-sb-brand">
                <div class="mm-topbar-logo">{brand_svg}</div>
                <div>
                    <div class="mm-sb-brand-title">MoodMentor</div>
                    <div class="mm-sb-brand-sub">{safe_panel}</div>
                </div>
            </div>
            <div class="mm-sb-account-card">
                <div class="mm-sb-account-label">Account &bull; {safe_role}</div>
                <div class="mm-sb-account-email">{safe_email}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

        selected_page = st.radio(
            nav_label,
            pages,
            key=radio_key,
            label_visibility="collapsed",
        )

        st.divider()
        if st.button("Log Out", key=logout_button_key, width="stretch"):
            on_logout()

        if footer_note:
            st.caption(footer_note)

    return str(selected_page)

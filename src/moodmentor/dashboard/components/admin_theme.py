"""Backwards-compatible re-exports from the unified MoodMentor styles and navigation modules."""

from __future__ import annotations

from moodmentor.dashboard.navigation import ADMIN_GROUP_STARTS, ADMIN_NAV_ICONS, ADMIN_PAGES
from moodmentor.dashboard.styles import MOODMENTOR_COLORS as ADMIN_COLORS
from moodmentor.dashboard.styles import (
    badge_html,
    inject_global_css,
    render_empty_state,
    render_kpi_card,
    render_page_header,
    render_section_title,
)
from moodmentor.dashboard.styles import style_chart as style_admin_chart


def inject_admin_css() -> None:
    """Inject unified MoodMentor CSS configured for Admin Console sidebar navigation."""
    inject_global_css(nav_icon_names=ADMIN_NAV_ICONS, group_starts=ADMIN_GROUP_STARTS)


__all__ = [
    "ADMIN_COLORS",
    "ADMIN_GROUP_STARTS",
    "ADMIN_NAV_ICONS",
    "ADMIN_PAGES",
    "badge_html",
    "inject_admin_css",
    "render_empty_state",
    "render_kpi_card",
    "render_page_header",
    "render_section_title",
    "style_admin_chart",
]

"""Unified MoodMentor enterprise SaaS design system with Light & Dark theme support."""

from __future__ import annotations

import html
from typing import TYPE_CHECKING, Any

import streamlit as st

from moodmentor.dashboard.icons import lucide_data_uri, lucide_svg

if TYPE_CHECKING:
    import altair as alt

MOODMENTOR_COLORS: dict[str, str] = {
    "primary": "#142D52",
    "accent": "#2563EB",
    "accent_light": "#EFF6FF",
    "bg_main": "#F7F9FC",
    "surface": "#FFFFFF",
    "text_main": "#1E293B",
    "text_muted": "#64748B",
    "border": "#E2E8F0",
    "success": "#16A34A",
    "warning": "#D97706",
    "danger": "#DC2626",
}


def _build_nav_icon_css(
    nav_icon_names: list[str] | None,
    *,
    group_starts: list[int] | None = None,
) -> str:
    """Build CSS rules for aligned Lucide SVG sidebar icons using currentColor."""
    if not nav_icon_names:
        return ""
    rules = [
        """
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"] p {
            display: flex !important;
            align-items: center !important;
            gap: 0.65rem !important;
            width: 100% !important;
            margin: 0 !important;
            min-height: 22px !important;
            font-size: 0.875rem !important;
            line-height: 1.32 !important;
            color: color-mix(in srgb, currentColor 82%, transparent) !important;
            font-weight: 500 !important;
            white-space: normal !important;
        }
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"] p::before {
            content: "";
            display: inline-block;
            width: 16px;
            height: 16px;
            flex-shrink: 0;
            background-color: currentColor;
            opacity: 0.78;
            -webkit-mask-size: 16px 16px;
            mask-size: 16px 16px;
            -webkit-mask-repeat: no-repeat;
            mask-repeat: no-repeat;
            -webkit-mask-position: center;
            mask-position: center;
        }
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] p::before,
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"][aria-checked="true"] p::before,
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"]:has(input:checked) p::before {
            background-color: #3B82F6 !important;
            opacity: 1 !important;
        }
        """
    ]
    for idx, icon_name in enumerate(nav_icon_names, start=1):
        mask_uri = lucide_data_uri(icon_name, color="#000000", size=16)
        rules.append(
            f'section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > *:nth-child({idx}) p::before '
            f'{{ -webkit-mask-image: url("{mask_uri}"); mask-image: url("{mask_uri}"); }}'
        )
    if group_starts:
        for pos in group_starts:
            # Separate logical groups cleanly without altering option box height/padding
            rules.append(
                f'section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > *:nth-child({pos}) '
                '{ margin-top: 0.45rem !important; }'
            )
    return "\n".join(rules)


@st.cache_data(show_spinner=False)
def _build_global_css_markup(
    nav_icons_key: tuple[str, ...] | None,
    group_starts_key: tuple[int, ...] | None,
) -> str:
    """Build and cache the adaptive Light/Dark SaaS <style> block once per navigation shape."""
    c = MOODMENTOR_COLORS
    icon_css = _build_nav_icon_css(
        list(nav_icons_key) if nav_icons_key else None,
        group_starts=list(group_starts_key) if group_starts_key else None,
    )
    return f"""
        <style>
        /* Typography & container clearance below Streamlit toolbar */
        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
            -webkit-font-smoothing: antialiased;
        }}
        .stApp {{
            overflow-x: hidden;
        }}
        [data-testid="stMainBlockContainer"] {{
            padding-top: 3.1rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1360px !important;
        }}
        h1 {{
            font-size: 1.45rem !important;
            font-weight: 700 !important;
            color: inherit !important;
            letter-spacing: -0.02em;
            line-height: 1.25 !important;
        }}
        h2 {{
            font-size: 1.12rem !important;
            font-weight: 600 !important;
            color: inherit !important;
            letter-spacing: -0.01em;
        }}
        h3 {{
            font-size: 0.98rem !important;
            font-weight: 600 !important;
            color: inherit !important;
            line-height: 1.35 !important;
        }}

        /* Shared 3-zone top application bar (theme-adaptive, unclipped) */
        .mm-topbar {{
            background: color-mix(in srgb, {c['primary']} 4%, var(--secondary-background-color, {c['surface']}));
            border: 1px solid color-mix(in srgb, currentColor 13%, transparent);
            border-top: 3px solid {c['accent']};
            border-radius: 12px;
            padding: 0.72rem 1.2rem;
            min-height: 64px;
            margin-bottom: 1.05rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.06);
            display: grid;
            grid-template-columns: minmax(210px, 1fr) auto minmax(210px, 1fr);
            align-items: center;
            gap: 1rem;
        }}
        .mm-topbar-left {{
            display: flex;
            align-items: center;
            gap: 0.65rem;
            justify-self: start;
            min-width: 0;
        }}
        .mm-topbar-logo {{
            width: 36px;
            height: 36px;
            border-radius: 9px;
            background: {c['primary']};
            color: #FFFFFF;
            border: 1px solid rgba(37, 99, 235, 0.35);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }}
        .mm-topbar-brand-wrap {{
            display: flex;
            flex-direction: column;
            min-width: 0;
        }}
        .mm-topbar-brand {{
            font-size: 0.98rem;
            font-weight: 700;
            color: inherit;
            line-height: 1.2;
            white-space: nowrap;
        }}
        .mm-topbar-sub {{
            font-size: 0.73rem;
            font-weight: 500;
            color: color-mix(in srgb, currentColor 65%, transparent);
            white-space: nowrap;
        }}
        .mm-topbar-center {{
            display: flex;
            flex-direction: column;
            align-items: center;
            text-align: center;
            justify-self: center;
            gap: 0.1rem;
            min-width: 0;
        }}
        .mm-breadcrumb {{
            font-size: 0.71rem;
            font-weight: 500;
            color: color-mix(in srgb, currentColor 62%, transparent);
            white-space: nowrap;
        }}
        .mm-breadcrumb span {{
            color: #3B82F6;
            font-weight: 600;
        }}
        .mm-topbar-page {{
            font-size: 0.96rem;
            font-weight: 600;
            color: inherit;
            line-height: 1.25;
            white-space: nowrap;
        }}
        .mm-topbar-right {{
            display: flex;
            flex-wrap: wrap;
            align-items: center;
            justify-content: flex-end;
            justify-self: end;
            gap: 0.45rem;
        }}
        .mm-role-badge {{
            background: {c['primary']};
            color: #FFFFFF;
            border: 1px solid rgba(59, 130, 246, 0.45);
            font-size: 0.68rem;
            font-weight: 700;
            letter-spacing: 0.05em;
            padding: 0.24rem 0.62rem;
            border-radius: 999px;
            white-space: nowrap;
        }}
        .mm-role-badge-user {{
            background: color-mix(in srgb, {c['accent']} 15%, transparent);
            color: color-mix(in srgb, #60A5FA 45%, currentColor);
            border: 1px solid color-mix(in srgb, {c['accent']} 35%, transparent);
        }}
        .mm-role-badge-public {{
            background: color-mix(in srgb, currentColor 7%, transparent);
            color: inherit;
            border: 1px solid color-mix(in srgb, currentColor 18%, transparent);
            font-size: 0.72rem;
            font-weight: 600;
            padding: 0.24rem 0.68rem;
            border-radius: 999px;
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            white-space: nowrap;
        }}
        .mm-user-pill {{
            background: color-mix(in srgb, currentColor 6%, transparent);
            color: inherit;
            border: 1px solid color-mix(in srgb, currentColor 16%, transparent);
            font-size: 0.78rem;
            font-weight: 500;
            padding: 0.24rem 0.68rem;
            border-radius: 999px;
            display: inline-flex;
            align-items: center;
            gap: 0.35rem;
            white-space: nowrap;
        }}

        /* Sidebar shell & responsive fixed width on desktop */
        section[data-testid="stSidebar"] {{
            background-color: var(--secondary-background-color, {c['surface']});
            border-right: 1px solid color-mix(in srgb, currentColor 11%, transparent);
        }}
        @media (min-width: 992px) {{
            section[data-testid="stSidebar"] {{
                min-width: 268px !important;
                max-width: 284px !important;
            }}
        }}
        section[data-testid="stSidebar"] .block-container {{
            padding-top: 1.1rem;
            padding-bottom: 1.4rem;
        }}
        .mm-sb-brand {{
            display: flex;
            align-items: center;
            gap: 0.65rem;
            padding: 0.15rem 0.1rem 0.85rem 0.1rem;
            border-bottom: 1px solid color-mix(in srgb, currentColor 11%, transparent);
            margin-bottom: 0.85rem;
        }}
        .mm-sb-brand-title {{
            font-size: 0.98rem;
            font-weight: 700;
            color: inherit;
            line-height: 1.15;
            letter-spacing: -0.01em;
        }}
        .mm-sb-brand-sub {{
            font-size: 0.68rem;
            font-weight: 600;
            letter-spacing: 0.06em;
            text-transform: uppercase;
            color: color-mix(in srgb, currentColor 58%, transparent);
        }}
        .mm-sb-account-card {{
            background: color-mix(in srgb, {c['accent']} 4%, transparent);
            border: 1px solid color-mix(in srgb, currentColor 12%, transparent);
            border-radius: 10px;
            padding: 0.62rem 0.78rem;
            margin-bottom: 0.9rem;
        }}
        .mm-sb-account-label {{
            font-size: 0.68rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.05em;
            color: color-mix(in srgb, currentColor 62%, transparent);
            margin-bottom: 0.15rem;
        }}
        .mm-sb-account-email {{
            font-size: 0.8rem;
            font-weight: 600;
            color: inherit;
            word-break: break-all;
        }}

        /* Uniform Streamlit 1.68 sidebar navigation (removes circular radio indicator completely) */
        section[data-testid="stSidebar"] [data-testid="stRadioGroup"] {{
            display: flex !important;
            flex-direction: column !important;
            gap: 0.25rem !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadioGroup"] > * {{
            width: 100% !important;
            margin: 0 !important;
            padding: 0 !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"] {{
            position: relative !important;
            display: flex !important;
            align-items: center !important;
            width: 100% !important;
            min-height: 42px !important;
            border-radius: 8px !important;
            padding: 0.5rem 0.75rem !important;
            margin: 0 !important;
            border: 1px solid transparent !important;
            cursor: pointer !important;
            box-sizing: border-box !important;
            transition: background-color 0.14s ease, border-color 0.14s ease !important;
        }}
        /* Hide the circular radio indicator div (sibling right before stMarkdownContainer) */
        section[data-testid="stSidebar"] [data-testid="stRadioOption"] div:has(+ [data-testid="stMarkdownContainer"]),
        section[data-testid="stSidebar"] [data-testid="stRadio"] input[type="radio"] {{
            display: none !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadioOption"] > div {{
            width: 100% !important;
            display: flex !important;
            align-items: center !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"]:hover {{
            background-color: color-mix(in srgb, currentColor 7%, transparent) !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"]:hover p {{
            color: inherit !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"],
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"][aria-checked="true"],
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"]:has(input:checked) {{
            background-color: color-mix(in srgb, {c['accent']} 12%, transparent) !important;
            border-color: color-mix(in srgb, {c['accent']} 32%, transparent) !important;
            border-left: 3px solid {c['accent']} !important;
            box-shadow: 0 1px 2px rgba(37, 99, 235, 0.08) !important;
        }}
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"][data-selected="true"] p,
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"][aria-checked="true"] p,
        section[data-testid="stSidebar"] [data-testid="stRadio"] [data-testid="stRadioOption"]:has(input:checked) p {{
            color: {c['accent']} !important;
            font-weight: 600 !important;
        }}
        {icon_css}

        /* Single Logout button anchored at sidebar bottom */
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"] {{
            background-color: color-mix(in srgb, {c['danger']} 10%, transparent);
            color: color-mix(in srgb, #F87171 50%, {c['danger']});
            border: 1px solid color-mix(in srgb, {c['danger']} 35%, transparent);
            font-weight: 600;
            font-size: 0.85rem;
            min-height: 40px;
            border-radius: 8px;
        }}
        section[data-testid="stSidebar"] button[data-testid="stBaseButton-secondary"]:hover {{
            background-color: color-mix(in srgb, {c['danger']} 18%, transparent);
            border-color: color-mix(in srgb, {c['danger']} 55%, transparent);
        }}

        /* Page & section headings */
        .mm-page-header {{
            display: flex;
            flex-wrap: wrap;
            justify-content: space-between;
            align-items: flex-start;
            gap: 0.65rem;
            padding-bottom: 0.7rem;
            border-bottom: 1px solid color-mix(in srgb, currentColor 10%, transparent);
            margin-bottom: 0.9rem;
        }}
        .mm-page-title {{
            font-size: 1.38rem;
            font-weight: 700;
            color: inherit;
            margin: 0;
            letter-spacing: -0.02em;
            line-height: 1.25;
        }}
        .mm-page-sub {{
            font-size: 0.87rem;
            color: color-mix(in srgb, currentColor 66%, transparent);
            margin-top: 0.2rem;
            line-height: 1.45;
        }}
        .mm-section-title {{
            font-size: 0.94rem;
            font-weight: 600;
            color: inherit;
            margin: 0 0 0.55rem 0;
            padding-left: 0.55rem;
            border-left: 3px solid {c['accent']};
            line-height: 1.3;
        }}

        /* Equal-height SaaS KPI cards across Streamlit horizontal column rows */
        [data-testid="stHorizontalBlock"]:has(.mm-kpi-card) {{
            align-items: stretch !important;
            margin-bottom: 0.55rem !important;
        }}
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) {{
            display: flex !important;
            flex-direction: column !important;
            align-self: stretch !important;
            height: auto !important;
        }}
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) > div,
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) [data-testid="stVerticalBlock"],
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) [data-testid="stElementContainer"],
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) [data-testid="stMarkdown"],
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) [data-testid="stMarkdown"] > div,
        [data-testid="stHorizontalBlock"] > [data-testid="stColumn"]:has(.mm-kpi-card) [data-testid="stMarkdownContainer"] {{
            display: flex !important;
            flex-direction: column !important;
            flex: 1 1 auto !important;
            height: 100% !important;
        }}
        .mm-kpi-card {{
            background: var(--secondary-background-color, {c['surface']});
            border: 1px solid color-mix(in srgb, currentColor 12%, transparent);
            border-radius: 12px;
            padding: 0.95rem 1.05rem;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
            min-height: 118px;
            flex: 1 1 auto;
            height: 100%;
            box-sizing: border-box;
            display: flex;
            flex-direction: column;
            justify-content: space-between;
            margin-bottom: 0;
            transition: border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        .mm-kpi-card:hover {{
            border-color: color-mix(in srgb, {c['accent']} 36%, transparent);
            box-shadow: 0 3px 8px rgba(15, 23, 42, 0.07);
        }}
        .mm-kpi-top {{
            display: flex;
            justify-content: space-between;
            align-items: center;
            gap: 0.4rem;
        }}
        .mm-kpi-label {{
            font-size: 0.72rem;
            font-weight: 600;
            color: color-mix(in srgb, currentColor 64%, transparent);
            text-transform: uppercase;
            letter-spacing: 0.05em;
        }}
        .mm-kpi-icon {{
            width: 30px;
            height: 30px;
            border-radius: 8px;
            background: color-mix(in srgb, {c['accent']} 8%, transparent);
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }}
        .mm-kpi-value {{
            font-size: 1.54rem;
            font-weight: 700;
            color: inherit;
            line-height: 1.2;
            margin-top: 0.35rem;
            font-variant-numeric: tabular-nums;
        }}
        .mm-kpi-sub {{
            font-size: 0.73rem;
            line-height: 1.35;
            color: color-mix(in srgb, currentColor 60%, transparent);
            margin-top: 0.25rem;
            word-break: break-word;
        }}

        /* Adaptive banners, badges & empty states */
        .mm-banner {{
            background-color: color-mix(in srgb, {c['accent']} 10%, transparent);
            border: 1px solid color-mix(in srgb, {c['accent']} 28%, transparent);
            border-left: 3px solid {c['accent']};
            padding: 0.68rem 0.95rem;
            border-radius: 8px;
            font-size: 0.85rem;
            color: inherit;
            margin-bottom: 0.85rem;
        }}
        .mm-disclaimer {{
            background-color: color-mix(in srgb, {c['warning']} 11%, transparent);
            border: 1px solid color-mix(in srgb, {c['warning']} 32%, transparent);
            border-left: 3px solid {c['warning']};
            padding: 0.68rem 0.95rem;
            border-radius: 8px;
            font-size: 0.83rem;
            color: inherit;
            margin-bottom: 0.95rem;
        }}
        .mm-badge {{
            display: inline-block;
            padding: 0.16rem 0.52rem;
            border-radius: 999px;
            font-size: 0.71rem;
            font-weight: 600;
            border: 1px solid transparent;
            vertical-align: middle;
        }}
        .mm-badge-navy {{
            background: color-mix(in srgb, currentColor 9%, transparent);
            color: inherit;
            border-color: color-mix(in srgb, currentColor 20%, transparent);
        }}
        .mm-badge-blue {{
            background: color-mix(in srgb, {c['accent']} 15%, transparent);
            color: color-mix(in srgb, #93C5FD 45%, currentColor);
            border-color: color-mix(in srgb, {c['accent']} 36%, transparent);
        }}
        .mm-badge-cyan {{
            background: color-mix(in srgb, currentColor 9%, transparent);
            color: inherit;
            border-color: color-mix(in srgb, currentColor 20%, transparent);
        }}
        .mm-badge-success {{
            background: color-mix(in srgb, {c['success']} 16%, transparent);
            color: color-mix(in srgb, #86EFAC 45%, {c['success']});
            border-color: color-mix(in srgb, {c['success']} 36%, transparent);
        }}
        .mm-badge-warning {{
            background: color-mix(in srgb, {c['warning']} 16%, transparent);
            color: color-mix(in srgb, #FCD34D 45%, {c['warning']});
            border-color: color-mix(in srgb, {c['warning']} 36%, transparent);
        }}
        .mm-badge-error {{
            background: color-mix(in srgb, {c['danger']} 16%, transparent);
            color: color-mix(in srgb, #FCA5A5 45%, {c['danger']});
            border-color: color-mix(in srgb, {c['danger']} 36%, transparent);
        }}
        .mm-badge-neutral {{
            background: color-mix(in srgb, currentColor 8%, transparent);
            color: color-mix(in srgb, currentColor 82%, transparent);
            border-color: color-mix(in srgb, currentColor 18%, transparent);
        }}

        .mm-empty-state {{
            background: color-mix(in srgb, currentColor 3%, transparent);
            border: 1px dashed color-mix(in srgb, currentColor 24%, transparent);
            border-radius: 10px;
            padding: 1.35rem 1rem;
            text-align: center;
            color: color-mix(in srgb, currentColor 70%, transparent);
            margin: 0.35rem 0 0.75rem 0;
        }}
        .mm-empty-icon {{
            color: color-mix(in srgb, currentColor 62%, transparent);
            margin-bottom: 0.35rem;
        }}
        .mm-empty-title {{
            font-size: 0.9rem;
            font-weight: 600;
            color: inherit;
            margin-bottom: 0.2rem;
        }}
        .mm-empty-desc {{
            font-size: 0.82rem;
            color: color-mix(in srgb, currentColor 65%, transparent);
        }}

        /* Forms, inputs, tabs, buttons & containers */
        button[data-testid="stBaseButton-primary"],
        button[data-testid="stBaseButton-primaryFormSubmit"] {{
            background-color: {c['accent']};
            border-color: {c['accent']};
            color: #FFFFFF;
            border-radius: 8px;
            font-weight: 600;
            font-size: 0.875rem;
            min-height: 40px;
            padding: 0.45rem 1rem;
            box-shadow: 0 1px 2px rgba(37, 99, 235, 0.18);
            transition: background-color 0.15s ease, border-color 0.15s ease, box-shadow 0.15s ease;
        }}
        button[data-testid="stBaseButton-primary"]:hover:not(:disabled),
        button[data-testid="stBaseButton-primaryFormSubmit"]:hover:not(:disabled) {{
            background-color: #1D4ED8;
            border-color: #1D4ED8;
            box-shadow: 0 2px 6px rgba(29, 78, 216, 0.24);
        }}
        button[data-testid="stBaseButton-secondary"],
        button[data-testid="stBaseButton-secondaryFormSubmit"] {{
            background-color: var(--secondary-background-color, {c['surface']});
            color: inherit;
            border-radius: 8px;
            border: 1px solid color-mix(in srgb, currentColor 18%, transparent);
            font-weight: 600;
            font-size: 0.875rem;
            min-height: 40px;
            padding: 0.45rem 0.95rem;
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }}
        button[data-testid="stBaseButton-secondary"]:hover:not(:disabled),
        button[data-testid="stBaseButton-secondaryFormSubmit"]:hover:not(:disabled) {{
            border-color: color-mix(in srgb, {c['accent']} 45%, transparent);
            background-color: color-mix(in srgb, {c['accent']} 6%, transparent);
        }}
        button[data-testid^="stBaseButton-"]:focus-visible {{
            outline: 2px solid {c['accent']} !important;
            outline-offset: 2px !important;
        }}
        button[data-testid^="stBaseButton-"]:disabled {{
            opacity: 0.5 !important;
            cursor: not-allowed !important;
            box-shadow: none !important;
        }}
        div[data-testid="stDownloadButton"] button {{
            background-color: color-mix(in srgb, {c['success']} 12%, transparent);
            color: {c['success']};
            border: 1px solid color-mix(in srgb, {c['success']} 38%, transparent);
            border-radius: 8px;
            font-weight: 600;
            font-size: 0.875rem;
            min-height: 40px;
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }}
        div[data-testid="stDownloadButton"] button:hover {{
            background-color: color-mix(in srgb, {c['success']} 20%, transparent);
            border-color: {c['success']};
        }}

        /* Input fields, textareas & select boxes */
        div[data-testid="stTextInput"] div[data-baseweb="input"],
        div[data-testid="stNumberInput"] div[data-baseweb="input"],
        div[data-testid="stDateInput"] div[data-baseweb="input"],
        div[data-testid="stTextArea"] div[data-baseweb="textarea"],
        div[data-testid="stSelectbox"] div[data-baseweb="select"] > div,
        div[data-testid="stMultiSelect"] div[data-baseweb="select"] > div {{
            border-radius: 8px !important;
            border-color: color-mix(in srgb, currentColor 18%, transparent) !important;
            transition: border-color 0.15s ease, box-shadow 0.15s ease !important;
        }}
        div[data-testid="stTextInput"] div[data-baseweb="input"]:focus-within,
        div[data-testid="stNumberInput"] div[data-baseweb="input"]:focus-within,
        div[data-testid="stTextArea"] div[data-baseweb="textarea"]:focus-within,
        div[data-testid="stSelectbox"] div[data-baseweb="select"] > div:focus-within,
        div[data-testid="stMultiSelect"] div[data-baseweb="select"] > div:focus-within {{
            border-color: {c['accent']} !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.14) !important;
        }}

        /* Card containers, expanders & data tables */
        div[data-testid="stVerticalBlockBorderWrapper"] {{
            background-color: var(--secondary-background-color, {c['surface']});
            border-color: color-mix(in srgb, currentColor 12%, transparent) !important;
            border-radius: 12px !important;
            box-shadow: 0 1px 3px rgba(15, 23, 42, 0.04);
        }}
        div[data-testid="stExpander"] details {{
            border-radius: 10px !important;
            border-color: color-mix(in srgb, currentColor 13%, transparent) !important;
            background-color: var(--secondary-background-color, {c['surface']});
        }}
        div[data-testid="stDataFrame"] {{
            border: 1px solid color-mix(in srgb, currentColor 13%, transparent);
            border-radius: 10px;
            overflow: hidden;
        }}

        /* Clean blue active tabs & full mobile/tablet wrapping without clipping chevrons (React Aria + BaseWeb) */
        div[data-testid="stTabs"] [role="tablist"],
        div[data-testid="stTabs"] [data-baseweb="tab-list"] {{
            flex-wrap: wrap !important;
            overflow: visible !important;
            max-width: 100% !important;
            width: 100% !important;
            height: auto !important;
            gap: 0.25rem 1.05rem !important;
            border-bottom: 1px solid color-mix(in srgb, currentColor 12%, transparent) !important;
            padding-bottom: 0.15rem;
        }}
        div[data-testid="stTabs"] [data-testid="stTab"],
        div[data-testid="stTabs"] [data-baseweb="tab"] {{
            flex: 0 0 auto !important;
            font-weight: 500 !important;
            font-size: 0.88rem !important;
            padding: 0.45rem 0.2rem !important;
            color: color-mix(in srgb, currentColor 70%, transparent) !important;
            white-space: nowrap !important;
        }}
        div[data-testid="stTabs"] [data-testid="stTab"][aria-selected="true"],
        div[data-testid="stTabs"] [data-baseweb="tab"][aria-selected="true"] {{
            color: {c['accent']} !important;
            font-weight: 600 !important;
            border-bottom: 2px solid {c['accent']} !important;
        }}
        div[data-testid="stTabs"] .react-aria-SelectionIndicator,
        div[data-testid="stTabs"] [data-baseweb="tab-highlight"] {{
            background-color: {c['accent']} !important;
            display: none !important;
        }}
        div[data-testid="stTabs"] > div > button:not([role="tab"]),
        div[data-testid="stTabs"] > div > div > button:not([role="tab"]),
        div[data-testid="stTabs"] button[aria-label*="scroll"] {{
            display: none !important;
        }}

        /* Responsive header & layout breakpoints across Desktop, Tablet, and Mobile */
        @media (max-width: 1024px) {{
            .mm-topbar {{
                grid-template-columns: 1fr auto;
                grid-template-rows: auto auto;
                gap: 0.6rem;
            }}
            .mm-topbar-center {{
                grid-column: 1 / -1;
                grid-row: 2;
                justify-self: start;
                align-items: flex-start;
                text-align: left;
                padding-top: 0.45rem;
                border-top: 1px solid color-mix(in srgb, currentColor 10%, transparent);
                width: 100%;
            }}
        }}
        @media (max-width: 640px) {{
            [data-testid="stMainBlockContainer"] {{
                padding-left: 0.85rem !important;
                padding-right: 0.85rem !important;
                padding-top: 2.85rem !important;
            }}
            .mm-topbar {{
                grid-template-columns: 1fr;
                grid-template-rows: auto auto auto;
                padding: 0.75rem 0.9rem;
            }}
            .mm-topbar-right {{
                justify-self: start;
                justify-content: flex-start;
            }}
            .mm-kpi-card {{
                min-height: 98px;
            }}
            .mm-kpi-value {{
                font-size: 1.32rem;
            }}
            div[data-testid="stTabs"] [role="tablist"],
            div[data-testid="stTabs"] [data-baseweb="tab-list"] {{
                gap: 0.15rem 0.75rem !important;
            }}
        }}
        </style>
        """


def inject_global_css(
    *,
    nav_icon_names: list[str] | None = None,
    group_starts: list[int] | None = None,
) -> None:
    """Inject adaptive Light/Dark SaaS CSS across Login, User, and Admin panels."""
    nav_key = tuple(nav_icon_names) if nav_icon_names else None
    group_key = tuple(group_starts) if group_starts else None
    st.markdown(_build_global_css_markup(nav_key, group_key), unsafe_allow_html=True)


def render_page_header(title: str, subtitle: str, badge: tuple[str, str] | None = None) -> None:
    """Render a consistent theme-adaptive page header with subtitle and optional badge."""
    badge_markup = ""
    if badge is not None:
        label, tone = badge
        badge_markup = f'<span class="mm-badge mm-badge-{html.escape(tone)}">{html.escape(label)}</span>'
    st.markdown(
        f"""
        <div class="mm-page-header">
            <div>
                <div class="mm-page-title">{html.escape(title)}</div>
                <div class="mm-page-sub">{html.escape(subtitle)}</div>
            </div>
            <div>{badge_markup}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_section_title(title: str) -> None:
    """Render a theme-adaptive card/section heading."""
    st.markdown(f'<div class="mm-section-title">{html.escape(title)}</div>', unsafe_allow_html=True)


def render_kpi_card(
    title: str,
    value: str | int | float,
    icon_name: str = "activity",
    *,
    tone: str = "navy",
    subtitle: str | None = None,
) -> None:
    """Render a theme-adaptive SaaS KPI card with Lucide SVG icon and subtle border."""
    icon_color = {
        "success": MOODMENTOR_COLORS["success"],
        "warning": MOODMENTOR_COLORS["warning"],
        "danger": MOODMENTOR_COLORS["danger"],
        "error": MOODMENTOR_COLORS["danger"],
        "accent": MOODMENTOR_COLORS["accent"],
        "blue": MOODMENTOR_COLORS["accent"],
    }.get(tone, "#3B82F6")
    svg = lucide_svg(icon_name, size=15, color=icon_color, stroke_width=1.9)
    sub_html = f'<div class="mm-kpi-sub">{html.escape(subtitle)}</div>' if subtitle else ""
    st.markdown(
        f"""
        <div class="mm-kpi-card">
            <div class="mm-kpi-top">
                <div class="mm-kpi-label">{html.escape(title)}</div>
                <span class="mm-kpi-icon">{svg}</span>
            </div>
            <div class="mm-kpi-value">{html.escape(str(value))}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_disclaimer_banner() -> None:
    """Render the mandatory non-diagnostic decision-support notice."""
    st.markdown(
        '<div class="mm-disclaimer">'
        "<strong>Decision-Support Notice:</strong> MoodMentor provides statistical "
        "estimates of emotional tone from text. It is <strong>not</strong> a medical diagnosis, "
        "mental-health assessment, or substitute for professional care."
        "</div>",
        unsafe_allow_html=True,
    )


def render_info_banner(title: str, message: str, *, tone: str = "blue") -> None:
    """Render a theme-adaptive guidance callout banner."""
    border = MOODMENTOR_COLORS["primary"] if tone == "navy" else MOODMENTOR_COLORS["accent"]
    st.markdown(
        f'<div class="mm-banner" style="border-left-color: {border};">'
        f"<strong>{html.escape(title)}:</strong> {html.escape(message)}</div>",
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, description: str, icon_name: str = "inbox") -> None:
    """Render a theme-adaptive empty-state container with a Lucide SVG icon."""
    svg = lucide_svg(icon_name, size=22, color="currentColor", stroke_width=1.75)
    st.markdown(
        f"""
        <div class="mm-empty-state">
            <div class="mm-empty-icon">{svg}</div>
            <div class="mm-empty-title">{html.escape(title)}</div>
            <div class="mm-empty-desc">{html.escape(description)}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def badge_html(label: str, tone: str = "neutral") -> str:
    """Return an HTML status pill string safely escaped for markdown rendering."""
    return f'<span class="mm-badge mm-badge-{html.escape(tone)}">{html.escape(label)}</span>'


def style_chart(chart: Any, *, height: int | None = None) -> alt.Chart:
    """Apply clean typography, subtle grid opacity, and theme-adaptive styling to Altair charts."""
    styled = (
        chart.configure(background="transparent")
        .configure_view(strokeWidth=0, fill="transparent")
        .configure_axis(
            gridOpacity=0.22,
            domainOpacity=0.28,
            tickOpacity=0.28,
            labelFontSize=11,
            titleFontSize=12,
            titleFontWeight=600,
            titlePadding=8,
            labelFont="Inter, sans-serif",
            titleFont="Inter, sans-serif",
        )
        .configure_legend(
            labelFontSize=11,
            titleFontSize=11,
        )
    )
    if height is not None:
        styled = styled.properties(height=height)
    return styled

"""Admin Panel Streamlit pages integrated into the MoodMentor dashboard."""

from __future__ import annotations

import html
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import streamlit as st

from moodmentor.constants import (
    EKMAN_LABELS,
    VALID_FEEDBACK_CATEGORIES,
    VALID_FEEDBACK_STATUSES,
    VALID_RECOMMENDATION_CATEGORIES,
)
from moodmentor.dashboard.api_client import ApiClientError, MoodMentorApiClient
from moodmentor.dashboard.cache import cached_api_get, invalidate_admin_cache
from moodmentor.dashboard.navigation import (
    ADMIN_GROUP_STARTS,
    ADMIN_NAV_ICONS,
    ADMIN_PAGES,
    render_sidebar_navigation,
    render_top_navbar,
)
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

_STATUS_TONE = {
    "active": "success",
    "inactive": "warning",
    "suspended": "error",
    "resolved": "success",
    "under_review": "blue",
    "pending": "warning",
    "rejected": "error",
}


def _date_preset_selector(key_prefix: str) -> dict[str, str]:
    preset = st.selectbox(
        "Date Range",
        ["All Time", "Today", "Last 7 Days", "Last 30 Days", "Last 90 Days", "Custom Range"],
        key=f"{key_prefix}_preset",
    )
    now = datetime.now(UTC).replace(second=0, microsecond=0)
    today = now.date()
    params: dict[str, str] = {}

    if preset == "Today":
        params["start_date"] = datetime.combine(today, time.min, tzinfo=UTC).isoformat()
        params["end_date"] = datetime.combine(today, time.max, tzinfo=UTC).isoformat()
    elif preset == "Last 7 Days":
        params["start_date"] = (now - timedelta(days=7)).isoformat()
    elif preset == "Last 30 Days":
        params["start_date"] = (now - timedelta(days=30)).isoformat()
    elif preset == "Last 90 Days":
        params["start_date"] = (now - timedelta(days=90)).isoformat()
    elif preset == "Custom Range":
        c1, c2 = st.columns(2)
        with c1:
            sd = st.date_input("Start date", value=today - timedelta(days=30), key=f"{key_prefix}_sd")
        with c2:
            ed = st.date_input("End date", value=today, key=f"{key_prefix}_ed")
        if isinstance(sd, date):
            params["start_date"] = datetime.combine(sd, time.min, tzinfo=UTC).isoformat()
        if isinstance(ed, date):
            params["end_date"] = datetime.combine(ed, time.max, tzinfo=UTC).isoformat()
    return params


def _bar_chart_from_series(
    records: list[dict[str, Any]],
    x_col: str,
    y_col: str,
    title: str,
    color: str = ADMIN_COLORS["accent"],
) -> Any | None:
    if not records:
        return None
    import altair as alt
    import pandas as pd

    df = pd.DataFrame(records)
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, color=color)
        .encode(
            x=alt.X(f"{x_col}:N", title=title),
            y=alt.Y(f"{y_col}:Q", title="Count"),
            tooltip=[x_col, y_col],
        )
    )
    return style_admin_chart(chart, height=250)


def _render_dashboard_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Platform Overview",
        "Operational metrics, emotional tone distributions, and activity trends derived directly from database records.",
        badge=("Database Verified", "navy"),
    )

    with st.container(border=True):
        date_params = _date_preset_selector("dash")

    try:
        with st.spinner("Loading platform overview..."):
            data = cached_api_get(client, "/admin/dashboard", params=date_params, is_admin=True)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    r1_c1, r1_c2, r1_c3 = st.columns(3)
    with r1_c1:
        render_kpi_card("Total Users", data["total_users"], "users", subtitle="Registered accounts")
    with r1_c2:
        render_kpi_card("Active Users", data["active_users"], "check", tone="success", subtitle="Enabled for sign-in")
    with r1_c3:
        render_kpi_card(
            "Inactive Users",
            data["inactive_or_suspended_users"],
            "alert",
            tone="warning",
            subtitle="Inactive or suspended",
        )

    r2_c1, r2_c2, r2_c3 = st.columns(3)
    with r2_c1:
        render_kpi_card("Total Analyses", data["total_analyses"], "activity", tone="accent", subtitle="Processed emotion logs")
    with r2_c2:
        render_kpi_card("Recommendations", data["total_recommendations"], "sparkles", subtitle="Generated suggestions")
    with r2_c3:
        render_kpi_card("Feedback Items", data["total_feedback"], "feedback", subtitle="Ratings and tickets")

    import pandas as pd

    from moodmentor.dashboard.components.charts import build_emotion_chart, build_sentiment_chart

    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            render_section_title("Sentiment Distribution")
            s_chart = build_sentiment_chart(data["sentiment_counts"])
            if s_chart and sum(data["sentiment_counts"].values()) > 0:
                st.altair_chart(s_chart, width="stretch")
            else:
                render_empty_state("No Sentiment Data", "No sentiment analysis records match the selected date range.", icon_name="activity")
    with col2:
        with st.container(border=True):
            render_section_title("7-Class Ekman Emotion Distribution")
            e_chart = build_emotion_chart(data["ekman_emotion_counts"])
            if e_chart and sum(data["ekman_emotion_counts"].values()) > 0:
                st.altair_chart(e_chart, width="stretch")
            else:
                render_empty_state("No Emotion Predictions", "No Ekman emotion predictions match the selected date range.", icon_name="activity")

    col3, col4 = st.columns(2)
    with col3:
        with st.container(border=True):
            render_section_title("User Registration Trends")
            reg_chart = _bar_chart_from_series(
                data["registration_trend"], "date", "count", "Date", "#0EA5E9"
            )
            if reg_chart:
                st.altair_chart(reg_chart, width="stretch")
            else:
                render_empty_state("No Registrations", "No user registrations recorded in the selected range.", icon_name="users")
    with col4:
        with st.container(border=True):
            render_section_title("Analysis Activity")
            granularity = st.radio(
                "Granularity",
                ["Daily", "Weekly", "Monthly"],
                horizontal=True,
                key="dash_gran",
            )
            key_map = {"Daily": "daily_activity", "Weekly": "weekly_activity", "Monthly": "monthly_activity"}
            act_chart = _bar_chart_from_series(
                data[key_map[granularity]], "period", "count", granularity, ADMIN_COLORS["accent"]
            )
            if act_chart:
                st.altair_chart(act_chart, width="stretch")
            else:
                render_empty_state("No Activity", "No analysis activity recorded in the selected range.", icon_name="trends")

    col5, col6, col7 = st.columns(3)
    with col5:
        with st.container(border=True):
            render_section_title("Recommendation Categories")
            if data["recommendation_category_counts"]:
                st.dataframe(
                    pd.DataFrame(
                        [{"Category": k, "Count": v} for k, v in data["recommendation_category_counts"].items()]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                render_empty_state("No Recommendations", "No recommendations generated in this range.", icon_name="sparkles")
    with col6:
        with st.container(border=True):
            render_section_title("Feedback Status Distribution")
            if data["feedback_status_counts"]:
                st.dataframe(
                    pd.DataFrame(
                        [{"Status": k, "Count": v} for k, v in data["feedback_status_counts"].items()]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                render_empty_state("No Feedback", "No feedback items recorded yet.", icon_name="feedback")
    with col7:
        with st.container(border=True):
            render_section_title("Input Source Breakdown")
            if data["source_type_counts"]:
                st.dataframe(
                    pd.DataFrame(
                        [{"Source": k.upper(), "Entries": v} for k, v in data["source_type_counts"].items()]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                render_empty_state("No Input Sources", "No input source breakdown available in this range.", icon_name="analyze")


def _render_user_management_page(client: MoodMentorApiClient, current_admin: dict[str, Any]) -> None:
    render_page_header(
        "User Management",
        "Search registered accounts, inspect aggregate activity, and apply audited lifecycle actions without exposing private text or credentials.",
        badge=("Privacy Protected", "navy"),
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            search = st.text_input("Search by email or user ID", key="adm_u_search")
        with c2:
            status_filter = st.selectbox("Status", ["", "active", "inactive", "suspended"], key="adm_u_stat")
        with c3:
            role_filter = st.selectbox("Role", ["", "user", "admin"], key="adm_u_role")

        f1, f2 = st.columns([3, 1])
        with f1:
            date_params = _date_preset_selector("adm_users")
        with f2:
            page_num = st.number_input("Page", min_value=1, value=1, step=1, key="adm_u_page")

    page_size = 20

    try:
        resp = cached_api_get(
            client,
            "/admin/users",
            params={
                "search": search.strip() or None,
                "status": status_filter or None,
                "role": role_filter or None,
                "limit": page_size,
                "offset": (page_num - 1) * page_size,
                **date_params,
            },
            is_admin=True,
        )
    except ApiClientError as exc:
        st.error(exc.message)
        return

    items = resp["items"]
    st.caption(f"Showing **{len(items)}** of **{resp['total']}** registered account(s).")
    if not items:
        render_empty_state("No Matching Accounts", "Try adjusting your search query, status filter, or date range.", icon_name="users")
        return

    import pandas as pd

    directory_rows = [
        {
            "Email": u["email"],
            "Role": str(u["role"]).upper(),
            "Status": str(u["account_status"]).upper(),
            "Analyses": u["analysis_count"],
            "Created (UTC)": u["created_at"][:19].replace("T", " "),
            "User ID": u["id"],
        }
        for u in items
    ]
    with st.container(border=True):
        render_section_title("Account Directory")
        st.dataframe(pd.DataFrame(directory_rows), width="stretch", hide_index=True)

    for u in items:
        role_val = str(u["role"]).lower()
        stat_val = str(u["account_status"]).lower()
        role_badge = badge_html(role_val.upper(), "navy" if role_val == "admin" else "neutral")
        stat_badge = badge_html(stat_val.upper(), _STATUS_TONE.get(stat_val, "neutral"))

        with st.container(border=True):
            left, right = st.columns([3, 2])
            with left:
                st.markdown(
                    f'<span style="font-weight:700;">{html.escape(str(u["email"]))}</span> &nbsp; {role_badge} &nbsp; {stat_badge}',
                    unsafe_allow_html=True,
                )
                st.caption(
                    f"ID: `{u['id']}` | Created: {u['created_at'][:19].replace('T', ' ')} UTC | "
                    f"Analyses: **{u['analysis_count']}**"
                )
                detail_data = st.session_state.get(f"user_detail_{u['id']}")
                if detail_data:
                    d1, d2, d3, d4 = st.columns(4)
                    d1.metric("Analyses", detail_data["analysis_count"])
                    d2.metric("Suggestions", detail_data["recommendation_count"])
                    d3.metric("Feedback", detail_data["feedback_count"])
                    d4.metric("Analytics Consent", "Yes" if detail_data["consent_analytics"] else "No")
                    st.caption(
                        f"Sentiment breakdown: {detail_data['sentiment_counts']} | "
                        f"Original text retention: `{detail_data['consent_store_text']}`"
                    )

            with right:
                if st.button("Inspect Aggregate Activity", key=f"u_det_{u['id']}", width="stretch"):
                    try:
                        detail = client.admin_get_user(u["id"])
                        st.session_state[f"user_detail_{u['id']}"] = detail
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)

                new_status = st.selectbox(
                    "Set Status",
                    ["active", "inactive", "suspended"],
                    index=["active", "inactive", "suspended"].index(u["account_status"])
                    if u["account_status"] in {"active", "inactive", "suspended"}
                    else 0,
                    key=f"u_sel_{u['id']}",
                )
                confirm_status = st.checkbox("Confirm status change", key=f"u_conf_{u['id']}")
                if confirm_status and new_status != u["account_status"]:
                    st.warning(f"Confirm updating `{u['email']}` to `{new_status}`.")
                if st.button("Apply Status", key=f"u_apply_{u['id']}", disabled=not confirm_status, type="primary"):
                    try:
                        res = client.admin_update_user_status(u["id"], new_status)
                        invalidate_admin_cache(clear_user_views=True)
                        st.success(res["message"])
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)

                if u["id"] != current_admin["id"]:
                    confirm_del = st.checkbox("Confirm permanent deletion", key=f"u_cdel_{u['id']}")
                    if confirm_del:
                        st.warning(f"Permanent action: deleting `{u['email']}` removes all related records.")
                    if st.button("Delete User", key=f"u_del_{u['id']}", disabled=not confirm_del):
                        try:
                            res = client.admin_delete_user(u["id"])
                            invalidate_admin_cache(clear_user_views=True)
                            st.success(res["message"])
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.message)


def _render_emotion_analytics_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Aggregated Emotion Analytics",
        "Anonymized sentiment polarity, 7-class Ekman distributions, model breakdown, and input sources.",
        badge=("Anonymized Only", "navy"),
    )
    st.info(
        "Privacy Notice: Only anonymized aggregate distributions are displayed here. "
        "Private user journal text is never exposed."
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            sentiment = st.selectbox("Sentiment Filter", ["", "positive", "neutral", "negative"], key="ea_sent")
        with c2:
            emotion = st.selectbox("Ekman Emotion Filter", [""] + list(EKMAN_LABELS), key="ea_emo")
        with c3:
            model = st.selectbox("Model Used", ["", "distilbert", "bert"], key="ea_mod")
        with c4:
            date_params = _date_preset_selector("ea")

    try:
        data = cached_api_get(
            client,
            "/admin/emotion-analytics",
            params={
                "sentiment": sentiment or None,
                "emotion": emotion or None,
                "model": model or None,
                **date_params,
            },
            is_admin=True,
        )
        overview = cached_api_get(client, "/admin/dashboard", params=date_params, is_admin=True)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    pcts = data["sentiment_percentages"]
    m1, m2, m3, m4 = st.columns(4)
    with m1:
        render_kpi_card("Total Analyses", data["total_analyses"], "activity")
    with m2:
        render_kpi_card("Positive %", f"{pcts['positive']:.1f}%", "check", tone="success")
    with m3:
        render_kpi_card("Neutral %", f"{pcts['neutral']:.1f}%", "gauge")
    with m4:
        render_kpi_card("Negative %", f"{pcts['negative']:.1f}%", "alert", tone="danger")

    render_section_title("7-Class Ekman Emotion Counts")
    ek_row1 = st.columns(4)
    ek_row2 = st.columns(3)
    for idx, lbl in enumerate(EKMAN_LABELS):
        col_target = ek_row1[idx] if idx < 4 else ek_row2[idx - 4]
        with col_target:
            render_kpi_card(
                lbl.title(),
                data["ekman_emotion_counts"].get(lbl, 0),
                "activity",
                tone="accent",
            )

    import pandas as pd

    from moodmentor.dashboard.components.charts import build_emotion_chart

    col1, col2, col3 = st.columns([1.4, 1, 1])
    with col1:
        with st.container(border=True):
            render_section_title("Ekman Distribution Chart")
            chart = build_emotion_chart(data["ekman_emotion_counts"])
            if chart and sum(data["ekman_emotion_counts"].values()) > 0:
                st.altair_chart(chart, width="stretch")
            else:
                render_empty_state("No Emotion Predictions", "No Ekman emotion predictions match the current filters.", icon_name="activity")
    with col2:
        with st.container(border=True):
            render_section_title("Model Usage Breakdown")
            if data["model_usage_counts"]:
                st.dataframe(
                    pd.DataFrame(
                        [{"Model": k, "Analyses": v} for k, v in data["model_usage_counts"].items()]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                render_empty_state("No Model Usage Data", "No model usage records match the current filters.", icon_name="cpu")
    with col3:
        with st.container(border=True):
            render_section_title("Source Breakdown (Range)")
            src_counts = overview.get("source_type_counts") or {}
            if src_counts:
                st.dataframe(
                    pd.DataFrame(
                        [{"Source": k.upper(), "Entries": v} for k, v in src_counts.items()]
                    ),
                    width="stretch",
                    hide_index=True,
                )
            else:
                render_empty_state("No Source Data", "No analysis sources recorded in this date range.", icon_name="analyze")

    c_d, c_m = st.columns(2)
    with c_d:
        with st.container(border=True):
            render_section_title("Daily Analysis Trend")
            dc = _bar_chart_from_series(data["daily_trends"], "period", "count", "Day", ADMIN_COLORS["accent"])
            if dc:
                st.altair_chart(dc, width="stretch")
            else:
                render_empty_state("No Daily Trends", "No daily trend records available for these filters.", icon_name="trends")
    with c_m:
        with st.container(border=True):
            render_section_title("Monthly Analysis Trend")
            mc = _bar_chart_from_series(data["monthly_trends"], "period", "count", "Month", "#0EA5E9")
            if mc:
                st.altair_chart(mc, width="stretch")
            else:
                render_empty_state("No Monthly Trends", "No monthly trend records available for these filters.", icon_name="trends")


def _render_recommendation_management_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Recommendation Catalog Management",
        "Manage well-being catalog entries, categories, emotion targets, and safety-critical safeguards.",
        badge=("Rule Engine Catalog", "blue"),
    )

    with st.container(border=True):
        c1, c2, c3 = st.columns(3)
        with c1:
            search = st.text_input("Search catalog", key="rec_search")
        with c2:
            cat_filter = st.selectbox("Category", [""] + list(VALID_RECOMMENDATION_CATEGORIES), key="rec_cat")
        with c3:
            active_filter = st.selectbox("Active State", ["All", "Active Only", "Inactive Only"], key="rec_act")

    params: dict[str, Any] = {
        "search": search.strip() or None,
        "category": cat_filter or None,
    }
    if active_filter == "Active Only":
        params["is_active"] = "true"
    elif active_filter == "Inactive Only":
        params["is_active"] = "false"

    with st.expander("Add New Recommendation"):
        with st.form("create_rec_form"):
            new_id = st.text_input("Catalog ID (e.g. mindful-body-scan)")
            new_title = st.text_input("Title")
            new_cat = st.selectbox("Category", list(VALID_RECOMMENDATION_CATEGORIES))
            new_desc = st.text_area("Description")
            new_act = st.text_input("Optional Action")
            new_emos = st.multiselect("Target Emotions", list(EKMAN_LABELS) + ["love"], default=["sadness"])
            new_sents = st.multiselect("Target Sentiments", ["negative", "neutral", "positive"], default=["negative"])
            new_int = st.selectbox("Minimum Intensity", ["low", "moderate", "high"])
            submitted = st.form_submit_button("Create Recommendation", type="primary")
        if submitted:
            try:
                client.admin_create_recommendation(
                    {
                        "catalog_id": new_id,
                        "title": new_title,
                        "category": new_cat,
                        "description": new_desc,
                        "optional_action": new_act,
                        "target_emotions": new_emos,
                        "target_sentiments": new_sents,
                        "min_intensity": new_int,
                        "is_active": True,
                    }
                )
                st.success("Recommendation created.")
                invalidate_admin_cache(clear_user_views=True)
                st.rerun()
            except ApiClientError as exc:
                st.error(exc.message)

    try:
        items = cached_api_get(client, "/admin/recommendations", params=params, is_admin=True)["items"]
    except ApiClientError as exc:
        st.error(exc.message)
        return

    if not items:
        render_empty_state("No Matching Recommendations", "No recommendation catalog items match your filters.", icon_name="sparkles")
        return

    for rec in items:
        cid = rec["catalog_id"]
        active_pill = badge_html("ACTIVE" if rec["is_active"] else "INACTIVE", "success" if rec["is_active"] else "warning")
        cat_pill = badge_html(rec["category"], "blue")
        safety_pill = badge_html("SAFETY-CRITICAL", "error") if rec["is_safety_critical"] else ""

        with st.container(border=True):
            st.markdown(
                f"**{html.escape(str(rec['title']))}** &nbsp; `{html.escape(str(cid))}` &nbsp; "
                f"{cat_pill} &nbsp; {active_pill} {safety_pill}",
                unsafe_allow_html=True,
            )
            st.write(rec["description"])
            st.caption(
                f"Action: {rec['optional_action']} | Emotions: {', '.join(rec['target_emotions'])} | "
                f"Sentiments: {', '.join(rec['target_sentiments'])} | Updated: {rec['updated_at'][:19].replace('T', ' ')}"
            )

            with st.expander(f"Edit `{cid}`"):
                with st.form(f"edit_{cid}"):
                    ed_title = st.text_input("Title", value=rec["title"])
                    ed_desc = st.text_area("Description", value=rec["description"])
                    ed_act = st.text_input("Optional Action", value=rec["optional_action"])
                    ed_cat = st.selectbox(
                        "Category",
                        list(VALID_RECOMMENDATION_CATEGORIES),
                        index=list(VALID_RECOMMENDATION_CATEGORIES).index(rec["category"])
                        if rec["category"] in VALID_RECOMMENDATION_CATEGORIES
                        else 0,
                    )
                    ed_emos = st.multiselect(
                        "Target Emotions",
                        sorted(set(list(EKMAN_LABELS) + ["love"] + rec["target_emotions"])),
                        default=rec["target_emotions"],
                    )
                    ed_sents = st.multiselect(
                        "Target Sentiments",
                        ["negative", "neutral", "positive"],
                        default=rec["target_sentiments"],
                    )
                    ed_active = st.checkbox("Active", value=rec["is_active"])
                    save_btn = st.form_submit_button("Save Changes", type="primary")
                if save_btn:
                    try:
                        client.admin_update_recommendation(
                            cid,
                            {
                                "title": ed_title,
                                "description": ed_desc,
                                "optional_action": ed_act,
                                "category": ed_cat,
                                "target_emotions": ed_emos,
                                "target_sentiments": ed_sents,
                                "is_active": ed_active,
                            },
                        )
                        invalidate_admin_cache(clear_user_views=True)
                        st.success("Updated.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)

            if not rec["is_safety_critical"]:
                c_a, c_b = st.columns(2)
                with c_a:
                    next_state = not rec["is_active"]
                    lbl = "Activate" if next_state else "Deactivate"
                    if st.button(lbl, key=f"rec_tog_{cid}"):
                        try:
                            client.admin_update_recommendation(cid, {"is_active": next_state})
                            invalidate_admin_cache(clear_user_views=True)
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.message)
                with c_b:
                    confirm_del = st.checkbox("Confirm delete", key=f"rec_cd_{cid}")
                    if confirm_del:
                        st.warning(f"Confirm permanent deletion of catalog item `{cid}`.")
                    if st.button("Delete", key=f"rec_del_{cid}", disabled=not confirm_del):
                        try:
                            client.admin_delete_recommendation(cid)
                            invalidate_admin_cache(clear_user_views=True)
                            st.success("Deleted.")
                            st.rerun()
                        except ApiClientError as exc:
                            st.error(exc.message)


def _render_feedback_management_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Feedback & Complaint Management",
        "Review recommendation ratings and user support tickets with full administrative audit logging.",
        badge=("Audited Queue", "navy"),
    )

    with st.container(border=True):
        c1, c2, c3, c4 = st.columns(4)
        with c1:
            search = st.text_input("Search feedback", key="fb_search")
        with c2:
            cat = st.selectbox("Category", [""] + sorted(VALID_FEEDBACK_CATEGORIES), key="fb_cat")
        with c3:
            status_f = st.selectbox("Status", [""] + sorted(VALID_FEEDBACK_STATUSES), key="fb_stat")
        with c4:
            ftype = st.selectbox("Type", ["", "recommendation_rating", "support_ticket"], key="fb_type")

    try:
        resp = cached_api_get(
            client,
            "/admin/feedback",
            params={
                "search": search.strip() or None,
                "category": cat or None,
                "status": status_f or None,
                "feedback_type": ftype or None,
            },
            is_admin=True,
        )
    except ApiClientError as exc:
        st.error(exc.message)
        return

    st.caption(f"Total matching feedback items: **{resp['total']}**")
    if not resp["items"]:
        render_empty_state("No Feedback Items", "No feedback submissions match your active filters.", icon_name="feedback")
        return

    for item in resp["items"]:
        fid = item["id"]
        stat_val = str(item["status"]).lower()
        st_badge = badge_html(stat_val.upper(), _STATUS_TONE.get(stat_val, "neutral"))
        cat_badge = badge_html(item["category"], "blue")
        type_badge = badge_html(item["feedback_type"], "neutral")

        with st.container(border=True):
            st.markdown(
                f"**{html.escape(str(item['subject']))}** &nbsp; {st_badge} &nbsp; {cat_badge} &nbsp; {type_badge}",
                unsafe_allow_html=True,
            )
            st.caption(
                f"Feedback ID: `{fid}` | Submitted: {item['created_at'][:19].replace('T', ' ')} UTC"
                + (f" | Rating: `{item['rating']}`" if item.get("rating") else "")
                + (f" | Recommendation ID: `{item['recommendation_id']}`" if item.get("recommendation_id") else "")
            )
            if item.get("comment"):
                st.info(item["comment"])

            with st.form(f"fb_upd_{fid}"):
                col_s, col_c = st.columns(2)
                with col_s:
                    new_st = st.selectbox(
                        "Review Status",
                        sorted(VALID_FEEDBACK_STATUSES),
                        index=sorted(VALID_FEEDBACK_STATUSES).index(item["status"])
                        if item["status"] in VALID_FEEDBACK_STATUSES
                        else 0,
                    )
                with col_c:
                    new_cat = st.selectbox(
                        "Category",
                        sorted(VALID_FEEDBACK_CATEGORIES),
                        index=sorted(VALID_FEEDBACK_CATEGORIES).index(item["category"])
                        if item["category"] in VALID_FEEDBACK_CATEGORIES
                        else 0,
                    )
                note = st.text_input("Resolution Note", value=item.get("admin_note") or "")
                if st.form_submit_button("Save Review", type="primary"):
                    try:
                        client.admin_update_feedback(
                            fid,
                            {"status": new_st, "category": new_cat, "admin_note": note},
                        )
                        invalidate_admin_cache(clear_user_views=True)
                        st.success("Feedback updated and audited.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)


def _render_model_monitoring_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "AI Model Monitoring",
        "Read-only availability and measured evaluation metrics across BERT, DistilBERT, VADER, and spaCy.",
        badge=("Read-Only Governance", "navy"),
    )
    st.info(
        "Model weights and saved evaluation JSON reports are strictly read-only. "
        "Unmeasured metrics are reported as 'Not available' and model predictions remain uncertain statistical estimates."
    )
    try:
        data = cached_api_get(client, "/admin/models", ttl=30, is_admin=True)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    import pandas as pd

    with st.container(border=True):
        render_section_title("Registered Models & Runtime Availability")
        models_list = data.get("models") or []
        if models_list:
            m_cols = st.columns(min(len(models_list), 4))
            for idx, m in enumerate(models_list[:4]):
                avail = bool(m.get("available"))
                with m_cols[idx]:
                    render_kpi_card(
                        str(m.get("name", "Model")).upper(),
                        "Ready" if avail else "Unavailable",
                        "cpu" if avail else "alert",
                        tone="success" if avail else "warning",
                        subtitle=str(m.get("model_type") or m.get("version") or "Registered model"),
                    )
            st.dataframe(pd.DataFrame(models_list), width="stretch", hide_index=True)
        else:
            render_empty_state("No Models Listed", "No runtime model metadata was returned by the backend.", icon_name="cpu")

    eval_records = (data.get("evaluations") or {}).get("records") or []
    with st.container(border=True):
        render_section_title("Measured Evaluation Reports (Validation vs Test)")
        if not eval_records:
            render_empty_state("No Evaluation Reports", "No evaluation JSON files found under `models/`.", icon_name="reports")
            return

        def _fmt_metric(value: Any, decimals: int = 4) -> str:
            if value is None:
                return "Not available"
            return f"{float(value):.{decimals}f}"

        formatted = [
            {
                "Report": str(r["report_name"]),
                "Model": str(r["model_name"]),
                "Split": str(r["split_type"]),
                "Dataset": str(r["dataset"]),
                "Accuracy": _fmt_metric(r["accuracy"]),
                "Precision": _fmt_metric(r["precision"]),
                "Recall": _fmt_metric(r["recall"]),
                "Macro F1": _fmt_metric(r["macro_f1"]),
                "Micro F1": _fmt_metric(r["micro_f1"]),
                "Latency (ms)": _fmt_metric(r["latency_ms"], decimals=2),
                "Eval Date": str((r["evaluation_date"] or "Not available")[:19]),
            }
            for r in eval_records
        ]
        st.dataframe(pd.DataFrame(formatted), width="stretch", hide_index=True)

    chart_rows = [
        {
            "Label": f"{r['model_name']} | {r['dataset']} ({r['split_type']})",
            "Macro F1": float(r["macro_f1"]),
        }
        for r in eval_records
        if r.get("macro_f1") is not None
    ]
    if chart_rows:
        import altair as alt

        with st.container(border=True):
            render_section_title("Macro F1 Comparison")
            df_c = pd.DataFrame(chart_rows)
            chart = (
                alt.Chart(df_c)
                .mark_bar(cornerRadiusTopRight=4, cornerRadiusBottomRight=4, color=ADMIN_COLORS["accent"])
                .encode(
                    x=alt.X("Macro F1:Q", scale=alt.Scale(domain=[0, 1]), title="Macro F1 Score"),
                    y=alt.Y("Label:N", sort="-x", title="Model & Evaluation Split"),
                    tooltip=["Label", "Macro F1"],
                )
            )
            st.altair_chart(style_admin_chart(chart, height=290), width="stretch")


def _render_reports_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Admin Reports & Anonymized Exports",
        "Generate CSV and PDF platform governance reports without private user text, passwords, or tokens.",
        badge=("Sanitized Export", "success"),
    )

    with st.container(border=True):
        date_params = _date_preset_selector("adm_rep")

    try:
        preview = cached_api_get(client, "/admin/dashboard", params=date_params, is_admin=True)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    c1, c2, c3 = st.columns(3)
    with c1:
        render_kpi_card("Users in Range", preview["total_users"], "users")
    with c2:
        render_kpi_card("Analyses in Range", preview["total_analyses"], "activity", tone="accent")
    with c3:
        render_kpi_card("Feedback in Range", preview["total_feedback"], "feedback")


    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            render_section_title("CSV Platform Report")
            st.caption("Includes formula-injection protection and anonymized aggregate tables.")
            if st.button("Prepare Admin CSV Report", type="primary"):
                try:
                    st.session_state["adm_csv_bytes"] = client.admin_download_csv(**date_params)
                except ApiClientError as exc:
                    st.error(exc.message)
            if st.session_state.get("adm_csv_bytes"):
                st.download_button(
                    "Download Admin CSV",
                    data=st.session_state["adm_csv_bytes"],
                    file_name="moodmentor_admin_report.csv",
                    mime="text/csv",
                )
    with col2:
        with st.container(border=True):
            render_section_title("PDF Executive Summary")
            st.caption("Formatted report with XML escaping and model evaluation overview.")
            if st.button("Prepare Admin PDF Report", type="primary"):
                try:
                    st.session_state["adm_pdf_bytes"] = client.admin_download_pdf(**date_params)
                except ApiClientError as exc:
                    st.error(exc.message)
            if st.session_state.get("adm_pdf_bytes"):
                st.download_button(
                    "Download Admin PDF",
                    data=st.session_state["adm_pdf_bytes"],
                    file_name="moodmentor_admin_report.pdf",
                    mime="application/pdf",
                )


def _render_security_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Security, System Health & Immutable Audit Logs",
        "Monitor runtime connectivity, authentication warnings, upload errors, and immutable audit trails.",
        badge=("Audit Protected", "navy"),
    )
    try:
        health = cached_api_get(client, "/admin/system/health", is_admin=True)
        audit_data = cached_api_get(client, "/admin/system/audit-logs", params={"limit": 100}, is_admin=True)
        sec_data = cached_api_get(client, "/admin/system/security-events", params={"limit": 100}, is_admin=True)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    import pandas as pd

    c1, c2, c3, c4, c5 = st.columns(5)
    with c1:
        render_kpi_card("API Status", health["status"].upper(), "check", tone="success")
    with c2:
        db_ok = bool(health["database_connected"])
        render_kpi_card("DB Connected", "Yes" if db_ok else "No", "database", tone="success" if db_ok else "danger")
    with c3:
        failed_logins = health["failed_login_count"]
        render_kpi_card("Failed Logins", failed_logins, "lock", tone="warning" if failed_logins else "navy")
    with c4:
        upload_errs = health["file_processing_error_count"]
        render_kpi_card("Upload Errors", upload_errs, "alert", tone="warning" if upload_errs else "navy")
    with c5:
        render_kpi_card("Audit Records", health["audit_log_count"], "shield")

    st.caption(
        f"Environment: `{health['app_env']}` | DB Backend: `{health['database_backend']}` | "
        f"Default Model: `{health['default_model']}` | Version: `{health['version']}`"
    )

    with st.container(border=True):
        render_section_title("Recent Administrative Audit Logs (Read-Only)")
        if audit_data["items"]:
            st.dataframe(pd.DataFrame(audit_data["items"]), width="stretch", hide_index=True)
        else:
            render_empty_state("No Audit Entries", "No administrative audit log entries recorded yet.", icon_name="shield")

    with st.container(border=True):
        render_section_title("Recent Security & Operational Events")
        if sec_data["items"]:
            st.dataframe(pd.DataFrame(sec_data["items"]), width="stretch", hide_index=True)
        else:
            render_empty_state("No Security Events", "No security or operational warning events recorded yet.", icon_name="alert")


def _perform_admin_logout(client: MoodMentorApiClient) -> None:
    """Revoke current admin JWT, clear session state, and return to login."""
    invalidate_admin_cache()
    try:
        client.logout()
    except ApiClientError:
        pass
    st.session_state["auth_token"] = None
    st.session_state["current_user"] = None
    st.session_state.pop("adm_csv_bytes", None)
    st.session_state.pop("adm_pdf_bytes", None)
    st.rerun()


def _render_admin_profile_page(client: MoodMentorApiClient, admin_user: dict[str, Any]) -> None:
    render_page_header(
        "Admin Profile & Account Security",
        "Inspect administrator identity details and update your account password using bcrypt verification.",
        badge=("Administrator", "navy"),
    )

    col_info, col_pw = st.columns([1, 1.3])
    with col_info:
        with st.container(border=True):
            render_section_title("Account Summary")
            role_label = admin_user.get("role", "admin").upper()
            stat_label = str(admin_user["account_status"]).lower()
            safe_email = html.escape(str(admin_user["email"]))
            safe_created = html.escape(str(admin_user["created_at"])[:19].replace("T", " "))
            st.markdown(
                f"**Email:** `{safe_email}`<br/>"
                f"**Role:** {badge_html(role_label, 'navy')}<br/>"
                f"**Status:** {badge_html(stat_label.upper(), _STATUS_TONE.get(stat_label, 'neutral'))}<br/>"
                f"**Created:** `{safe_created} UTC`",
                unsafe_allow_html=True,
            )
            st.caption(
                "Role elevation cannot be altered from profile settings; "
                "administrator bootstrap requires `moodmentor create-admin`. "
                "Use Log Out in the sidebar footer to end this session."
            )

    with col_pw:
        with st.container(border=True):
            render_section_title("Change Password")
            with st.form("admin_pw_form"):
                cur_pw = st.text_input("Current Password", type="password")
                new_pw = st.text_input("New Password (min 8 chars)", type="password")
                conf_pw = st.text_input("Confirm New Password", type="password")
                submit = st.form_submit_button("Update Password", type="primary")
            if submit:
                if new_pw != conf_pw:
                    st.error("New password and confirmation do not match.")
                else:
                    try:
                        res = client.admin_change_password(cur_pw, new_pw)
                        invalidate_admin_cache()
                        st.session_state["auth_token"] = None
                        st.session_state["current_user"] = None
                        st.session_state["auth_notice"] = (
                            f"{res['message']} Prior sessions have been invalidated; "
                            "please sign in with your new password."
                        )
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)


def render_admin_shell(client: MoodMentorApiClient, admin_user: dict[str, Any]) -> None:
    """Render the complete SaaS Admin Console sidebar, top navbar, and selected page."""
    inject_global_css(nav_icon_names=ADMIN_NAV_ICONS, group_starts=ADMIN_GROUP_STARTS)

    page = render_sidebar_navigation(
        user=admin_user,
        panel_label="Admin Console",
        nav_label="Admin Navigation",
        pages=ADMIN_PAGES,
        radio_key="admin_nav_radio",
        logout_button_key="admin_sidebar_logout_btn",
        on_logout=lambda: _perform_admin_logout(client),
        footer_note="RBAC and immutable audit logging active.",
    )

    render_top_navbar(
        page_title=page,
        breadcrumb_root="Admin Console",
        panel_subtitle="Emotional Tone & Well-Being",
        user=admin_user,
    )

    if page == "Dashboard":
        _render_dashboard_page(client)
    elif page == "User Management":
        _render_user_management_page(client, admin_user)
    elif page == "Emotion Analytics":
        _render_emotion_analytics_page(client)
    elif page == "Recommendation Management":
        _render_recommendation_management_page(client)
    elif page == "Feedback Management":
        _render_feedback_management_page(client)
    elif page == "AI Model Monitoring":
        _render_model_monitoring_page(client)
    elif page == "Reports and Analytics":
        _render_reports_page(client)
    elif page == "Security and System":
        _render_security_page(client)
    elif page == "Admin Profile":
        _render_admin_profile_page(client, admin_user)

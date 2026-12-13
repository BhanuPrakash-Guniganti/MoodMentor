"""Streamlit analytics dashboard and user workflow for MoodMentor."""

from __future__ import annotations

import html
import threading
from datetime import UTC, date, datetime, time, timedelta
from typing import Any

import streamlit as st

from moodmentor.config import get_settings
from moodmentor.constants import ALL_RECOMMENDATION_CATEGORIES
from moodmentor.dashboard.api_client import ApiClientError, MoodMentorApiClient
from moodmentor.dashboard.cache import cached_api_get, invalidate_user_cache
from moodmentor.dashboard.navigation import (
    USER_GROUP_STARTS,
    USER_NAV_ICONS,
    USER_PAGES,
    render_sidebar_navigation,
    render_top_navbar,
)
from moodmentor.dashboard.styles import (
    badge_html,
    inject_global_css,
    render_disclaimer_banner,
    render_empty_state,
    render_info_banner,
    render_kpi_card,
    render_page_header,
    render_section_title,
)

st.set_page_config(
    page_title="MoodMentor — Emotional Tone & Well-Being",
    page_icon=":material/psychology:",
    layout="wide",
    initial_sidebar_state="expanded",
)

_SENTIMENT_TONE = {
    "positive": "success",
    "neutral": "neutral",
    "negative": "error",
}

_FEEDBACK_TONE = {
    "accepted": "success",
    "rejected": "error",
    "pending": "warning",
}

_UI_WARMUP_LOCK = threading.Lock()
_UI_WARMUP_DONE = False


def _preload_dashboard_analytics() -> None:
    """Import analytics libraries once in background after the login screen renders."""
    global _UI_WARMUP_DONE
    with _UI_WARMUP_LOCK:
        if _UI_WARMUP_DONE:
            return
        try:
            import altair  # noqa: F401
            import pandas  # noqa: F401

            from moodmentor.dashboard.components import charts  # noqa: F401

            _UI_WARMUP_DONE = True
        except Exception:
            pass


@st.cache_resource(show_spinner=False)
def _schedule_dashboard_warmup() -> bool:
    """Trigger one idempotent background UI analytics preload per Streamlit server process."""
    timer = threading.Timer(0.1, _preload_dashboard_analytics)
    timer.daemon = True
    timer.name = "moodmentor-ui-warmup"
    timer.start()
    return True


def _init_session_state() -> None:
    defaults = {
        "auth_token": None,
        "current_user": None,
        "last_analysis": None,
        "last_batch": None,
        "latest_recommendations": [],
        "demo_local_mode": False,
    }
    for key, value in defaults.items():
        if key not in st.session_state:
            st.session_state[key] = value


def _get_api_client() -> MoodMentorApiClient:
    settings = get_settings()
    return MoodMentorApiClient(
        base_url=settings.api_base_url,
        token=st.session_state.get("auth_token"),
    )


def _perform_user_logout(client: MoodMentorApiClient) -> None:
    """Revoke user token, clear session state, and return to login."""
    invalidate_user_cache(client.token)
    try:
        client.logout()
    except ApiClientError:
        pass
    st.session_state["auth_token"] = None
    st.session_state["current_user"] = None
    for key in (
        "last_analysis",
        "last_batch",
        "export_csv_bytes",
        "export_pdf_bytes",
    ):
        st.session_state.pop(key, None)
    st.session_state["latest_recommendations"] = []
    st.rerun()


def _perform_login(
    client: MoodMentorApiClient,
    *,
    email: str,
    password: str,
    require_admin_portal: bool = False,
) -> None:
    """Authenticate via /auth/login, verify actual backend role, and route safely."""
    try:
        with st.spinner("Signing in..."):
            token_data = client.login(email, password)
            access_token = token_data["access_token"]
            authed = MoodMentorApiClient(get_settings().api_base_url, token=access_token)
            user_profile = token_data.get("user") or authed.me()
            actual_role = user_profile.get("role")

            if require_admin_portal and actual_role != "admin":
                try:
                    authed.logout()
                except ApiClientError:
                    pass
                st.session_state["auth_token"] = None
                st.session_state["current_user"] = None
                st.error(
                    "Access denied: this account does not have administrator privileges. "
                    "Please sign in using the User Login tab."
                )
                return

            st.session_state["auth_token"] = access_token
            st.session_state["current_user"] = user_profile
        st.success("Logged in successfully.")
        st.rerun()
    except ApiClientError as exc:
        st.error(exc.message)


def _render_auth_screen(client: MoodMentorApiClient) -> None:
    _schedule_dashboard_warmup()
    demo_enabled = get_settings().enable_demo_mode
    render_top_navbar(
        page_title="Sign In & Account Access",
        breadcrumb_root="Authentication Portal",
        panel_subtitle="Emotional Tone & Well-Being",
        user=None,
        public_badge="Demo Mode Active" if demo_enabled else "Secure Sign-In",
    )

    _, center_col, _ = st.columns([0.45, 3.1, 0.45])
    with center_col:
        st.title("Sign in to MoodMentor")
        st.caption(
            "Emotional Tone Analysis and Well-Being Decision-Support Platform. "
            "Sign in or create a private workspace account."
        )
        render_disclaimer_banner()
        auth_notice = st.session_state.pop("auth_notice", None)
        if auth_notice:
            st.success(auth_notice)

        with st.container(border=True):
            if demo_enabled:
                tab_user_login, tab_admin_login, tab_register, tab_m1_preview = st.tabs(
                    ["User Login", "Admin Login", "Create Account", "Offline M1 Baseline Preview"]
                )
            else:
                tab_user_login, tab_admin_login, tab_register = st.tabs(
                    ["User Login", "Admin Login", "Create Account"]
                )
                tab_m1_preview = None

            with tab_user_login:
                render_info_banner(
                    "User Workspace",
                    "Sign in to analyze written entries, inspect trends, and manage optional suggestions.",
                    tone="blue",
                )
                with st.form("user_login_form"):
                    email = st.text_input("Email", placeholder="name@example.com")
                    password = st.text_input(
                        "Password",
                        type="password",
                        help="Use the eye icon on the right to toggle password visibility.",
                    )
                    submitted = st.form_submit_button("User Log In", type="primary")
                if submitted:
                    _perform_login(
                        client,
                        email=email,
                        password=password,
                        require_admin_portal=False,
                    )

            with tab_admin_login:
                render_info_banner(
                    "Administrator Console",
                    "Restricted to administrator accounts provisioned via moodmentor create-admin. "
                    "Permissions are verified server-side.",
                    tone="navy",
                )
                with st.form("admin_login_form"):
                    admin_email = st.text_input("Admin Email", placeholder="admin@example.com")
                    admin_password = st.text_input(
                        "Admin Password",
                        type="password",
                        help="Use the eye icon on the right to toggle password visibility.",
                    )
                    admin_submitted = st.form_submit_button("Admin Log In", type="primary")
                if admin_submitted:
                    _perform_login(
                        client,
                        email=admin_email,
                        password=admin_password,
                        require_admin_portal=True,
                    )

            with tab_register:
                st.caption(
                    "Public registration provisions a standard User account only. "
                    "Use the eye toggle in the password field to verify characters."
                )
                with st.form("register_form"):
                    reg_email = st.text_input("Email address", placeholder="name@example.com")
                    reg_password = st.text_input("Password (min 8 chars)", type="password")
                    st.markdown("**Privacy & Consent Settings**")
                    consent_analytics = st.checkbox(
                        "Save my sentiment & emotion analysis history (no raw text unless enabled below)",
                        value=True,
                    )
                    consent_store_text = st.checkbox(
                        "Store my original journal text in my private history (optional)",
                        value=False,
                    )
                    reg_submit = st.form_submit_button("Create Account", type="primary")

                if reg_submit:
                    try:
                        with st.spinner("Creating account..."):
                            client.register(
                                reg_email,
                                reg_password,
                                consent_store_text=consent_store_text,
                                consent_analytics=consent_analytics,
                            )
                            token_data = client.login(reg_email, reg_password)
                            st.session_state["auth_token"] = token_data["access_token"]
                            user_profile = token_data.get("user")
                            if user_profile is None:
                                authed = MoodMentorApiClient(
                                    get_settings().api_base_url, token=token_data["access_token"]
                                )
                                user_profile = authed.me()
                            st.session_state["current_user"] = user_profile
                        st.success("Account created and signed in.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)

            if tab_m1_preview is not None:
                with tab_m1_preview:
                    st.info(
                        "Local Baseline Preview: Runs NLTK/spaCy preprocessing and VADER polarity "
                        "without saving history or calling authenticated API routes."
                    )
                    _render_m1_local_analyzer()


def _render_m1_local_analyzer() -> None:
    mode = st.radio("Input Source", ["Direct Text", "Upload TXT", "Upload CSV"], horizontal=True)
    if mode == "Direct Text":
        raw_text = st.text_area("Enter text for baseline VADER analysis", height=130)
        st.caption(f"{len(raw_text)} characters · {len(raw_text.split())} words")
        if st.button("Analyze Baseline Sentiment", key="m1_text_btn", type="primary"):
            try:
                from moodmentor.ingestion.text_input import ingest_text
                from moodmentor.sentiment.sentiment_service import analyze_entry_sentiment

                entry = ingest_text(raw_text, source_type="text")
                report = analyze_entry_sentiment(entry)
                st.success(f"Sentiment: **{report.sentiment_label.upper()}** (Compound: {report.compound_score:+.4f})")
                c1, c2, c3, c4 = st.columns(4)
                with c1:
                    render_kpi_card("Positive", f"{report.positive_score:.3f}", "check", tone="success")
                with c2:
                    render_kpi_card("Negative", f"{report.negative_score:.3f}", "alert", tone="danger")
                with c3:
                    render_kpi_card("Neutral", f"{report.neutral_score:.3f}", "activity", tone="navy")
                with c4:
                    render_kpi_card("Compound", f"{report.compound_score:+.3f}", "trends", tone="accent")
                with st.expander("Preprocessing Details"):
                    st.write("Cleaned text:", report.preprocessing.cleaned_text)
                    st.write("Tokens:", report.preprocessing.tokens)
                    st.write("Filtered tokens:", report.preprocessing.filtered_tokens)
                    st.write("Lemmatized text:", report.preprocessing.lemmatized_text)
            except Exception as exc:
                st.error(str(exc))
    elif mode == "Upload TXT":
        txt_file = st.file_uploader("Upload UTF-8 .txt file", type=["txt"], key="m1_txt")
        split_lines = st.checkbox("Treat each non-empty line as a separate entry", value=True, key="m1_split")
        if txt_file and st.button("Analyze TXT File", key="m1_txt_btn", type="primary"):
            try:
                import pandas as pd

                from moodmentor.ingestion.file_upload import ingest_txt_bytes
                from moodmentor.sentiment.sentiment_service import analyze_entry_sentiment

                batch = ingest_txt_bytes(txt_file.getvalue(), txt_file.name, split_lines=split_lines)
                reports = [analyze_entry_sentiment(e) for e in batch.entries]
                df = pd.DataFrame(
                    [
                        {
                            "entry_id": r.entry_id,
                            "sentiment": r.sentiment_label,
                            "positive": r.positive_score,
                            "negative": r.negative_score,
                            "neutral": r.neutral_score,
                            "compound": r.compound_score,
                            "lemmatized_text": r.preprocessing.lemmatized_text,
                        }
                        for r in reports
                    ]
                )
                st.dataframe(df, width="stretch", hide_index=True)
            except Exception as exc:
                st.error(str(exc))
    else:
        csv_file = st.file_uploader("Upload UTF-8 .csv file", type=["csv"], key="m1_csv")
        if csv_file:
            try:
                from moodmentor.ingestion.file_upload import inspect_csv_columns

                cols = inspect_csv_columns(csv_file.getvalue(), csv_file.name)
                default_idx = cols.index("text") if "text" in cols else 0
                selected_col = st.selectbox("Select text column", cols, index=default_idx, key="m1_col")
                if st.button("Analyze CSV File", key="m1_csv_btn", type="primary"):
                    import pandas as pd

                    from moodmentor.ingestion.file_upload import ingest_csv_bytes
                    from moodmentor.sentiment.sentiment_service import analyze_entry_sentiment

                    batch = ingest_csv_bytes(csv_file.getvalue(), csv_file.name, text_column=selected_col)
                    for w in batch.warnings:
                        st.warning(w)
                    reports = [analyze_entry_sentiment(e) for e in batch.entries]
                    df = pd.DataFrame(
                        [
                            {
                                "entry_id": r.entry_id,
                                "sentiment": r.sentiment_label,
                                "compound": r.compound_score,
                                "positive": r.positive_score,
                                "negative": r.negative_score,
                                "neutral": r.neutral_score,
                                "status": r.processing_status,
                            }
                            for r in reports
                        ]
                    )
                    st.dataframe(df, width="stretch", hide_index=True)
            except Exception as exc:
                st.error(str(exc))


def _render_recommendation_cards(client: MoodMentorApiClient, cards: list[dict[str, Any]], key_prefix: str) -> None:
    if not cards:
        render_empty_state(
            "No Suggestions Generated Yet",
            "Analyze text in Text Analysis to generate optional well-being suggestions.",
            icon_name="sparkles",
        )
        return

    for idx, rec in enumerate(cards):
        status_val = str(rec.get("feedback_status", "pending")).lower()
        cat_badge = badge_html(rec["category"], "blue")
        status_badge = badge_html(status_val.upper(), _FEEDBACK_TONE.get(status_val, "warning"))

        with st.container(border=True):
            st.markdown(
                f"### {html.escape(str(rec['title']))} &nbsp; {cat_badge} &nbsp; {status_badge}",
                unsafe_allow_html=True,
            )
            st.write(rec["description"])
            st.markdown(f"**Suggested optional action:** {rec['optional_action']}")
            st.caption(f"Rationale: {rec['reason']}")
            st.caption(rec["disclaimer"])

            col_a, col_r, col_c = st.columns([1, 1, 3])
            with col_c:
                comment = st.text_input(
                    "Optional feedback note",
                    key=f"{key_prefix}_note_{rec['recommendation_id']}_{idx}",
                    label_visibility="collapsed",
                    placeholder="Optional note on relevance or helpfulness...",
                )
            with col_a:
                if st.button("Accept / Helpful", key=f"{key_prefix}_acc_{rec['recommendation_id']}_{idx}", type="primary"):
                    try:
                        client.submit_feedback(rec["recommendation_id"], "accepted", comment or None)
                        rec["feedback_status"] = "accepted"
                        invalidate_user_cache(client.token)
                        st.success("Marked as helpful.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)
            with col_r:
                if st.button("Reject / Not Now", key=f"{key_prefix}_rej_{rec['recommendation_id']}_{idx}"):
                    try:
                        client.submit_feedback(rec["recommendation_id"], "rejected", comment or None)
                        rec["feedback_status"] = "rejected"
                        invalidate_user_cache(client.token)
                        st.info("Feedback recorded.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)


def _render_main_dashboard(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Workspace Overview",
        "Review recent emotional tone predictions, sentiment polarity balance, and feedback acceptance metrics.",
        badge=("Personal Workspace", "navy"),
    )
    render_disclaimer_banner()

    try:
        with st.spinner("Loading workspace analytics..."):
            trends = cached_api_get(client, "/history/trends")
    except ApiClientError as exc:
        st.error(exc.message)
        return

    fb = trends["feedback_summary"]
    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Total Analyses", trends["total_analyses"], "analyze", subtitle="Saved entries")
    with c2:
        render_kpi_card(
            "Positive Entries",
            trends["sentiment_counts"].get("positive", 0),
            "check",
            tone="success",
            subtitle="VADER positive polarity",
        )
    with c3:
        render_kpi_card(
            "Negative Entries",
            trends["sentiment_counts"].get("negative", 0),
            "alert",
            tone="danger",
            subtitle="VADER negative polarity",
        )
    with c4:
        render_kpi_card(
            "Acceptance Rate",
            f"{fb['acceptance_rate_pct']:.1f}%",
            "feedback",
            tone="accent",
            subtitle=f"{fb['accepted']} of {fb['total']} rated",
        )

    if trends["total_analyses"] == 0:
        render_empty_state(
            "No Saved Analyses Yet",
            "Select Text Analysis from the sidebar to submit your first reflection, TXT file, or CSV dataset.",
            icon_name="analyze",
        )
        return

    try:
        history = cached_api_get(client, "/history", params={"limit": 5, "offset": 0})
    except ApiClientError as exc:
        st.error(exc.message)
        return

    import pandas as pd

    from moodmentor.dashboard.components.charts import build_emotion_chart, build_sentiment_chart

    col1, col2 = st.columns(2)
    with col1:
        with st.container(border=True):
            render_section_title("Sentiment Distribution")
            chart = build_sentiment_chart(trends["sentiment_counts"])
            if chart is not None:
                st.altair_chart(chart, width="stretch")
            else:
                render_empty_state("No Sentiment Data", "Analyze an entry to inspect sentiment polarity.")
    with col2:
        with st.container(border=True):
            render_section_title("Emotion Distribution")
            emo_chart = build_emotion_chart(trends["emotion_counts"])
            if emo_chart is not None:
                st.altair_chart(emo_chart, width="stretch")
            else:
                render_empty_state("No Emotion Data", "Analyze an entry to view emotion counts.")

    with st.container(border=True):
        render_section_title("Recent Analyses")
        rows = [
            {
                "Date (UTC)": item["created_at"][:19].replace("T", " "),
                "Sentiment": item["sentiment"]["label"],
                "Compound": item["sentiment"]["compound"],
                "Emotions": ", ".join(f"{e['label']} ({e['confidence']:.0%})" for e in item["emotions"]),
                "Intensity": (item.get("intensity") or {}).get("level", "undetermined"),
                "Model": item["model"]["name"],
            }
            for item in history["items"]
        ]
        st.dataframe(pd.DataFrame(rows), width="stretch", hide_index=True)


def _render_analyze_page(client: MoodMentorApiClient, user: dict[str, Any]) -> None:
    render_page_header(
        "Text & File Analysis",
        "Analyze reflections, TXT documents, or CSV batches using VADER sentiment and DistilBERT/BERT classifiers.",
        badge=("Inference Engine", "blue"),
    )
    render_disclaimer_banner()

    with st.container(border=True):
        col_model, col_save = st.columns([1, 2])
        with col_model:
            model_choice = st.selectbox("Emotion Model", ["distilbert", "bert"], index=0)
        with col_save:
            save_history = st.checkbox(
                "Save analysis to my history (respects your account consent preferences)",
                value=bool(user.get("consent_analytics", True)),
            )

    with st.container(border=True):
        tab_text, tab_txt, tab_csv = st.tabs(["Direct Text", "TXT File Upload", "CSV File Upload"])

        with tab_text:
            text_input = st.text_area(
                "Write or paste text (journal entry, reflection, email, or chat message)",
                height=150,
                placeholder="Example: I feel overwhelmed by my workload today, though grateful for a supportive friend.",
            )
            word_count = len(text_input.split()) if text_input.strip() else 0
            st.caption(f"{len(text_input)} characters · {word_count} words")
            source_type = st.selectbox("Source Type", ["text", "api"], index=0)
            if st.button("Analyze Text", type="primary"):
                try:
                    with st.spinner("Running preprocessing, VADER, and emotion classifier..."):
                        result = client.analyze_text(
                            text=text_input,
                            model=model_choice,
                            save_history=save_history,
                            source_type=source_type,
                        )
                        st.session_state["last_analysis"] = result
                        recs = client.generate_recommendations(
                            analysis_id=result["analysis_id"] if result["saved_to_history"] else None,
                            emotions=result["all_emotion_scores"],
                            sentiment_label=result["sentiment"]["label"],
                            intensity_level=result["intensity"]["level"],
                            is_low_confidence=result["is_low_confidence"],
                        )
                        st.session_state["latest_recommendations"] = recs["recommendations"]
                        invalidate_user_cache(client.token)
                except ApiClientError as exc:
                    st.error(exc.message)

        with tab_txt:
            uploaded_txt = st.file_uploader("Upload a UTF-8 .txt file", type=["txt"])
            split_lines = st.checkbox("Analyze each non-empty line as a separate entry", value=True)
            if uploaded_txt and st.button("Analyze TXT File", type="primary"):
                try:
                    with st.spinner("Analyzing TXT entries..."):
                        batch_res = client.analyze_upload(
                            filename=uploaded_txt.name,
                            file_bytes=uploaded_txt.getvalue(),
                            model=model_choice,
                            save_history=save_history,
                            split_txt_lines=split_lines,
                        )
                        st.session_state["last_batch"] = batch_res
                        invalidate_user_cache(client.token)
                except ApiClientError as exc:
                    st.error(exc.message)

        with tab_csv:
            uploaded_csv = st.file_uploader("Upload a UTF-8 .csv file", type=["csv"])
            if uploaded_csv:
                try:
                    from moodmentor.ingestion.file_upload import inspect_csv_columns

                    cols = inspect_csv_columns(uploaded_csv.getvalue(), uploaded_csv.name)
                    default_idx = cols.index("text") if "text" in cols else 0
                    selected_col = st.selectbox("Text column", cols, index=default_idx)
                    if st.button("Analyze CSV File", type="primary"):
                        with st.spinner("Batch analyzing CSV rows..."):
                            batch_res = client.analyze_upload(
                                filename=uploaded_csv.name,
                                file_bytes=uploaded_csv.getvalue(),
                                model=model_choice,
                                text_column=selected_col,
                                save_history=save_history,
                            )
                            st.session_state["last_batch"] = batch_res
                            invalidate_user_cache(client.token)
                except Exception as exc:
                    st.error(str(exc))

    last = st.session_state.get("last_analysis")
    if last:
        import pandas as pd

        with st.container(border=True):
            render_section_title("Latest Analysis Result")
            s = last["sentiment"]
            c1, c2, c3, c4 = st.columns(4)
            with c1:
                render_kpi_card(
                    "Sentiment",
                    s["label"].upper(),
                    "activity",
                    tone=_SENTIMENT_TONE.get(s["label"].lower(), "navy"),
                )
            with c2:
                render_kpi_card("Compound Score", f"{s['compound']:+.3f}", "trends", tone="accent")
            with c3:
                render_kpi_card(
                    "Estimated Intensity",
                    last["intensity"]["level"].title(),
                    "gauge",
                    subtitle="Non-clinical estimate",
                )
            with c4:
                render_kpi_card(
                    "Model",
                    last["model"]["name"].upper(),
                    "cpu",
                    subtitle=last["model"]["version"],
                )

            st.caption(last["confidence_note"])
            if last["is_low_confidence"]:
                st.warning("Prediction confidence is relatively low; interpret predicted emotions cautiously.")

            emo_df = pd.DataFrame(last["emotions"])
            if not emo_df.empty:
                st.markdown("**Predicted Emotions & Confidence Estimates**")
                st.dataframe(emo_df, width="stretch", hide_index=True)

            with st.expander("NLP Preprocessing Details"):
                prep = last["preprocessing"]
                st.write("**Cleaned Text:**", prep["cleaned_text"])
                st.write("**Tokens:**", prep["tokens"])
                st.write("**Filtered Tokens:**", prep["filtered_tokens"])
                st.write("**Lemmatized Text:**", prep["lemmatized_text"])

        render_section_title("Optional Well-Being Suggestions")
        _render_recommendation_cards(
            client,
            st.session_state.get("latest_recommendations", []),
            key_prefix="analyze_recs",
        )

    last_batch = st.session_state.get("last_batch")
    if last_batch:
        import pandas as pd

        with st.container(border=True):
            render_section_title(
                f"Batch Upload Report ({last_batch['valid_count']} analyzed, {last_batch['skipped_count']} skipped)"
            )
            for w in last_batch.get("warnings", []):
                st.warning(w)
            batch_rows = [
                {
                    "analysis_id": item["analysis_id"],
                    "sentiment": item["sentiment"]["label"],
                    "compound": item["sentiment"]["compound"],
                    "emotions": ", ".join(
                        f"{e['label']} ({e['confidence']:.0%})" for e in item["emotions"]
                    ),
                    "intensity": item["intensity"]["level"],
                    "status": item["status"],
                }
                for item in last_batch["items"]
            ]
            st.dataframe(pd.DataFrame(batch_rows), width="stretch", hide_index=True)
            if last_batch["skipped_rows"]:
                with st.expander("Skipped Rows & Validation Errors"):
                    st.dataframe(pd.DataFrame(last_batch["skipped_rows"]), width="stretch", hide_index=True)


def _render_recommendations_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Well-Being Recommendations",
        "Optional, non-diagnostic practices aligned with your emotional tone history and preferences.",
        badge=("Decision Support", "navy"),
    )
    render_disclaimer_banner()
    try:
        with st.spinner("Loading recommendations..."):
            data = cached_api_get(client, "/recommend", params={"limit": 30})
    except ApiClientError as exc:
        st.error(exc.message)
        return
    _render_recommendation_cards(client, data["recommendations"], key_prefix="rec_page")


def _render_history_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Analysis History & Exports",
        "Search, paginate, and export saved analyses in CSV or PDF format, or remove individual entries.",
        badge=("Private History", "navy"),
    )

    with st.container(border=True):
        col1, col2, col3, col4 = st.columns(4)
        with col1:
            sentiment_filter = st.selectbox("Sentiment", ["", "positive", "neutral", "negative"])
        with col2:
            emotion_filter = st.text_input("Emotion filter (e.g. joy, sadness)")
        with col3:
            start_d = st.date_input("Start date (optional)", value=None)
        with col4:
            end_d = st.date_input("End date (optional)", value=None)

        f_search, f_page, f_size = st.columns([3, 1, 1])
        with f_search:
            search_q = st.text_input("Search stored text, sentiment, or emotion")
        with f_page:
            page_num = st.number_input("Page", min_value=1, value=1, step=1, key="hist_page")
        with f_size:
            page_size = st.selectbox("Rows", [10, 20, 50, 100], index=1, key="hist_page_size")

    params: dict[str, Any] = {
        "limit": int(page_size),
        "offset": (int(page_num) - 1) * int(page_size),
    }
    if sentiment_filter:
        params["sentiment"] = sentiment_filter
    if emotion_filter.strip():
        params["emotion"] = emotion_filter.strip()
    if search_q.strip():
        params["search"] = search_q.strip()
    if isinstance(start_d, date):
        params["start_date"] = datetime.combine(start_d, time.min, tzinfo=UTC).isoformat()
    if isinstance(end_d, date):
        params["end_date"] = datetime.combine(end_d, time.max, tzinfo=UTC).isoformat()

    try:
        with st.spinner("Fetching history..."):
            hist = cached_api_get(client, "/history", params=params)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    export_params = {
        k: params[k] for k in ("start_date", "end_date") if k in params
    }
    exp1, exp2 = st.columns(2)
    with exp1:
        with st.container(border=True):
            render_section_title("CSV Report Export")
            if st.button("Prepare CSV Export", type="primary"):
                try:
                    st.session_state["export_csv_bytes"] = client.download_csv(**export_params)
                except ApiClientError as exc:
                    st.error(exc.message)
            if st.session_state.get("export_csv_bytes"):
                st.download_button(
                    "Download CSV Report",
                    data=st.session_state["export_csv_bytes"],
                    file_name="moodmentor_history.csv",
                    mime="text/csv",
                )
    with exp2:
        with st.container(border=True):
            render_section_title("PDF Report Export")
            if st.button("Prepare PDF Export", type="primary"):
                try:
                    st.session_state["export_pdf_bytes"] = client.download_pdf(**export_params)
                except ApiClientError as exc:
                    st.error(exc.message)
            if st.session_state.get("export_pdf_bytes"):
                st.download_button(
                    "Download PDF Report",
                    data=st.session_state["export_pdf_bytes"],
                    file_name="moodmentor_report.pdf",
                    mime="application/pdf",
                )

    items = hist["items"]
    if not items:
        render_empty_state(
            "No Matching Records",
            "No analysis history matches your active search or date filters.",
            icon_name="history",
        )
        return

    st.caption(f"Showing **{len(items)}** of **{hist['total']}** record(s) (Page {page_num}).")
    import pandas as pd

    summary_rows = [
        {
            "Date (UTC)": item["created_at"][:19].replace("T", " "),
            "Sentiment": item["sentiment"]["label"],
            "Compound": round(float(item["sentiment"]["compound"]), 3),
            "Predicted Emotions": ", ".join(
                f"{e['label']} ({e['confidence']:.0%})" for e in item["emotions"]
            ),
            "Model": item["model"]["name"],
        }
        for item in items
    ]
    with st.container(border=True):
        render_section_title("Analysis Table")
        st.dataframe(pd.DataFrame(summary_rows), width="stretch", hide_index=True)

    for item in items:
        s_lbl = str(item["sentiment"]["label"]).lower()
        sent_badge = badge_html(s_lbl.upper(), _SENTIMENT_TONE.get(s_lbl, "neutral"))
        mod_badge = badge_html(str(item["model"]["name"]).upper(), "navy")

        with st.container(border=True):
            top_l, top_r = st.columns([3.5, 1.5])
            with top_l:
                emo_str = ", ".join(
                    f"{e['label']} ({e['confidence']:.0%})" for e in item["emotions"]
                )
                safe_ts = html.escape(str(item["created_at"])[:19].replace("T", " "))
                safe_emos = html.escape(emo_str or "none")
                st.markdown(
                    f"**{safe_ts} UTC** &nbsp; {sent_badge} &nbsp; {mod_badge}<br/>"
                    f"Compound: `{item['sentiment']['compound']:+.3f}` | Emotions: {safe_emos}",
                    unsafe_allow_html=True,
                )
                if item.get("text_preview"):
                    st.caption(f"Stored text preview: {item['text_preview']}")
                else:
                    st.caption("Original text not stored (privacy setting active).")
            with top_r:
                confirm_del = st.checkbox("Confirm delete", key=f"conf_del_{item['analysis_id']}")
                if st.button("Delete", key=f"del_{item['analysis_id']}", disabled=not confirm_del):
                    try:
                        client.delete_analysis(item["analysis_id"])
                        invalidate_user_cache(client.token)
                        st.success("Deleted.")
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)


def _render_trends_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Emotional Trends",
        "Track sentiment polarity and cumulative emotion frequency over configurable date windows.",
        badge=("Analytics", "navy"),
    )
    render_disclaimer_banner()

    with st.container(border=True):
        preset = st.selectbox(
            "Date Range",
            ["All Time", "Last 7 Days", "Last 30 Days", "Last 90 Days", "Custom Range"],
            key="user_trends_range",
        )
        now = datetime.now(UTC).replace(second=0, microsecond=0)
        today = now.date()
        trend_params: dict[str, str] = {}
        if preset == "Last 7 Days":
            trend_params["start_date"] = (now - timedelta(days=7)).isoformat()
        elif preset == "Last 30 Days":
            trend_params["start_date"] = (now - timedelta(days=30)).isoformat()
        elif preset == "Last 90 Days":
            trend_params["start_date"] = (now - timedelta(days=90)).isoformat()
        elif preset == "Custom Range":
            c_sd, c_ed = st.columns(2)
            with c_sd:
                sd = st.date_input("Start date", value=today - timedelta(days=30), key="ut_sd")
            with c_ed:
                ed = st.date_input("End date", value=today, key="ut_ed")
            if isinstance(sd, date):
                trend_params["start_date"] = datetime.combine(sd, time.min, tzinfo=UTC).isoformat()
            if isinstance(ed, date):
                trend_params["end_date"] = datetime.combine(ed, time.max, tzinfo=UTC).isoformat()

    try:
        with st.spinner("Computing trends..."):
            trends = cached_api_get(client, "/history/trends", params=trend_params)
    except ApiClientError as exc:
        st.error(exc.message)
        return

    if trends["total_analyses"] == 0:
        render_empty_state(
            "No Saved Analyses in Range",
            "Analyze and save entries in Text Analysis or widen your date range to inspect trends.",
            icon_name="trends",
        )
        return

    from moodmentor.dashboard.components.charts import (
        build_emotion_chart,
        build_sentiment_chart,
        build_timeline_chart,
    )

    t_chart = build_timeline_chart(trends["timeline"])
    if t_chart is not None:
        with st.container(border=True):
            render_section_title("VADER Compound Sentiment Over Time")
            st.altair_chart(t_chart, width="stretch")

    c1, c2 = st.columns(2)
    with c1:
        with st.container(border=True):
            render_section_title("Sentiment Counts")
            s_chart = build_sentiment_chart(trends["sentiment_counts"])
            if s_chart is not None:
                st.altair_chart(s_chart, width="stretch")
    with c2:
        with st.container(border=True):
            render_section_title("Emotion Counts")
            e_chart = build_emotion_chart(trends["emotion_counts"])
            if e_chart is not None:
                st.altair_chart(e_chart, width="stretch")


def _render_feedback_page(client: MoodMentorApiClient) -> None:
    render_page_header(
        "Recommendation Feedback Analytics",
        "Inspect acceptance rates and review previously rated suggestions.",
        badge=("Feedback Summary", "navy"),
    )
    try:
        summary = cached_api_get(client, "/recommend/summary")
        recs = cached_api_get(client, "/recommend", params={"limit": 50})["recommendations"]
    except ApiClientError as exc:
        st.error(exc.message)
        return

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_kpi_card("Total Rated", summary["total"], "feedback")
    with c2:
        render_kpi_card("Accepted", summary["accepted"], "check", tone="success")
    with c3:
        render_kpi_card("Rejected", summary["rejected"], "alert", tone="danger")
    with c4:
        render_kpi_card("Acceptance Rate", f"{summary['acceptance_rate_pct']:.1f}%", "trends", tone="accent")

    import pandas as pd

    from moodmentor.dashboard.components.charts import build_feedback_chart

    fb_chart = build_feedback_chart(summary, recs)
    if fb_chart is not None:
        with st.container(border=True):
            render_section_title("Feedback Outcome Distribution")
            st.altair_chart(fb_chart, width="stretch")

    with st.container(border=True):
        render_section_title("Suggestion History")
        if recs:
            df = pd.DataFrame(
                [
                    {
                        "Title": r["title"],
                        "Category": r["category"],
                        "Feedback": r["feedback_status"],
                        "Created": (r.get("created_at") or "")[:19].replace("T", " "),
                    }
                    for r in recs
                ]
            )
            st.dataframe(df, width="stretch", hide_index=True)
        else:
            render_empty_state(
                "No Recommendation History",
                "Suggestions generated after analyses will appear here.",
                icon_name="sparkles",
            )

    st.markdown("<div style='height: 0.75rem;'></div>", unsafe_allow_html=True)
    col_ticket_form, col_ticket_list = st.columns([1.05, 1.25])
    with col_ticket_form:
        with st.container(border=True):
            render_section_title("Submit Support / Feedback Ticket")
            with st.form("support_ticket_form", clear_on_submit=True):
                ticket_cat = st.selectbox(
                    "Category",
                    options=[
                        "incorrect_emotion_detection",
                        "irrelevant_recommendation",
                        "recommendation_quality",
                        "application_bug",
                        "file_upload_issue",
                        "general_suggestion",
                        "other",
                    ],
                    key="supp_ticket_cat",
                )
                ticket_subj = st.text_input("Subject", max_chars=200, key="supp_ticket_subj")
                ticket_desc = st.text_area(
                    "Description",
                    height=110,
                    max_chars=2000,
                    placeholder="Describe the emotion misprediction, recommendation issue, or bug (avoid personal details).",
                    key="supp_ticket_desc",
                )
                ticket_sub = st.form_submit_button("Submit Ticket", type="primary")
            if ticket_sub:
                try:
                    client.submit_support_ticket(
                        category=ticket_cat,
                        subject=ticket_subj.strip(),
                        description=ticket_desc.strip(),
                    )
                    invalidate_user_cache(client.token)
                    st.success("Feedback ticket submitted.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.message)

    with col_ticket_list:
        with st.container(border=True):
            render_section_title("My Submitted Support Tickets")
            try:
                tickets = cached_api_get(client, "/feedback")
            except ApiClientError as exc:
                st.error(exc.message)
                tickets = []
            if tickets:
                t_df = pd.DataFrame(
                    [
                        {
                            "Subject": str(t["subject"]),
                            "Category": str(t["category"]),
                            "Status": str(t["status"]),
                            "Admin Note": str(t.get("admin_note") or "—"),
                            "Submitted": str(t.get("created_at") or "")[:19].replace("T", " "),
                        }
                        for t in tickets
                    ]
                )
                st.dataframe(t_df, width="stretch", hide_index=True)
            else:
                render_empty_state(
                    "No Support Tickets Yet",
                    "Use the form on the left to submit general platform or model accuracy feedback.",
                    icon_name="feedback",
                )


def _render_settings_page(client: MoodMentorApiClient, user: dict[str, Any]) -> None:
    render_page_header(
        "Settings, Privacy & Account Security",
        "Manage account details, password security, storage consent, preferences, and data deletion.",
        badge=("Privacy & Security", "navy"),
    )

    col_account, col_consent = st.columns([1, 1.35])
    with col_account:
        with st.container(border=True):
            render_section_title("Account Information & Responsible Use")
            safe_email = html.escape(str(user["email"]))
            st.markdown(
                f"**Email:** `{safe_email}`<br/>"
                f"**Role:** {badge_html(user.get('role', 'user').upper(), 'blue')}<br/>"
                f"**Status:** {badge_html(str(user.get('account_status', 'active')).upper(), 'success')}",
                unsafe_allow_html=True,
            )
            st.markdown(
                """
                - **What is analyzed:** Only text you explicitly submit or upload.
                - **Storage control:** Derived sentiment/emotion logs only unless you opt in to storing original text.
                - **Uncertainty & care:** Predictions are statistical estimates and do not replace clinical advice.
                """
            )

        with st.container(border=True):
            render_section_title("Password Management")
            with st.form("user_pw_form"):
                cur_pw = st.text_input("Current Password", type="password")
                new_pw = st.text_input("New Password (min 8 chars)", type="password")
                conf_pw = st.text_input("Confirm New Password", type="password")
                pw_submit = st.form_submit_button("Update Password", type="primary")
            if pw_submit:
                if new_pw != conf_pw:
                    st.error("New password and confirmation do not match.")
                else:
                    try:
                        res = client.change_password(cur_pw, new_pw)
                        invalidate_user_cache(client.token)
                        st.session_state["auth_token"] = None
                        st.session_state["current_user"] = None
                        st.session_state["last_analysis"] = None
                        st.session_state["last_batch"] = None
                        st.session_state["latest_recommendations"] = []
                        for k in ("export_csv_bytes", "export_pdf_bytes"):
                            st.session_state.pop(k, None)
                        st.session_state["auth_notice"] = (
                            f"{res['message']} Prior sessions have been invalidated; "
                            "please sign in with your new password."
                        )
                        st.rerun()
                    except ApiClientError as exc:
                        st.error(exc.message)

    with col_consent:
        with st.container(border=True):
            render_section_title("Consent & Recommendation Preferences")
            with st.form("prefs_form"):
                consent_analytics = st.checkbox(
                    "Allow saving my sentiment & emotion logs to history",
                    value=bool(user.get("consent_analytics", True)),
                )
                consent_store_text = st.checkbox(
                    "Allow storing my original text alongside analysis logs",
                    value=bool(user.get("consent_store_text", False)),
                )
                preferred = st.multiselect(
                    "Preferred well-being suggestion categories",
                    options=ALL_RECOMMENDATION_CATEGORIES,
                    default=[
                        c for c in user.get("preferred_categories", []) if c in ALL_RECOMMENDATION_CATEGORIES
                    ],
                )
                save_prefs = st.form_submit_button("Save Preferences", type="primary")

            if save_prefs:
                try:
                    updated = client.update_preferences(
                        consent_store_text=consent_store_text,
                        consent_analytics=consent_analytics,
                        preferred_categories=preferred,
                    )
                    st.session_state["current_user"] = updated
                    invalidate_user_cache(client.token)
                    st.success("Preferences updated.")
                except ApiClientError as exc:
                    st.error(exc.message)

        with st.container(border=True):
            render_section_title("Danger Zone: Data & Account Deletion")
            st.warning("Deleting your account permanently removes your profile, analysis logs, recommendations, and feedback.")
            confirm_delete = st.checkbox("I understand this permanently deletes my account and all history.")
            if st.button("Delete My Account Permanently", disabled=not confirm_delete):
                try:
                    invalidate_user_cache(client.token)
                    client.delete_account()
                    st.session_state["auth_token"] = None
                    st.session_state["current_user"] = None
                    st.success("Account deleted.")
                    st.rerun()
                except ApiClientError as exc:
                    st.error(exc.message)


def main() -> None:
    _init_session_state()
    client = _get_api_client()

    if not st.session_state.get("auth_token"):
        inject_global_css()
        _render_auth_screen(client)
        return

    user = st.session_state.get("current_user")
    if user is None:
        try:
            user = client.me()
            st.session_state["current_user"] = user
        except ApiClientError:
            st.session_state["auth_token"] = None
            st.rerun()
            return

    if user.get("role") == "admin":
        from moodmentor.dashboard.admin_pages import render_admin_shell

        render_admin_shell(client, user)
        return

    inject_global_css(nav_icon_names=USER_NAV_ICONS, group_starts=USER_GROUP_STARTS)

    page = render_sidebar_navigation(
        user=user,
        panel_label="User Workspace",
        nav_label="Navigation",
        pages=USER_PAGES,
        radio_key="user_nav_radio",
        logout_button_key="user_sidebar_logout_btn",
        on_logout=lambda: _perform_user_logout(client),
        footer_note="Decision-support tool only; not medical care.",
    )

    render_top_navbar(
        page_title=page,
        breadcrumb_root="User Workspace",
        panel_subtitle="Emotional Tone & Well-Being",
        user=user,
    )

    if page == "Main Dashboard":
        _render_main_dashboard(client)
    elif page == "Text Analysis":
        _render_analyze_page(client, user)
    elif page == "Recommendations":
        _render_recommendations_page(client)
    elif page == "Analysis History":
        _render_history_page(client)
    elif page == "Emotional Trends":
        _render_trends_page(client)
    elif page == "Feedback Analytics":
        _render_feedback_page(client)
    else:
        _render_settings_page(client, user)


if __name__ == "__main__":
    main()

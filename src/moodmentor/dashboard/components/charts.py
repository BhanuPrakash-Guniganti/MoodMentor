"""Altair chart builders and UI styling helpers for the Streamlit dashboard."""

from __future__ import annotations

from typing import Any

import altair as alt
import pandas as pd

from moodmentor.dashboard.styles import (
    MOODMENTOR_COLORS,
    inject_global_css,
    render_disclaimer_banner,
    style_chart,
)

SENTIMENT_COLOR_SCALE = alt.Scale(
    domain=["positive", "neutral", "negative"],
    range=[
        MOODMENTOR_COLORS["success"],
        MOODMENTOR_COLORS["text_muted"],
        MOODMENTOR_COLORS["danger"],
    ],
)

FEEDBACK_COLOR_SCALE = alt.Scale(
    domain=["accepted", "pending", "rejected"],
    range=[
        MOODMENTOR_COLORS["success"],
        MOODMENTOR_COLORS["warning"],
        MOODMENTOR_COLORS["danger"],
    ],
)


def inject_custom_css() -> None:
    """Apply unified MoodMentor enterprise styling to the Streamlit dashboard."""
    inject_global_css()


__all__ = [
    "FEEDBACK_COLOR_SCALE",
    "SENTIMENT_COLOR_SCALE",
    "build_emotion_chart",
    "build_feedback_chart",
    "build_sentiment_chart",
    "build_timeline_chart",
    "inject_custom_css",
    "render_disclaimer_banner",
]


def build_sentiment_chart(sentiment_counts: dict[str, int]) -> alt.Chart | None:
    if not sentiment_counts:
        return None
    df = pd.DataFrame(
        [{"sentiment": k, "count": v} for k, v in sentiment_counts.items()]
    )
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=38)
        .encode(
            x=alt.X("sentiment:N", title="Sentiment", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("count:Q", title="Entries"),
            color=alt.Color("sentiment:N", scale=SENTIMENT_COLOR_SCALE, legend=None),
            tooltip=["sentiment", "count"],
        )
    )
    return style_chart(chart, height=250)


def build_emotion_chart(emotion_counts: dict[str, int]) -> alt.Chart | None:
    if not emotion_counts:
        return None
    df = pd.DataFrame(
        [{"emotion": k, "count": v} for k, v in emotion_counts.items()]
    ).sort_values("count", ascending=False)
    chart = (
        alt.Chart(df)
        .mark_bar(
            cornerRadiusTopRight=4,
            cornerRadiusBottomRight=4,
            size=26,
            color=MOODMENTOR_COLORS["accent"],
        )
        .encode(
            x=alt.X("count:Q", title="Predicted Occurrences"),
            y=alt.Y("emotion:N", sort="-x", title="Emotion"),
            tooltip=["emotion", "count"],
        )
    )
    return style_chart(chart, height=250)


def build_timeline_chart(timeline: list[dict[str, Any]]) -> alt.Chart | None:
    if not timeline:
        return None
    df = pd.DataFrame(timeline)
    df["created_at"] = pd.to_datetime(df["created_at"])
    chart = (
        alt.Chart(df)
        .mark_line(point=True, color=MOODMENTOR_COLORS["accent"], strokeWidth=2)
        .encode(
            x=alt.X("created_at:T", title="Time"),
            y=alt.Y(
                "compound:Q",
                title="VADER Compound (-1 to +1)",
                scale=alt.Scale(domain=[-1, 1]),
            ),
            tooltip=["created_at:T", "sentiment:N", "compound:Q", "primary_emotion:N"],
        )
    )
    return style_chart(chart, height=270)


def build_feedback_chart(summary: dict[str, Any], recommendations: list[dict[str, Any]]) -> alt.Chart | None:
    pending_count = sum(1 for r in recommendations if r.get("feedback_status") == "pending")
    rows = [
        {"status": "accepted", "count": int(summary.get("accepted", 0))},
        {"status": "rejected", "count": int(summary.get("rejected", 0))},
        {"status": "pending", "count": pending_count},
    ]
    if all(row["count"] == 0 for row in rows):
        return None
    df = pd.DataFrame(rows)
    chart = (
        alt.Chart(df)
        .mark_bar(cornerRadiusTopLeft=4, cornerRadiusTopRight=4, size=42)
        .encode(
            x=alt.X("status:N", title="Feedback Status", axis=alt.Axis(labelAngle=0)),
            y=alt.Y("count:Q", title="Suggestions"),
            color=alt.Color("status:N", scale=FEEDBACK_COLOR_SCALE, legend=None),
            tooltip=["status", "count"],
        )
    )
    return style_chart(chart, height=230)

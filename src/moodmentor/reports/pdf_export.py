"""PDF report export utilities using ReportLab."""

from __future__ import annotations

import io
from datetime import UTC, datetime
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle


def export_analyses_to_pdf(
    rows: list[dict[str, Any]],
    *,
    user_email: str | None = None,
) -> bytes:
    """Render analysis history records into a clean, non-diagnostic PDF summary report."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.65 * inch,
        rightMargin=0.65 * inch,
        topMargin=0.65 * inch,
        bottomMargin=0.65 * inch,
        title="MoodMentor Emotional Tone Analysis Report",
    )

    styles = getSampleStyleSheet()
    title_style = styles["Title"]
    subtitle_style = ParagraphStyle(
        "SubTitle",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#4B5563"),
        spaceAfter=10,
    )
    disclaimer_style = ParagraphStyle(
        "Disclaimer",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#7F1D1D"),
        backColor=colors.HexColor("#FEF2F2"),
        borderPadding=6,
        spaceAfter=12,
    )

    elements: list[Any] = [
        Paragraph("MoodMentor Emotional Tone Summary Report", title_style),
        Paragraph(
            f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')}"
            + (f" | Account: {escape(user_email)}" if user_email else "")
            + f" | Entries Included: {len(rows)}",
            subtitle_style,
        ),
        Paragraph(
            "<b>Important Notice:</b> MoodMentor is an emotional-tone analysis and well-being "
            "decision-support prototype. Predictions are uncertain statistical estimates, NOT a "
            "medical diagnosis, mental-health assessment, or substitute for professional care.",
            disclaimer_style,
        ),
        Spacer(1, 6),
    ]

    if not rows:
        elements.append(Paragraph("No analysis entries matched the export criteria.", styles["Normal"]))
        doc.build(elements)
        return buffer.getvalue()

    table_data: list[list[str]] = [
        ["Date (UTC)", "Sentiment", "Compound", "Top Emotions", "Intensity", "Model"]
    ]
    for row in rows:
        sentiment = row.get("sentiment") or {}
        emotions = row.get("emotions") or []
        top_emotions = ", ".join(
            f"{e.get('label')} ({float(e.get('confidence', 0.0)):.0%})"
            for e in emotions[:3]
        ) or "none"
        intensity = row.get("intensity") or {}
        model_info = row.get("model") or {}
        created_raw = str(row.get("created_at", ""))[:19].replace("T", " ")

        table_data.append(
            [
                created_raw,
                str(sentiment.get("label", "")).title(),
                str(sentiment.get("compound", "")),
                top_emotions,
                str(intensity.get("level", "undetermined")).title(),
                str(model_info.get("name", "")),
            ]
        )

    table = Table(
        table_data,
        colWidths=[1.35 * inch, 0.85 * inch, 0.75 * inch, 2.15 * inch, 0.95 * inch, 0.85 * inch],
        repeatRows=1,
    )
    table.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A5F")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTSIZE", (0, 0), (-1, 0), 9),
                ("FONTSIZE", (0, 1), (-1, -1), 8),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.append(table)
    doc.build(elements)
    return buffer.getvalue()


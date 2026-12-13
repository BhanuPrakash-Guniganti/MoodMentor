"""Anonymized CSV and PDF report generation for the MoodMentor Admin Panel."""

from __future__ import annotations

import csv
import io
from datetime import UTC, datetime
from typing import Any
from xml.sax.saxutils import escape

from reportlab.lib import colors
from reportlab.lib.pagesizes import letter
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import inch
from reportlab.platypus import Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from moodmentor.reports.csv_export import _sanitize_csv_cell


def export_admin_summary_to_csv(
    dashboard: dict[str, Any],
    evaluations: dict[str, Any],
) -> bytes:
    """Export anonymized platform statistics and model evaluation summary as UTF-8 CSV."""
    output = io.StringIO()
    writer = csv.writer(output)
    writer.writerow(["section", "metric", "value"])

    scalar_keys = [
        ("users", "total_users"),
        ("users", "active_users"),
        ("users", "inactive_or_suspended_users"),
        ("analyses", "total_analyses"),
        ("recommendations", "total_recommendations"),
        ("feedback", "total_feedback"),
    ]
    for section, key in scalar_keys:
        writer.writerow([section, key, dashboard.get(key, 0)])

    for label, count in (dashboard.get("sentiment_counts") or {}).items():
        writer.writerow(["sentiment_distribution", _sanitize_csv_cell(str(label)), count])

    for label, count in (dashboard.get("ekman_emotion_counts") or {}).items():
        writer.writerow(["ekman_emotion_distribution", _sanitize_csv_cell(str(label)), count])

    for cat, count in (dashboard.get("recommendation_category_counts") or {}).items():
        writer.writerow(["recommendation_categories", _sanitize_csv_cell(str(cat)), count])

    for status, count in (dashboard.get("feedback_status_counts") or {}).items():
        writer.writerow(["feedback_statuses", _sanitize_csv_cell(str(status)), count])

    for item in evaluations.get("records") or []:
        label = f"{item.get('model_name')} | {item.get('dataset')} ({item.get('split_type')})"
        writer.writerow(
            [
                "model_evaluation",
                _sanitize_csv_cell(label),
                f"macro_f1={item.get('macro_f1')}, micro_f1={item.get('micro_f1')}, accuracy={item.get('accuracy')}",
            ]
        )

    return output.getvalue().encode("utf-8-sig")


def export_admin_summary_to_pdf(
    dashboard: dict[str, Any],
    evaluations: dict[str, Any],
    *,
    admin_email: str,
) -> bytes:
    """Render an anonymized administrative analytics & model summary PDF report."""
    buffer = io.BytesIO()
    doc = SimpleDocTemplate(
        buffer,
        pagesize=letter,
        leftMargin=0.6 * inch,
        rightMargin=0.6 * inch,
        topMargin=0.6 * inch,
        bottomMargin=0.6 * inch,
        title="MoodMentor Admin Analytics Report",
    )
    styles = getSampleStyleSheet()
    subtitle = ParagraphStyle(
        "AdminSub",
        parent=styles["Normal"],
        fontSize=9.5,
        textColor=colors.HexColor("#475569"),
        spaceAfter=10,
    )
    notice = ParagraphStyle(
        "AdminNotice",
        parent=styles["Normal"],
        fontSize=8.5,
        textColor=colors.HexColor("#1E3A8A"),
        backColor=colors.HexColor("#EFF6FF"),
        borderPadding=6,
        spaceAfter=12,
    )

    elements: list[Any] = [
        Paragraph("MoodMentor Administrative Analytics Report", styles["Title"]),
        Paragraph(
            f"Generated: {datetime.now(UTC).strftime('%Y-%m-%d %H:%M UTC')} | "
            f"Requested by: {escape(admin_email)}",
            subtitle,
        ),
        Paragraph(
            "<b>Privacy Compliance:</b> This report contains aggregated, anonymized system "
            "metrics only. No user journal text, passwords, or authentication secrets are included.",
            notice,
        ),
    ]

    summary_rows = [
        ["Metric", "Count"],
        ["Total Registered Users", str(dashboard.get("total_users", 0))],
        ["Active Users", str(dashboard.get("active_users", 0))],
        ["Inactive / Suspended Users", str(dashboard.get("inactive_or_suspended_users", 0))],
        ["Total Analyses", str(dashboard.get("total_analyses", 0))],
        ["Total Recommendations Generated", str(dashboard.get("total_recommendations", 0))],
        ["Total Feedback Submissions", str(dashboard.get("total_feedback", 0))],
    ]
    t1 = Table(summary_rows, colWidths=[3.8 * inch, 2.8 * inch], repeatRows=1)
    t1.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#0F172A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, colors.HexColor("#F8FAFC")]),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    elements.extend([Paragraph("Platform Summary", styles["Heading2"]), t1, Spacer(1, 10)])

    emo_rows = [["Ekman Emotion", "Count"]] + [
        [str(lbl).title(), str(cnt)]
        for lbl, cnt in (dashboard.get("ekman_emotion_counts") or {}).items()
    ]
    t2 = Table(emo_rows, colWidths=[3.8 * inch, 2.8 * inch], repeatRows=1)
    t2.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#1E3A8A")),
                ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                ("TOPPADDING", (0, 0), (-1, -1), 4),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
            ]
        )
    )
    elements.extend([Paragraph("7-Class Ekman Emotion Distribution", styles["Heading2"]), t2, Spacer(1, 10)])

    eval_records = evaluations.get("records") or []
    if eval_records:
        eval_rows = [["Model", "Dataset", "Split", "Macro F1", "Micro F1", "Accuracy"]]
        for item in eval_records[:10]:
            eval_rows.append(
                [
                    str(item.get("model_name", "")),
                    str(item.get("dataset", ""))[:30],
                    str(item.get("split_type", "")),
                    str(item.get("macro_f1") if item.get("macro_f1") is not None else "N/A"),
                    str(item.get("micro_f1") if item.get("micro_f1") is not None else "N/A"),
                    str(item.get("accuracy") if item.get("accuracy") is not None else "N/A"),
                ]
            )
        t3 = Table(
            eval_rows,
            colWidths=[0.9 * inch, 2.1 * inch, 0.85 * inch, 0.9 * inch, 0.9 * inch, 0.95 * inch],
            repeatRows=1,
        )
        t3.setStyle(
            TableStyle(
                [
                    ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#334155")),
                    ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
                    ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                    ("FONTSIZE", (0, 0), (-1, -1), 8),
                    ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
                    ("TOPPADDING", (0, 0), (-1, -1), 4),
                    ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
                ]
            )
        )
        elements.extend([Paragraph("Model Evaluation Summary", styles["Heading2"]), t3])

    doc.build(elements)
    return buffer.getvalue()

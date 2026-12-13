"""Report export utilities (CSV and PDF)."""

from __future__ import annotations

from typing import Any

__all__ = [
    "export_admin_summary_to_csv",
    "export_admin_summary_to_pdf",
    "export_analyses_to_csv",
    "export_analyses_to_pdf",
]


def __getattr__(name: str) -> Any:
    if name in {"export_admin_summary_to_csv", "export_admin_summary_to_pdf"}:
        from moodmentor.reports import admin_export

        return getattr(admin_export, name)
    if name == "export_analyses_to_csv":
        from moodmentor.reports.csv_export import export_analyses_to_csv

        return export_analyses_to_csv
    if name == "export_analyses_to_pdf":
        from moodmentor.reports.pdf_export import export_analyses_to_pdf

        return export_analyses_to_pdf
    raise AttributeError(f"module 'moodmentor.reports' has no attribute {name!r}")



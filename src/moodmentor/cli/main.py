"""Typer command-line interface for MoodMentor."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import typer
from rich.console import Console
from rich.table import Table

from moodmentor import __version__
from moodmentor.emotion.emotion_service import predict_emotions_batch
from moodmentor.exceptions import ModelUnavailableError, MoodMentorError
from moodmentor.ingestion.file_upload import ingest_csv_bytes, ingest_txt_bytes
from moodmentor.ingestion.text_input import ingest_text
from moodmentor.ingestion.validation import IngestedEntry
from moodmentor.recommendations.recommendation_engine import (
    RecommendationInput,
    generate_recommendations,
)
from moodmentor.reports.csv_export import export_analyses_to_csv
from moodmentor.reports.pdf_export import export_analyses_to_pdf
from moodmentor.sentiment.sentiment_service import analyze_entry_sentiment

app = typer.Typer(
    name="moodmentor",
    help=(
        "MoodMentor CLI — Emotional tone analysis and optional well-being suggestions. "
        "Not a medical or diagnostic tool."
    ),
    no_args_is_help=True,
)
console = Console()
err_console = Console(stderr=True)


@app.command("version")
def version_cmd() -> None:
    """Show installed MoodMentor version."""
    console.print(f"MoodMentor v{__version__}")


@app.command("create-admin")
def create_admin_cmd(
    email: str | None = typer.Option(
        None,
        "--email",
        "-e",
        envvar="MOODMENTOR_ADMIN_EMAIL",
        help="Administrator email (or set MOODMENTOR_ADMIN_EMAIL).",
    ),
    password: str | None = typer.Option(
        None,
        "--password",
        "-p",
        envvar="MOODMENTOR_ADMIN_PASSWORD",
        help="Administrator password (or set MOODMENTOR_ADMIN_PASSWORD; prompted securely if omitted).",
    ),
) -> None:
    """Securely bootstrap an administrator account without hardcoded credentials."""
    from sqlalchemy import inspect as sa_inspect
    from sqlalchemy.exc import SQLAlchemyError

    from moodmentor.authentication.auth_service import AuthService
    from moodmentor.database.connection import get_session_factory

    resolved_email = email or typer.prompt("Administrator email")
    resolved_password = password or typer.prompt(
        "Administrator password (min 8 chars)",
        hide_input=True,
        confirmation_prompt=True,
    )

    session = get_session_factory()()
    try:
        inspector = sa_inspect(session.get_bind())
        required_tables = {"users", "admin_audit_logs"}
        existing_tables = set(inspector.get_table_names())
        missing_tables = sorted(required_tables - existing_tables)
        if missing_tables:
            err_console.print(
                "[red]Database schema is not initialized[/red] "
                f"(missing tables: {', '.join(missing_tables)}). "
                "Run `alembic upgrade head` before creating an administrator account."
            )
            raise typer.Exit(code=1)

        admin = AuthService(session).create_admin_user(
            email=resolved_email,
            password=resolved_password,
        )
        console.print(
            f"[green]Administrator account created:[/green] {admin.email} (id={admin.id}, role={admin.role})"
        )
    except MoodMentorError as exc:
        err_console.print(f"[red]Error ({exc.code}):[/red] {exc.message}")
        raise typer.Exit(code=1) from exc
    except SQLAlchemyError as exc:
        err_console.print(
            f"[red]Database error ({exc.__class__.__name__}):[/red] "
            "Ensure the database is reachable and `alembic upgrade head` has been applied."
        )
        raise typer.Exit(code=1) from exc
    finally:
        session.close()


@app.command("analyze")
def analyze_cmd(
    text: str | None = typer.Option(None, "--text", "-t", help="Raw text to analyze."),
    file: Path | None = typer.Option(
        None,
        "--file",
        "-f",
        help="Path to a UTF-8 .txt or .csv file.",
    ),
    csv_file: Path | None = typer.Option(
        None,
        "--csv",
        "-c",
        help="Path to a UTF-8 .csv file.",
    ),
    column: str = typer.Option("text", "--column", help="Text column name for CSV files."),
    model: Literal["distilbert", "bert"] = typer.Option(
        "distilbert",
        "--model",
        "-m",
        help="Emotion classification model family ('distilbert' or 'bert').",
    ),
    include_emotions: bool = typer.Option(
        True,
        "--emotions/--no-emotions",
        help="Run transformer emotion classification in addition to VADER sentiment.",
    ),
    include_recommendations: bool = typer.Option(
        True,
        "--recommend/--no-recommend",
        help="Generate optional non-diagnostic well-being suggestions.",
    ),
    output: Path | None = typer.Option(
        None,
        "--output",
        "-o",
        help="Optional output path (.csv, .pdf, or .json).",
    ),
) -> None:
    """Analyze text, TXT files, or CSV files for sentiment, emotions, and well-being suggestions."""
    provided_sources = sum(x is not None for x in (text, file, csv_file))
    if provided_sources == 0:
        err_console.print("[red]Error:[/red] Provide one of --text, --file, or --csv.")
        raise typer.Exit(code=1)
    if provided_sources > 1:
        err_console.print("[red]Error:[/red] Provide only one input source (--text, --file, or --csv).")
        raise typer.Exit(code=1)

    entries: list[IngestedEntry] = []
    skipped_rows: list[dict] = []

    try:
        if text is not None:
            entries = [ingest_text(text, source_type="text")]
        else:
            target_path = csv_file if csv_file is not None else file
            assert target_path is not None
            if not target_path.exists() or not target_path.is_file():
                err_console.print(f"[red]Error:[/red] File not found: {target_path}")
                raise typer.Exit(code=1)

            raw_bytes = target_path.read_bytes()
            suffix = target_path.suffix.lower()
            if csv_file is not None or suffix == ".csv":
                batch = ingest_csv_bytes(raw_bytes, target_path.name, text_column=column)
            elif suffix == ".txt":
                batch = ingest_txt_bytes(raw_bytes, target_path.name, split_lines=True)
            else:
                err_console.print(
                    f"[red]Error:[/red] Unsupported file extension '{suffix}'. Use .txt or .csv."
                )
                raise typer.Exit(code=1)

            entries = batch.entries
            skipped_rows = batch.skipped_rows
            for warning in batch.warnings:
                console.print(f"[yellow]Warning:[/yellow] {warning}")

        reports = [analyze_entry_sentiment(entry) for entry in entries]

        emotion_results = None
        if include_emotions:
            cleaned_texts = [rep.preprocessing.cleaned_text for rep in reports]
            compounds = [rep.compound_score for rep in reports]
            emotion_results = predict_emotions_batch(
                cleaned_texts,
                model_name=model,
                vader_compounds=compounds,
            )

    except ModelUnavailableError as exc:
        err_console.print(f"[red]Model Unavailable:[/red] {exc.message}")
        err_console.print(
            "[dim]Tip: Re-run with --no-emotions for VADER baseline analysis, or verify "
            "model weights/internet connectivity.[/dim]"
        )
        raise typer.Exit(code=2) from exc
    except MoodMentorError as exc:
        err_console.print(f"[red]Error ({exc.code}):[/red] {exc.message}")
        raise typer.Exit(code=1) from exc

    rows_for_export: list[dict] = []
    table = Table(title="MoodMentor Analysis Results", show_lines=True)
    table.add_column("Entry ID", style="dim", max_width=14)
    table.add_column("Sentiment", style="bold")
    table.add_column("Compound", justify="right")
    table.add_column("Predicted Emotions")
    table.add_column("Intensity")
    table.add_column("Text Preview", max_width=40)

    for idx, rep in enumerate(reports):
        emo_res = emotion_results[idx] if emotion_results is not None else None
        emo_list = [e.model_dump() for e in emo_res.emotions] if emo_res else []
        emo_display = (
            ", ".join(f"{e['label']} ({e['confidence']:.0%})" for e in emo_list[:3])
            if emo_list
            else "n/a"
        )
        intensity_dict = emo_res.intensity.model_dump() if emo_res else {"level": "undetermined", "score": 0.0}
        model_info = (
            {"name": emo_res.model_name, "version": emo_res.model_version}
            if emo_res
            else {"name": "vader-only", "version": "nltk"}
        )

        row_dict = {
            "analysis_id": rep.entry_id,
            "created_at": rep.analysis_date.isoformat(),
            "source_type": rep.source_type,
            "sentiment": {
                "label": rep.sentiment_label,
                "positive": rep.positive_score,
                "negative": rep.negative_score,
                "neutral": rep.neutral_score,
                "compound": rep.compound_score,
            },
            "emotions": emo_list,
            "intensity": intensity_dict,
            "is_low_confidence": emo_res.is_low_confidence if emo_res else False,
            "model": model_info,
            "text_preview": rep.preprocessing.original_text,
        }
        rows_for_export.append(row_dict)

        table.add_row(
            rep.entry_id[:12] + "...",
            rep.sentiment_label.upper(),
            f"{rep.compound_score:+.3f}",
            emo_display,
            str(intensity_dict["level"]),
            rep.preprocessing.original_text[:60],
        )

    console.print(table)
    console.print(
        "[dim]Note: MoodMentor predictions are uncertain statistical estimates, "
        "not a medical or mental-health diagnosis.[/dim]"
    )

    if include_recommendations and reports:
        first_rep = reports[0]
        first_emo = emotion_results[0] if emotion_results else None
        recs = generate_recommendations(
            RecommendationInput(
                analysis_id=first_rep.entry_id,
                emotions=first_emo.all_scores if first_emo else {},
                sentiment_label=first_rep.sentiment_label,
                intensity_level=(
                    first_emo.intensity.level if first_emo else "undetermined"
                ),
                is_low_confidence=first_emo.is_low_confidence if first_emo else True,
                source_text_for_safety_check=first_rep.preprocessing.original_text,
                max_recommendations=2,
            )
        )
        console.print("\n[bold cyan]Optional Well-Being Suggestions (First Entry):[/bold cyan]")
        for rec in recs:
            console.print(f"- [bold]{rec.title}[/bold] [{rec.category}]: {rec.optional_action}")

    if skipped_rows:
        console.print(f"\n[yellow]Skipped {len(skipped_rows)} invalid row(s).[/yellow]")

    if output is not None:
        out_ext = output.suffix.lower()
        output.parent.mkdir(parents=True, exist_ok=True)
        if out_ext == ".csv":
            output.write_bytes(export_analyses_to_csv(rows_for_export))
        elif out_ext == ".pdf":
            output.write_bytes(export_analyses_to_pdf(rows_for_export))
        elif out_ext == ".json":
            output.write_text(json.dumps(rows_for_export, indent=2), encoding="utf-8")
        else:
            err_console.print(
                f"[red]Error:[/red] Unsupported output format '{out_ext}'. Use .csv, .pdf, or .json."
            )
            raise typer.Exit(code=1)
        console.print(f"[green]Exported {len(rows_for_export)} result(s) to {output}[/green]")


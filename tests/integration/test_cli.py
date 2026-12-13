"""CLI integration tests using Typer CliRunner."""

from __future__ import annotations

from pathlib import Path

from typer.testing import CliRunner

from moodmentor.cli.main import app

runner = CliRunner()


def test_cli_help_and_version() -> None:
    res_help = runner.invoke(app, ["--help"])
    assert res_help.exit_code == 0
    assert "MoodMentor CLI" in res_help.output

    res_ver = runner.invoke(app, ["version"])
    assert res_ver.exit_code == 0
    assert "MoodMentor" in res_ver.output


def test_cli_analyze_text_txt_csv_and_exports(tmp_path: Path) -> None:
    # Analyze single text (VADER-only flag tests full pipeline without HF download dependency)
    res_text = runner.invoke(
        app,
        ["analyze", "--text", "I feel stressed about my work.", "--no-emotions"],
    )
    assert res_text.exit_code == 0, res_text.output
    assert "NEGATIVE" in res_text.output

    # Analyze TXT file and export PDF
    txt_path = tmp_path / "entries.txt"
    txt_path.write_text("I feel grateful today!\nI am overwhelmed.\n", encoding="utf-8")
    pdf_out = tmp_path / "out.pdf"
    res_txt = runner.invoke(
        app,
        ["analyze", "--file", str(txt_path), "--no-emotions", "--output", str(pdf_out)],
    )
    assert res_txt.exit_code == 0, res_txt.output
    assert pdf_out.exists()
    assert pdf_out.read_bytes().startswith(b"%PDF")

    # Analyze CSV file and export CSV
    csv_path = tmp_path / "entries.csv"
    csv_path.write_text("id,text\n1,I feel peaceful.\n2,Bad day.\n", encoding="utf-8")
    csv_out = tmp_path / "results.csv"
    res_csv = runner.invoke(
        app,
        ["analyze", "--csv", str(csv_path), "--no-emotions", "--output", str(csv_out)],
    )
    assert res_csv.exit_code == 0, res_csv.output
    assert csv_out.exists()
    assert "sentiment_label" in csv_out.read_text(encoding="utf-8-sig")


def test_cli_invalid_inputs_return_nonzero_exit(tmp_path: Path) -> None:
    res_missing = runner.invoke(app, ["analyze"])
    assert res_missing.exit_code == 1

    res_empty = runner.invoke(app, ["analyze", "--text", "   ", "--no-emotions"])
    assert res_empty.exit_code == 1

    bad_file = tmp_path / "missing.txt"
    res_not_found = runner.invoke(app, ["analyze", "--file", str(bad_file)])
    assert res_not_found.exit_code == 1


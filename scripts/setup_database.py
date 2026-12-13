"""Database initialization helper that runs Alembic migrations or verifies connectivity."""

from __future__ import annotations

import re
import subprocess
import sys

from sqlalchemy.engine import make_url

from moodmentor.config import get_settings
from moodmentor.database.connection import check_database_health


def mask_database_url(database_url: str) -> str:
    """Return a database URL with any embedded password redacted."""
    try:
        return make_url(database_url).render_as_string(hide_password=True)
    except Exception:
        return re.sub(r"://([^:@/\s]+):([^@/\s]+)@", r"://\1:***@", database_url)


def main() -> int:
    settings = get_settings()
    print(f"Checking database connectivity for {settings.app_name}...")
    if not check_database_health():
        safe_url = mask_database_url(settings.database_url)
        print(
            "ERROR: Unable to connect to the configured PostgreSQL database.\n"
            f"DATABASE_URL={safe_url}\n"
            "Start PostgreSQL (for example via `docker compose up -d postgres`) and retry.",
            file=sys.stderr,
        )
        return 1

    print("Database connection OK. Running `alembic upgrade head`...")
    result = subprocess.run([sys.executable, "-m", "alembic", "upgrade", "head"], check=False)
    if result.returncode != 0:
        print("ERROR: Alembic migration failed.", file=sys.stderr)
        return result.returncode
    print("Database schema is up to date.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())


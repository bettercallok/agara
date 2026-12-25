"""Brings a database up to date: `uv run python -m app.db.migrate`.

Runs each file in db/migrations once, in order of its number. Never edit a file that others
have already run. Add a new one instead.
"""

import sys
from pathlib import Path

import psycopg

from app.voice.settings import get_voice_settings

MIGRATIONS = Path(__file__).resolve().parents[2] / "db" / "migrations"
# Any fixed number, so that two people migrating at once take turns.
_LOCK = 7_204_118


def migrate(url: str, folder: Path = MIGRATIONS) -> list[str]:
    """Run what is new. Returns the names of the files it ran."""
    ran = []
    with psycopg.connect(url, autocommit=True) as db:
        db.execute("select pg_advisory_lock(%s)", (_LOCK,))
        db.execute(
            "create table if not exists schema_migrations"
            " (name text primary key, ran_at timestamptz not null default now())"
        )
        # Supabase serves the public schema over its API, and row rules keep this table out of it.
        db.execute("alter table schema_migrations enable row level security")
        for path in _waiting(db, folder):
            # A file and its record are saved together, so a failed file can simply be run again.
            with db.transaction():
                db.execute(path.read_text())
                db.execute("insert into schema_migrations (name) values (%s)", (path.name,))
            ran.append(path.name)
    return ran


def is_up_to_date(url: str, folder: Path = MIGRATIONS) -> bool:
    with psycopg.connect(url) as db:
        exists = db.execute("select to_regclass('public.schema_migrations')").fetchone()[0]
        return bool(exists) and not _waiting(db, folder)


def _waiting(db: psycopg.Connection, folder: Path) -> list[Path]:
    done = {name for (name,) in db.execute("select name from schema_migrations")}
    return [path for path in sorted(folder.glob("*.sql")) if path.name not in done]


def main() -> None:
    url = get_voice_settings().database_url
    if url is None:
        sys.exit("DATABASE_URL is not set. See docs/voice-guest.md.")
    ran = migrate(url.get_secret_value())
    print("\n".join(f"ran {name}" for name in ran) or "Already up to date.")


if __name__ == "__main__":
    main()

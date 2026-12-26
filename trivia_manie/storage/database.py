import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from importlib.resources import files
from pathlib import Path


@contextmanager
def transaction(db: sqlite3.Connection) -> Iterator[None]:
    """Serialize a command's read/check/write sequence across host processes."""
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise


@contextmanager
def open_database(path: str | Path) -> Iterator[sqlite3.Connection]:
    db = sqlite3.connect(path, timeout=10, autocommit=True)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        migrations = files("trivia_manie.storage").joinpath("migrations")
        with transaction(db):
            db.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name TEXT PRIMARY KEY)")
            applied = {row["name"] for row in db.execute("SELECT name FROM schema_migrations")}
            for entry in sorted(migrations.iterdir(), key=lambda item: item.name):
                if entry.name.endswith(".sql") and entry.name not in applied:
                    db.executescript(entry.read_text(encoding="utf-8"))
                    db.execute("INSERT INTO schema_migrations VALUES (?)", (entry.name,))
        yield db
    finally:
        db.close()

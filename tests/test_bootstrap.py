import sqlite3
from contextlib import closing
from pathlib import Path


def test_sqlite_persists_after_reopening(tmp_path: Path) -> None:
    database = tmp_path / "smoke.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE sample(name TEXT NOT NULL)")
        connection.execute("INSERT INTO sample VALUES (?)", ("Team A",))
    with closing(sqlite3.connect(database)) as reopened:
        assert reopened.execute("SELECT name FROM sample").fetchone() == ("Team A",)

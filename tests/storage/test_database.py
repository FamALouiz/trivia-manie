import sqlite3
from contextlib import closing
from importlib.resources import files
from pathlib import Path

import pytest

from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.league.standings import get_standings
from trivia_manie.match import status
from trivia_manie.storage.database import open_database


def populated_predecessor(path: Path, version: int) -> None:
    migrations = files("trivia_manie.storage").joinpath("migrations")
    with closing(sqlite3.connect(path, autocommit=True)) as old:
        old.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
        for file in sorted(migrations.iterdir(), key=lambda item: item.name):
            if file.name.endswith(".sql") and int(file.name[:3]) <= version:
                old.executescript(file.read_text("utf-8"))
                old.execute("INSERT INTO schema_migrations VALUES (?)", (file.name,))
        old.executescript("""
            INSERT INTO leagues VALUES (12, 'Existing', 'active', 1, 30, 15);
            INSERT INTO teams VALUES (5, 12, 'A', 'a'), (6, 12, 'B', 'b'), (7, 12, 'C', 'c');
            INSERT INTO fixtures VALUES (20, 12, 5, 6, 5, 'unplayed'),
                                        (21, 12, 5, 7, 7, 'unplayed'),
                                        (22, 12, 6, 7, 6, 'unplayed');
        """)
        if version >= 4:
            old.execute("UPDATE fixtures SET status = 'confirmed' WHERE id = 20")
            old.execute("INSERT INTO fixture_results VALUES (20, 0, 2)")
        if version >= 5:
            old.executescript("""
                UPDATE fixtures SET status = 'active' WHERE id = 21;
                INSERT INTO matches VALUES (21, 1, 'review', 7, NULL);
                INSERT INTO match_slots VALUES
                    (21, 1, 'q1', 'Choose one', '["1","2","3","4"]', 'A', 'A', 7),
                    (21, 2, 'q2', 'Choose two', '["1","2","3","4"]', 'B', NULL, NULL);
                INSERT INTO seen_questions VALUES (12, 'q1');
            """)
        if version >= 6:
            old.executescript("""
                INSERT INTO seen_questions VALUES (12, 'first-version');
                INSERT INTO voided_questions VALUES
                    (21, 1, 3, 'first-version', 'Old prompt', '["A","B","C","D"]', 'C', 'C', 7);
            """)


@pytest.mark.parametrize("version", [3, 4, 5, 6])
def test_populated_schema_upgrade_preserves_fixtures_results_and_play(
    tmp_path: Path, version: int
) -> None:
    path = tmp_path / "season.db"
    populated_predecessor(path, version)
    with open_database(path) as current:
        assert [f.id for f in list_fixtures(current, 12)] == [20, 21, 22]
        standings = get_standings(current, 12)
        if version == 3:
            assert all(row.played == 0 for row in standings)
        else:
            assert (standings[0].name, standings[0].league_points) == ("B", 3)
        if version >= 5:
            view = status(current, 21)
            assert (view.phase, view.revision, view.awarded_team_id) == ("review", 7, 7)
            assert view.prompt == "Choose one"
            assert current.execute(
                "SELECT 1 FROM seen_questions WHERE question_id = 'q1'"
            ).fetchone()
        history = current.execute(
            "SELECT question_id, slot, reversed_award_team_id FROM voided_questions"
        )
        assert [tuple(row) for row in history] == (
            [("first-version", 1, 7)] if version >= 6 else []
        )


def test_failed_upgrade_rolls_back_schema_and_can_retry(tmp_path: Path) -> None:
    path = tmp_path / "upgrade.db"
    populated_predecessor(path, 5)
    with closing(sqlite3.connect(path, autocommit=True)) as old:
        old.execute("""
            CREATE TRIGGER interrupt_upgrade BEFORE INSERT ON schema_migrations
            WHEN NEW.name = '006_voided_questions.sql'
            BEGIN SELECT RAISE(ABORT, 'interrupted'); END
        """)
    with pytest.raises(sqlite3.IntegrityError, match="interrupted"), open_database(path):
        pass
    with closing(sqlite3.connect(path, autocommit=True)) as old:
        assert (
            old.execute("SELECT name FROM sqlite_schema WHERE name = 'voided_questions'").fetchone()
            is None
        )
        assert old.execute("SELECT revision FROM matches WHERE fixture_id = 21").fetchone() == (7,)
        old.execute("DROP TRIGGER interrupt_upgrade")
    with open_database(path) as upgraded:
        assert status(upgraded, 21).awarded_team_id == 7


def test_sqlite_persists_after_reopening(tmp_path: Path) -> None:
    database = tmp_path / "smoke.sqlite3"
    with closing(sqlite3.connect(database)) as connection, connection:
        connection.execute("CREATE TABLE sample(name TEXT NOT NULL)")
        connection.execute("INSERT INTO sample VALUES (?)", ("Team A",))
    with closing(sqlite3.connect(database)) as reopened:
        assert reopened.execute("SELECT name FROM sample").fetchone() == ("Team A",)


def test_existing_setup_gains_fixtures_on_upgrade(tmp_path: Path) -> None:
    path = tmp_path / "old.db"
    db = sqlite3.connect(path)
    try:
        db.executescript(
            files("trivia_manie.storage")
            .joinpath("migrations", "001_leagues.sql")
            .read_text("utf-8")
        )
        db.execute("CREATE TABLE schema_migrations (name TEXT PRIMARY KEY)")
        db.execute("INSERT INTO schema_migrations VALUES ('001_leagues.sql')")
        db.execute("INSERT INTO leagues VALUES (12, 'Existing', 'setup', 10, 30, 15)")
        db.executemany("INSERT INTO teams VALUES (?, 12, ?, ?)", [(5, "A", "a"), (6, "B", "b")])
        db.commit()
    finally:
        db.close()
    with open_database(path) as current:
        (first,) = list_fixtures(current, 12)
        assert (first.team_a_id, first.team_b_id, first.starter_id) == (5, 6, 5)

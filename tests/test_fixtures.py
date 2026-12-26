import json
import sqlite3
from importlib.resources import files
from itertools import combinations
from pathlib import Path

import pytest

from trivia_manie.cli import main
from trivia_manie.league import add_team, create_league, remove_team
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.storage.database import open_database


@pytest.mark.parametrize("teams_count", [1, 2, 4, 5])
def test_each_pair_meets_once_with_balanced_starts(teams_count: int) -> None:
    with open_database(":memory:") as db:
        league = create_league(db, "Quiz")
        teams = [add_team(db, league.id, str(n)) for n in range(teams_count)]
        fixtures = list_fixtures(db, league.id)
        assert [(f.team_a_id, f.team_b_id) for f in fixtures] == list(
            combinations([t.id for t in teams], 2)
        )
        for team in teams:
            starts = sum(f.starter_id == team.id for f in fixtures)
            assert abs(starts - (teams_count - 1 - starts)) <= 1


def test_fixture_ids_survive_roster_edits_and_reopening(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "host.db"
    with open_database(path) as db:
        league = create_league(db, "Quiz")
        for name in ("Red", "Green", "Blue"):
            add_team(db, league.id, name)
        original = list_fixtures(db, league.id)
        fourth = add_team(db, league.id, "Purple")
        remove_team(db, league.id, fourth.id)
        assert list_fixtures(db, league.id) == original
    with open_database(path) as db:
        assert list_fixtures(db, league.id) == original
    assert main(["--db", str(path), "fixtures", str(league.id)]) == 0
    result = json.loads(capsys.readouterr().out)
    assert [row["id"] for row in result] == [fixture.id for fixture in original]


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

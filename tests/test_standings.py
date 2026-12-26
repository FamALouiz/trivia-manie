import json
from pathlib import Path

import pytest

from trivia_manie.cli import main
from trivia_manie.league import add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.storage.database import open_database


def test_standings_include_all_teams_before_any_result(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "league.db"
    with open_database(path) as db:
        league = create_league(db, "Friday")
        add_team(db, league.id, "Owls")
        add_team(db, league.id, "Badgers")
    assert main(["--db", str(path), "standings", str(league.id)]) == 0
    table = json.loads(capsys.readouterr().out)
    assert [(row["name"], row["rank"], row["played"]) for row in table] == [
        ("Badgers", 1, 0),
        ("Owls", 1, 0),
    ]


@pytest.mark.parametrize(
    ("scores", "expected"),
    [
        # A–B 4–1, A–C 3–4, B–C 3–1. All three have three league points.
        (
            [(4, 1), (3, 4), (3, 1)],
            [("A", 1, 3, 2, 7), ("C", 2, 3, -1, 5), ("B", 3, 3, -1, 4)],
        ),
        (
            [(0, 0), (1, 0), (1, 0)],
            [("A", 1, 4, 1, 1), ("B", 1, 4, 1, 1), ("C", 3, 0, -2, 0)],
        ),
    ],
)
def test_official_results_drive_league_ranking(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    scores: list[tuple[int, int]],
    expected: list[tuple[str, int, int, int, int]],
) -> None:
    path = tmp_path / "league.db"
    with open_database(path) as db:
        league = create_league(db, "Friday")
        for name in "ABC":
            add_team(db, league.id, name)
        fixtures = list_fixtures(db, league.id)
        for fixture, score in zip(fixtures, scores, strict=True):
            db.execute("INSERT INTO fixture_results VALUES (?, ?, ?)", (fixture.id, *score))
            db.execute("UPDATE fixtures SET status = 'confirmed' WHERE id = ?", (fixture.id,))
    assert main(["--db", str(path), "standings", str(league.id)]) == 0
    table = json.loads(capsys.readouterr().out)
    assert [
        (row["name"], row["rank"], row["league_points"], row["difference"], row["points_for"])
        for row in table
    ] == expected
    assert all(row["played"] == 2 for row in table)

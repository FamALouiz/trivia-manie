import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from trivia_manie.league import Rules, add_team, create_league, get_league
from trivia_manie.league.fixtures import Fixture, list_fixtures
from trivia_manie.league.standings import get_standings
from trivia_manie.match import act
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def create_fixture(db: sqlite3.Connection, team_count: int = 2) -> Fixture:
    league = create_league(db, "League", Rules(1))
    for name in "ABC"[:team_count]:
        add_team(db, league.id, name)
    fixture = list_fixtures(db, league.id)[0]
    start_fixture(
        db,
        fixture.id,
        [
            {
                "id": str(i),
                "type": "multiple_choice",
                "prompt": f"Prompt {i}",
                "choices": ["One", "Two", "Three", "Four"],
                "correct_choice": "B",
            }
            for i in range(2)
        ],
    )
    return fixture


def test_final_score_becomes_official_only_on_confirmation() -> None:
    with open_database(":memory:") as db:
        fixture = create_fixture(db)
        db.execute("UPDATE matches SET phase='review', slot=2 WHERE fixture_id=?", (fixture.id,))
        db.execute(
            "UPDATE match_slots SET awarded_team_id=? WHERE fixture_id=?",
            (fixture.team_b_id, fixture.id),
        )
        assert all(team.played == 0 for team in get_standings(db, fixture.league_id))
        act(db, fixture.id, "confirm", slot=2, revision=0)
        table = get_standings(db, fixture.league_id)
        assert [(row.name, row.points_for, row.league_points) for row in table] == [
            ("B", 2, 3),
            ("A", 0, 0),
        ]
        assert get_league(db, fixture.league_id).status == "complete"


def test_correct_opening_answers_confirm_a_draw_at_the_end() -> None:
    with open_database(":memory:") as db:
        fixture = create_fixture(db)
        first = act(db, fixture.id, "show", slot=1, revision=0, now_ms=1000)
        review = act(
            db, fixture.id, "answer", slot=1, revision=first.revision, choice="B", now_ms=1001
        )
        with pytest.raises(ValueError, match="Cannot confirm"):
            act(db, fixture.id, "confirm", slot=1, revision=review.revision)
        second = act(db, fixture.id, "next", slot=1, revision=review.revision, now_ms=1002)
        review = act(
            db, fixture.id, "answer", slot=2, revision=second.revision, choice="B", now_ms=1003
        )
        official = act(db, fixture.id, "confirm", slot=2, revision=review.revision)
        assert official.league_status == "complete"
        assert [(row.draws, row.league_points) for row in official.standings] == [(1, 1), (1, 1)]


def test_scoreless_draw_keeps_season_open_when_another_fixture_remains() -> None:
    with open_database(":memory:") as db:
        fixture = create_fixture(db, team_count=3)
        db.execute("UPDATE matches SET phase='review', slot=2 WHERE fixture_id=?", (fixture.id,))
        result = act(db, fixture.id, "confirm", slot=2, revision=0)
        assert result.phase == "confirmed"
        assert get_league(db, fixture.league_id).status == "active"
        table = get_standings(db, fixture.league_id)
        assert [(row.name, row.draws, row.league_points) for row in table] == [
            ("A", 1, 1),
            ("B", 1, 1),
            ("C", 0, 0),
        ]
        assert [f.status for f in list_fixtures(db, fixture.league_id)] == [
            "confirmed",
            "unplayed",
            "unplayed",
        ]


def test_two_hosts_receive_the_same_recorded_confirmation(tmp_path: Path) -> None:
    path = tmp_path / "final.db"
    with open_database(path) as db:
        fixture = create_fixture(db)
        db.execute("UPDATE matches SET phase='review', slot=2 WHERE fixture_id=?", (fixture.id,))
    ready = Barrier(2)

    def confirm() -> tuple[str, int]:
        with open_database(path) as db:
            ready.wait(timeout=10)
            view = act(db, fixture.id, "confirm", slot=2, revision=0)
            return view.phase, view.revision

    with ThreadPoolExecutor(max_workers=2) as pool:
        attempts = [pool.submit(confirm) for _ in range(2)]
        assert [attempt.result() for attempt in attempts] == [("confirmed", 1)] * 2
    with open_database(path) as db:
        assert [row.played for row in get_standings(db, fixture.league_id)] == [1, 1]


def test_failed_confirmation_recovers_the_provisional_fixture(tmp_path: Path) -> None:
    path = tmp_path / "failure.db"
    with open_database(path) as db:
        fixture = create_fixture(db)
        db.execute("UPDATE matches SET phase='review', slot=2 WHERE fixture_id=?", (fixture.id,))
        db.execute(
            """CREATE TEMP TRIGGER break_confirmation BEFORE UPDATE OF status ON leagues
               BEGIN SELECT RAISE(ABORT, 'interrupted'); END"""
        )
        with pytest.raises(sqlite3.IntegrityError, match="interrupted"):
            act(db, fixture.id, "confirm", slot=2, revision=0)
    with open_database(path) as db:
        assert list_fixtures(db, fixture.league_id)[0].status == "active"
        assert [row.played for row in get_standings(db, fixture.league_id)] == [0, 0]
        assert act(db, fixture.id, "confirm", slot=2, revision=0).phase == "confirmed"

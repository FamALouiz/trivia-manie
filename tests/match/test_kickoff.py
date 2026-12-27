import json
import sqlite3
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Barrier

import pytest

from trivia_manie.cli import main
from trivia_manie.league import Rules, add_team, configure_league, create_league, get_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def question_set() -> list[dict[str, object]]:
    return [
        {
            "id": f"test-{n}",
            "type": "multiple_choice",
            "prompt": f"Prompt {n}",
            "choices": ["One", "Two", "Three", "Four"],
            "correct_choice": "B",
        }
        for n in range(2)
    ]


def draft_league(db: sqlite3.Connection) -> int:
    league = create_league(db, "League", Rules(1))
    for name in ("Lions", "Owls", "Otters"):
        add_team(db, league.id, name)
    return league.id


def test_kickoff_starts_chosen_fixture_with_an_untimed_hidden_question() -> None:
    with open_database(":memory:") as db:
        league = draft_league(db)
        fixture = list_fixtures(db, league)[1]
        view = start_fixture(db, fixture.id, question_set())
        assert view.fixture_id == fixture.id
        assert view.slot == 1
        assert view.total_slots == 2
        assert view.opener_id == fixture.starter_id
        assert view.phase == "ready"
        assert get_league(db, league).status == "active"
        with pytest.raises(ValueError, match="locked"):
            configure_league(db, league, opening_seconds=10)


def test_rejected_sets_leave_fixture_unstarted_and_scope_reuse_to_the_league() -> None:
    with open_database(":memory:") as db:
        league = draft_league(db)
        fixture = list_fixtures(db, league)[0]
        with pytest.raises(ValueError, match="at least 1"):
            start_fixture(db, fixture.id, [])
        # Usage is written on display by the match engine, across multiple fixtures.
        db.execute(
            "INSERT INTO seen_questions (league_id, question_id) VALUES (?, ?)", (league, "test-1")
        )
        with pytest.raises(ValueError, match=r"Question [12]\.id has already been shown"):
            start_fixture(db, fixture.id, question_set())
        assert get_league(db, league).status == "setup"
        assert list_fixtures(db, league)[0].status == "unplayed"
        updated = question_set()
        updated[1]["id"] = "fresh"
        assert start_fixture(db, fixture.id, updated).phase == "ready"
        other = draft_league(db)
        assert start_fixture(db, list_fixtures(db, other)[0].id, question_set()).phase == "ready"


def test_cli_saves_snapshot_independent_of_supplier_file_and_prints_only_ready(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "league.sqlite3"
    with open_database(path) as db:
        league = draft_league(db)
        fixture = list_fixtures(db, league)[0]
    source = tmp_path / "source.json"
    source.write_text(json.dumps(question_set()), encoding="utf-8")
    assert main(["--db", str(path), "start", str(fixture.id), str(source)]) == 0
    ready = json.loads(capsys.readouterr().out)
    assert ready == {
        "fixture_id": fixture.id,
        "opener_id": fixture.starter_id,
        "total_slots": 2,
        "slot": 1,
        "revision": 0,
        "phase": "ready",
    }
    source.write_text("[]", encoding="utf-8")
    with open_database(path) as db:
        # The snapshot is the storage contract consumed by the first display.
        rows = db.execute(
            """SELECT slot, prompt, choices_json, correct_choice FROM match_slots
               WHERE fixture_id = ? ORDER BY slot""",
            (fixture.id,),
        ).fetchall()
        assert [row["slot"] for row in rows] == [1, 2]
        assert {row["prompt"] for row in rows} == {"Prompt 0", "Prompt 1"}
        for row in rows:
            assert json.loads(row["choices_json"]) == ["One", "Two", "Three", "Four"]
            assert row["correct_choice"] == "B"
        assert db.execute("SELECT COUNT(*) FROM seen_questions").fetchone()[0] == 0


def test_racing_hosts_admit_one_active_fixture_per_league(tmp_path: Path) -> None:
    path = tmp_path / "race.sqlite3"
    with open_database(path) as db:
        league = draft_league(db)
        fixtures = list_fixtures(db, league)
    ready = Barrier(2)

    def attempt(fixture_id: int) -> str:
        with open_database(path) as db:
            ready.wait(timeout=10)
            try:
                start_fixture(db, fixture_id, question_set())
            except ValueError as exc:
                return str(exc)
            return "started"

    with ThreadPoolExecutor(max_workers=2) as pool:
        outcomes = list(pool.map(attempt, [fixtures[0].id, fixtures[1].id]))
    assert outcomes.count("started") == 1
    assert any("Resume active fixture" in message for message in outcomes)
    with open_database(path) as db:
        assert [f.status for f in list_fixtures(db, league)].count("active") == 1

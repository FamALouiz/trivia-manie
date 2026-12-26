import json
import sqlite3
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path

import pytest

from trivia_manie.cli import main
from trivia_manie.cli import match as match_commands
from trivia_manie.league import Rules, add_team, create_league
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.match.kickoff import start_fixture
from trivia_manie.storage.database import open_database


def test_slow_open_preserves_input_time_and_full_display_time(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "host.db"
    with open_database(path) as db:
        league = create_league(db, "League", Rules(1))
        for name in ("Red", "Blue"):
            add_team(db, league.id, name)
        fixture = list_fixtures(db, league.id)[0]
        start_fixture(
            db,
            fixture.id,
            [
                {
                    "id": str(i),
                    "type": "multiple_choice",
                    "prompt": "Choose",
                    "choices": ["1", "2", "3", "4"],
                    "correct_choice": "B",
                }
                for i in range(2)
            ],
        )
    now = 100_000

    @contextmanager
    def slow_open(path: Path) -> Iterator[sqlite3.Connection]:
        nonlocal now
        now += 10_000
        with open_database(path) as db:
            yield db

    monkeypatch.setattr(match_commands, "epoch_ms", lambda: now)
    monkeypatch.setattr(match_commands, "open_database", slow_open)
    base = ["--db", str(path), "match", str(fixture.id)]
    assert main([*base, "show", "--slot", "1", "--revision", "0"]) == 0
    live = json.loads(capsys.readouterr().out)
    assert live["deadline_ms"] == 140_000
    now = 139_999
    assert main([*base, "answer", "B", "--slot", "1", "--revision", str(live["revision"])]) == 0
    review = json.loads(capsys.readouterr().out)
    assert review["phase"] == "review"
    assert review["awarded_team_id"] == fixture.starter_id


def test_unavailable_database_exits_with_an_operator_message(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    missing_parent = tmp_path / "missing" / "game.db"
    assert main(["--db", str(missing_parent), "league", "list"]) == 1
    assert "Database error" in capsys.readouterr().err

import json
from pathlib import Path

import pytest

from trivia_manie.cli import main
from trivia_manie.league import (
    Rules,
    add_team,
    configure_league,
    create_league,
    get_league,
    remove_team,
    rename_team,
)
from trivia_manie.storage.database import open_database


def test_rules_and_roster_survive_reopening_the_league(tmp_path: Path) -> None:
    path = tmp_path / "league.sqlite3"
    with open_database(path) as db:
        league = create_league(db, "Friday League")
        assert league.rules == Rules(10, 30, 15)
        configure_league(db, league.id, questions_per_team=4, steal_seconds=10)
        first = add_team(db, league.id, "Lions")
        second = add_team(db, league.id, "Owls")
    with open_database(path) as db:
        saved = get_league(db, league.id)
    assert saved.name == "Friday League"
    assert saved.rules == Rules(4, 30, 10)
    assert saved.teams == (first, second)


def test_roster_edits_preserve_identity_and_enforce_unique_names(tmp_path: Path) -> None:
    with open_database(tmp_path / "league.db") as db:
        league = create_league(db, "Quiz")
        first = add_team(db, league.id, "  Straße  ")
        with pytest.raises(ValueError, match="already exists"):
            add_team(db, league.id, "STRASSE")
        with pytest.raises(ValueError, match="name"):
            add_team(db, league.id, "   ")
        second = add_team(db, league.id, "Finches")
        with pytest.raises(ValueError, match="already exists"):
            rename_team(db, league.id, second.id, first.name)
        renamed = rename_team(db, league.id, first.id, "Wrens")
        assert renamed.id == first.id
        assert get_league(db, league.id).teams == (renamed, second)
        remove_team(db, league.id, first.id)
        assert get_league(db, league.id).teams == (second,)


def test_invalid_rules_preserve_the_previous_configuration(tmp_path: Path) -> None:
    with open_database(tmp_path / "league.db") as db:
        league = create_league(db, "Quiz")
        with pytest.raises(ValueError, match="positive whole number"):
            configure_league(db, league.id, questions_per_team=0)
        assert get_league(db, league.id).rules == Rules()


def test_host_registers_a_team_and_recovers_it_via_cli(
    tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    base = ["--db", str(tmp_path / "host.sqlite3")]
    assert main([*base, "league", "create", "Friday"]) == 0
    league_id = str(json.loads(capsys.readouterr().out)["id"])
    assert main([*base, "team", "add", league_id, "Foxes"]) == 0
    team = json.loads(capsys.readouterr().out)
    assert main([*base, "league", "show", league_id]) == 0
    assert json.loads(capsys.readouterr().out)["teams"] == [team]
    with pytest.raises(SystemExit) as invalid:
        main([*base, "league", "configure", league_id, "--opening-seconds", "0.5"])
    assert invalid.value.code == 2

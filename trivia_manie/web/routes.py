import sqlite3
from collections.abc import Callable
from dataclasses import asdict

from trivia_manie.league import (
    Rules,
    add_team,
    configure_league,
    create_league,
    get_league,
    list_leagues,
    remove_team,
    rename_team,
)
from trivia_manie.league.fixtures import list_fixtures
from trivia_manie.league.standings import get_standings
from trivia_manie.match import acknowledge_display, act, prepare_display, status
from trivia_manie.match.kickoff import start_fixture


class UnknownRoute(ValueError):
    pass


def _text(data: dict[str, object], key: str) -> str:
    value = data.get(key)
    if not isinstance(value, str):
        raise ValueError(f"{key} must be text")
    return value


def _integer(data: dict[str, object], key: str) -> int:
    value = data.get(key)
    if type(value) is not int:
        raise ValueError(f"{key} must be a whole number")
    return value


def _rules(data: dict[str, object]) -> dict[str, int]:
    fields = ("questions_per_team", "opening_seconds", "steal_seconds")
    return {key: _integer(data, key) for key in fields if key in data}


def _league_bundle(db: sqlite3.Connection, league_id: int) -> dict[str, object]:
    return {
        "league": asdict(get_league(db, league_id)),
        "fixtures": [asdict(fixture) for fixture in list_fixtures(db, league_id)],
        "standings": [asdict(team) for team in get_standings(db, league_id)],
    }


def _edit_league(db: sqlite3.Connection, league_id: int, data: dict[str, object]) -> None:
    match data.get("action"):
        case "configure":
            configure_league(db, league_id, **_rules(data))
        case "add-team":
            add_team(db, league_id, _text(data, "name"))
        case "rename-team":
            rename_team(db, league_id, _integer(data, "team_id"), _text(data, "name"))
        case "remove-team":
            remove_team(db, league_id, _integer(data, "team_id"))
        case _:
            raise ValueError("Unknown league action")


def dispatch(
    db: sqlite3.Connection,
    method: str,
    parts: list[str],
    data: dict[str, object],
    now_ms: int,
    *,
    display_clock: Callable[[], int] | None = None,
) -> object:
    """Translate a local browser request into the same commands used by the CLI."""
    match method, parts:
        case "GET", ["leagues"]:
            return [asdict(league) for league in list_leagues(db)]
        case "POST", ["leagues"]:
            league = create_league(db, _text(data, "name"), Rules(**_rules(data)))
            return _league_bundle(db, league.id)
        case _, ["leagues", identifier] if identifier.isdecimal():
            league_id = int(identifier)
            if method == "POST":
                _edit_league(db, league_id, data)
            return _league_bundle(db, league_id)
        case "POST", ["fixtures", identifier, "start"] if identifier.isdecimal():
            fixture_id = int(identifier)
            start_fixture(db, fixture_id, data.get("questions"))
            view = status(db, fixture_id, now_ms=now_ms)
        case "GET", ["matches", identifier] if identifier.isdecimal():
            view = status(db, int(identifier), now_ms=now_ms)
        case "POST", ["matches", identifier, "prepare"] if identifier.isdecimal():
            view = prepare_display(
                db,
                int(identifier),
                _text(data, "action"),
                slot=_integer(data, "slot"),
                revision=_integer(data, "revision"),
                now_ms=now_ms,
            )
        case "POST", ["matches", identifier, "display"] if identifier.isdecimal():
            view = acknowledge_display(
                db,
                int(identifier),
                slot=_integer(data, "slot"),
                revision=_integer(data, "revision"),
                display_clock=display_clock or (lambda: now_ms),
                action=_text(data, "action") if "action" in data else None,
                choice=_text(data, "choice") if data.get("choice") is not None else None,
                received_ms=now_ms,
            )
        case "POST", ["matches", identifier] if identifier.isdecimal():
            view = act(
                db,
                int(identifier),
                _text(data, "action"),
                slot=_integer(data, "slot"),
                revision=_integer(data, "revision"),
                choice=_text(data, "choice") if data.get("choice") is not None else None,
                replacement=data.get("replacement"),
                now_ms=now_ms,
                display_clock=display_clock,
            )
        case _:
            raise UnknownRoute("Unknown API route")
    return view

import argparse
import json
from dataclasses import asdict
from typing import TYPE_CHECKING

from trivia_manie.league import (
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
from trivia_manie.storage.database import open_database

if TYPE_CHECKING:
    from .app import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    league = registry.add("league", "Create and configure leagues")
    actions = league.add_subparsers(dest="action", required=True)
    actions.add_parser("create").add_argument("name")
    actions.add_parser("list")
    actions.add_parser("show").add_argument("league_id", type=int)
    configure = actions.add_parser("configure")
    configure.add_argument("league_id", type=int)
    configure.add_argument("--questions-per-team", type=int)
    configure.add_argument("--opening-seconds", type=int)
    configure.add_argument("--steal-seconds", type=int)
    league.set_defaults(handler=_league_command)

    team = registry.add("team", "Edit a league's roster")
    edits = team.add_subparsers(dest="action", required=True)
    add = edits.add_parser("add")
    rename = edits.add_parser("rename")
    remove = edits.add_parser("remove")
    for edit in (add, rename, remove):
        edit.add_argument("league_id", type=int)
    for edit in (rename, remove):
        edit.add_argument("team_id", type=int)
    for edit in (add, rename):
        edit.add_argument("name")
    team.set_defaults(handler=_team_command)

    fixtures = registry.add("fixtures", "List a league's fixtures and opening teams")
    fixtures.add_argument("league_id", type=int)
    fixtures.set_defaults(handler=_fixtures)

    standings = registry.add("standings", "Show the league standings")
    standings.add_argument("league_id", type=int)
    standings.set_defaults(handler=_standings)


def _league_command(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        if args.action == "list":
            print(json.dumps([asdict(league) for league in list_leagues(db)]))
            return 0
        if args.action == "create":
            league = create_league(db, args.name)
        elif args.action == "show":
            league = get_league(db, args.league_id)
        else:
            league = configure_league(
                db,
                args.league_id,
                questions_per_team=args.questions_per_team,
                opening_seconds=args.opening_seconds,
                steal_seconds=args.steal_seconds,
            )
        print(json.dumps(asdict(league)))
    return 0


def _team_command(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        if args.action == "remove":
            remove_team(db, args.league_id, args.team_id)
            print(json.dumps({"removed_team_id": args.team_id}))
            return 0
        if args.action == "add":
            team = add_team(db, args.league_id, args.name)
        else:
            team = rename_team(db, args.league_id, args.team_id, args.name)
        print(json.dumps(asdict(team)))
    return 0


def _fixtures(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        rows = list_fixtures(db, args.league_id)
        print(json.dumps([asdict(row) for row in rows]))
    return 0


def _standings(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        rows = get_standings(db, args.league_id)
        print(json.dumps([asdict(row) for row in rows]))
    return 0

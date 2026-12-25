import argparse
import json
from dataclasses import asdict
from typing import TYPE_CHECKING

from .database import open_database
from .fixtures import list_fixtures

if TYPE_CHECKING:
    from .cli import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    parser = registry.add("fixtures", "List a league's fixtures and opening teams")
    parser.add_argument("league_id", type=int)
    parser.set_defaults(handler=_fixtures)


def _fixtures(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        print(json.dumps([asdict(fixture) for fixture in list_fixtures(db, args.league_id)]))
    return 0

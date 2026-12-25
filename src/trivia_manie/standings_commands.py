import argparse
import json
from dataclasses import asdict
from typing import TYPE_CHECKING

from .database import open_database
from .standings import get_standings

if TYPE_CHECKING:
    from .cli import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    command = registry.add("standings", "Show the league standings")
    command.add_argument("league_id", type=int)
    command.set_defaults(handler=_show)


def _show(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        rows = get_standings(db, args.league_id)
        print(json.dumps([asdict(row) for row in rows]))
    return 0

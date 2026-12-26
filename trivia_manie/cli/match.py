import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from trivia_manie.clock import epoch_ms
from trivia_manie.match import act, status
from trivia_manie.questions import read_question_file
from trivia_manie.storage.database import open_database

if TYPE_CHECKING:
    from .app import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    parser = registry.add("match", "Inspect or act on a displayed match")
    parser.add_argument("fixture_id", type=int)
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("status", help="Get the current public view")
    for action in ("show", "answer", "pass", "start-steal", "next", "replace", "confirm"):
        command = actions.add_parser(action)
        command.add_argument("--slot", required=True, type=int, help="Displayed slot")
        command.add_argument("--revision", required=True, type=int, help="Displayed revision")
        if action == "answer":
            command.add_argument("choice", type=str.upper, choices="ABCD")
        if action == "replace":
            command.add_argument("spare", type=Path)
    parser.set_defaults(handler=_match_command)


def _match_command(args: argparse.Namespace) -> int:
    received_ms = epoch_ms()
    with open_database(args.db) as db:
        if args.action == "status":
            view = status(db, args.fixture_id)
        else:
            spare = read_question_file(args.spare) if args.action == "replace" else None
            view = act(
                db,
                args.fixture_id,
                args.action,
                slot=args.slot,
                revision=args.revision,
                choice=getattr(args, "choice", None),
                replacement=spare,
                now_ms=received_ms,
                display_clock=epoch_ms,
            )
        print(json.dumps(asdict(view)))
    return 0

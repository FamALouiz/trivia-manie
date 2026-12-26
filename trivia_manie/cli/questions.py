import argparse
from pathlib import Path
from typing import TYPE_CHECKING

from trivia_manie.questions import load_question_set

if TYPE_CHECKING:
    from .app import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    parser = registry.add("questions", "Check a supplier question file")
    commands = parser.add_subparsers(dest="question_action", required=True)
    check = commands.add_parser("check", help="Validate a match question set")
    check.add_argument("file", type=Path)
    check.add_argument("--per-team", required=True, type=int)
    check.set_defaults(handler=_check)


def _check(args: argparse.Namespace) -> int:
    questions = load_question_set(args.file, args.per_team)
    print(f"Validated {len(questions)} questions.")
    return 0

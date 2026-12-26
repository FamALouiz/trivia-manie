import argparse
import json
from dataclasses import asdict
from pathlib import Path
from typing import TYPE_CHECKING

from trivia_manie.match.kickoff import start_fixture
from trivia_manie.questions import read_question_file
from trivia_manie.storage.database import open_database

if TYPE_CHECKING:
    from .app import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    parser = registry.add("start", "Start a fixture with an ordered question file")
    parser.add_argument("fixture_id", type=int)
    parser.add_argument("file", type=Path)
    parser.set_defaults(handler=_start)


def _start(args: argparse.Namespace) -> int:
    question_data = read_question_file(args.file)
    with open_database(args.db) as db:
        ready = start_fixture(db, args.fixture_id, question_data)
    print(json.dumps(asdict(ready)))
    return 0

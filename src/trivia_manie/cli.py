import argparse
import sqlite3
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import cast

from . import (
    fixture_commands,
    host_commands,
    kickoff_commands,
    league_commands,
    match_commands,
    question_commands,
    serve_commands,
    standings_commands,
)


class CommandRegistry:
    """Top-level argparse groups, each registered by its feature module."""

    def __init__(self, parser: argparse.ArgumentParser) -> None:
        self._commands = parser.add_subparsers(dest="command")

    def add(self, name: str, description: str) -> argparse.ArgumentParser:
        return self._commands.add_parser(name, help=description, description=description)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="trivia-manie", description="Trivia Manie league host")
    parser.add_argument(
        "--db", type=Path, default=Path("trivia-manie.sqlite3"), help="database path"
    )
    registry = CommandRegistry(parser)
    league_commands.register(registry)
    question_commands.register(registry)
    fixture_commands.register(registry)
    standings_commands.register(registry)
    kickoff_commands.register(registry)
    match_commands.register(registry)
    host_commands.register(registry)
    serve_commands.register(registry)
    args = parser.parse_args(argv)
    handler = cast(Callable[[argparse.Namespace], int] | None, getattr(args, "handler", None))
    if handler is None:
        parser.print_help()
        return 0
    try:
        return handler(args)
    except sqlite3.DatabaseError as exc:
        print(f"Database error: {exc}", file=sys.stderr)
        return 1
    except (ValueError, OSError) as exc:
        print(str(exc), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

import argparse
import sys
from queue import Empty, Queue
from threading import Thread
from typing import TYPE_CHECKING, TextIO

from trivia_manie.clock import epoch_ms
from trivia_manie.storage.database import open_database

from .terminal import HostInput, run_host

if TYPE_CHECKING:
    from .app import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    parser = registry.add("host", "Play or resume a fixture with live countdowns")
    parser.add_argument("fixture_id", type=int)
    parser.set_defaults(handler=_host)


class ConsoleInput:
    """One blocking reader shared by all phases, requested one line at a time."""

    def __init__(self, stream: TextIO) -> None:
        self._requests: Queue[bool] = Queue()
        self._lines: Queue[HostInput] = Queue()
        self._pending = False
        Thread(target=self._read, args=(stream,), daemon=True).start()

    def _read(self, stream: TextIO) -> None:
        while self._requests.get():
            try:
                line = stream.readline()
            except (OSError, ValueError):
                line = ""
            self._lines.put(HostInput(line if line else None, epoch_ms()))
            if not line:
                return

    def wait(self, seconds: float) -> HostInput | None:
        if not self._pending:
            self._requests.put(True)
            self._pending = True
        try:
            event = self._lines.get(timeout=seconds)
        except Empty:
            return None
        self._pending = False
        return event

    def close(self) -> None:
        self._requests.put(False)


def _host(args: argparse.Namespace) -> int:
    with open_database(args.db) as db:
        console = ConsoleInput(sys.stdin)
        try:
            run_host(
                db,
                args.fixture_id,
                wait_input=console.wait,
                write=lambda line: print(line, flush=True),
            )
        finally:
            console.close()
    return 0

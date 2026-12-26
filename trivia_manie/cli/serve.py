import argparse
from typing import TYPE_CHECKING

from trivia_manie.web.server import HostServer

if TYPE_CHECKING:
    from .app import CommandRegistry


def register(registry: "CommandRegistry") -> None:
    command = registry.add("serve", "Run the local shared-screen host")
    command.add_argument("--port", type=int, default=8000, help="Local port (default: 8000)")
    command.set_defaults(handler=_serve)


def _serve(args: argparse.Namespace) -> int:
    if not 0 <= args.port <= 65535:
        raise ValueError("Port must be between 0 and 65535")
    with HostServer(args.db, args.port) as server:
        print(f"Trivia Manie is ready at http://127.0.0.1:{server.server_port}/", flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass
    return 0

import json
import sqlite3
from collections.abc import Callable
from dataclasses import asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
from pathlib import Path
from urllib.parse import urlsplit

from trivia_manie.clock import epoch_ms
from trivia_manie.match import MatchView
from trivia_manie.storage.database import open_database

from .routes import UnknownRoute, dispatch

_STATIC = files("trivia_manie.web").joinpath("static")
_ASSETS = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
    "/app.js": ("app.js", "text/javascript; charset=utf-8"),
    "/christmas-stage.png": ("christmas-stage.png", "image/png"),
    "/countdown-bell.wav": ("countdown-bell.wav", "audio/wav"),
    **{
        f"/js/{module.name}": (f"js/{module.name}", "text/javascript; charset=utf-8")
        for module in _STATIC.joinpath("js").iterdir()
        if module.is_file() and module.name.endswith(".js")
    },
}


class HostServer(ThreadingHTTPServer):
    def __init__(
        self, database: Path, port: int = 8000, clock: Callable[[], int] = epoch_ms
    ) -> None:
        self.database = database
        self.clock = clock
        super().__init__(("127.0.0.1", port), _Handler)


class _Handler(BaseHTTPRequestHandler):
    server: HostServer

    def log_request(self, code: int | str = "-", size: int | str = "-") -> None:
        # A visible countdown polls the host throughout play.
        if isinstance(code, int) and code >= 400:
            super().log_request(code, size)

    def _respond(self, code: int, mime: str, body: bytes) -> None:
        self.send_response(code)
        self.send_header("Content-Type", mime)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, value: object) -> None:
        self._respond(code, "application/json; charset=utf-8", json.dumps(value).encode("utf-8"))

    def _local(self) -> bool:
        port = self.server.server_port
        allowed = {f"127.0.0.1:{port}", f"localhost:{port}"}
        if port == 80:
            allowed.update(("127.0.0.1", "localhost"))
        if self.headers.get("Host") in allowed:
            return True
        self._json(403, {"error": "Use the local host address shown at startup"})
        return False

    def _api(self, path: str, data: dict[str, object]) -> None:
        now = self.server.clock()
        try:
            with open_database(self.server.database) as db:
                result = dispatch(
                    db,
                    self.command,
                    path.removeprefix("/api/").split("/"),
                    data,
                    now,
                    display_clock=self.server.clock,
                )
        except UnknownRoute as exc:
            self._json(404, {"error": str(exc)})
        except (ValueError, OverflowError) as exc:
            self._json(400, {"error": str(exc)})
        except sqlite3.Error:
            self._json(503, {"error": "Database unavailable. Refresh to see the saved state."})
        else:
            if isinstance(result, MatchView):
                result = {**asdict(result), "server_time_ms": self.server.clock()}
            self._json(200, result)

    def do_GET(self) -> None:
        if not self._local():
            return
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            self._api(path, {})
        elif path in _ASSETS:
            filename, mime = _ASSETS[path]
            asset = _STATIC.joinpath(filename)
            self._respond(200, mime, asset.read_bytes())
        else:
            self._json(404, {"error": "Unknown page"})

    def do_POST(self) -> None:
        if not self._local():
            return
        if self.headers.get("Origin") != f"http://{self.headers.get('Host')}":
            self._json(403, {"error": "Send game actions from the local game screen"})
            return
        if self.headers.get_content_type() != "application/json":
            self._json(415, {"error": "Send a JSON request"})
            return
        path = urlsplit(self.path).path
        if not path.startswith("/api/"):
            self._json(404, {"error": "Unknown page"})
            return
        length = self.headers.get("Content-Length", "")
        if not length.isascii() or not length.isdecimal():
            self._json(411, {"error": "A content length is required"})
            return
        try:
            content = json.loads(self.rfile.read(int(length)))
        except (ValueError, UnicodeDecodeError, OverflowError):
            self._json(400, {"error": "The request contains invalid JSON"})
            return
        if not isinstance(content, dict):
            self._json(400, {"error": "Send a JSON object"})
            return
        self._api(path, content)

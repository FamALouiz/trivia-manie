import http.client
import json
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

from trivia_manie.web.server import HostServer


@contextmanager
def running_host(path: Path) -> Iterator[HostServer]:
    with HostServer(path, port=0) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        try:
            yield server
        finally:
            server.shutdown()
            worker.join()


def request(
    server: HostServer,
    method: str,
    path: str,
    body: str | None = None,
    headers: dict[str, str] | None = None,
) -> tuple[int, bytes]:
    host = f"127.0.0.1:{server.server_port}"
    client = http.client.HTTPConnection(host, timeout=5)
    try:
        client.request(
            method,
            path,
            body,
            {"Content-Type": "application/json", "Origin": f"http://{host}", **(headers or {})},
        )
        response = client.getresponse()
        return response.status, response.read()
    finally:
        client.close()


def json_request(
    server: HostServer, path: str, body: dict[str, object] | None = None
) -> dict[str, Any]:
    method = "POST" if body is not None else "GET"
    status, content = request(server, method, path, json.dumps(body) if body is not None else None)
    assert status == 200, content
    result = json.loads(content)
    assert isinstance(result, dict)
    return result


def test_browser_can_create_and_reopen_a_league(tmp_path: Path) -> None:
    with running_host(tmp_path / "host.db") as server:
        bundle = json_request(server, "/api/leagues", {"name": "Friday"})
        assert bundle["league"]["name"] == "Friday"
        assert json_request(server, f"/api/leagues/{bundle['league']['id']}") == bundle


def test_studio_assets_are_available_from_the_installed_host(tmp_path: Path) -> None:
    with running_host(tmp_path / "host.db") as server:
        image_status, stage = request(server, "GET", "/christmas-stage.png")
        bell_status, bell = request(server, "GET", "/countdown-bell.wav")
        assert image_status == bell_status == 200
        assert stage.startswith(b"\x89PNG\r\n\x1a\n")
        assert bell[:4] == b"RIFF" and bell[8:12] == b"WAVE"


def test_public_http_flow_resumes_a_pending_steal_with_a_fresh_timer(tmp_path: Path) -> None:
    with running_host(tmp_path / "league.db") as server:
        now = 100_000
        server.clock = lambda: now
        bundle = json_request(server, "/api/leagues", {"name": "Friday", "questions_per_team": 1})
        league = f"/api/leagues/{bundle['league']['id']}"
        for name in ("Owls", "Foxes"):
            bundle = json_request(server, league, {"action": "add-team", "name": name})
        fixture = bundle["fixtures"][0]["id"]
        path = f"/api/matches/{fixture}"
        questions = [
            {
                "id": str(i),
                "type": "multiple_choice",
                "prompt": f"Prompt {i}",
                "choices": ["One", "Two", "Three", "Four"],
                "correct_choice": "B",
            }
            for i in range(2)
        ]
        view = json_request(server, f"/api/fixtures/{fixture}/start", {"questions": questions})
        assert (view["phase"], view["prompt"], view["correct_choice"]) == ("ready", None, None)

        def action(name: str, **kwargs: object) -> dict[str, Any]:
            return json_request(
                server,
                path,
                {"action": name, "slot": view["slot"], "revision": view["revision"], **kwargs},
            )

        view = action("show")
        first_prompt = view["prompt"]
        assert first_prompt in ("Prompt 0", "Prompt 1")
        assert (view["correct_choice"], view["deadline_ms"]) == (None, 130_000)
        now = 135_000
        view = json_request(server, path)
        assert (view["phase"], view["deadline_ms"], view["server_time_ms"]) == (
            "steal_ready",
            None,
            now,
        )
        view = action("start-steal")
        assert view["prompt"] == first_prompt
        assert view["deadline_ms"] == 150_000
        view = action("answer", choice="B")
        assert (view["phase"], view["correct_choice"]) == ("review", "B")
        view = action("next")
        assert {first_prompt, view["prompt"]} == {"Prompt 0", "Prompt 1"}
        view = action("answer", choice="B")
        official = action("confirm")
        assert official["league_status"] == "complete"
        assert [row["league_points"] for row in official["standings"]] == [3, 0]


def test_mutations_require_local_origin_and_json_and_unknown_files_are_hidden(
    tmp_path: Path,
) -> None:
    with running_host(tmp_path / "local.db") as server:
        path = "/api/leagues"
        payload = '{"name": "Friday"}'
        assert request(server, "POST", path, payload, {"Origin": "https://example.test"})[0] == 403
        assert request(server, "GET", path, headers={"Host": "example.test"})[0] == 403
        assert request(server, "POST", path, payload, {"Content-Type": "text/plain"})[0] == 415
        assert request(server, "POST", path, "[]")[0] == 400
        assert request(server, "POST", path, "{")[0] == 400
        assert request(server, "GET", "/local.db")[0] == 404
        assert json.loads(request(server, "GET", path)[1]) == []

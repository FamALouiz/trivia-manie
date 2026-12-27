import json
import os
import threading
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from playwright.sync_api import APIResponse, Browser, Locator, Page, Route, expect, sync_playwright

from trivia_manie.web.server import HostServer


@pytest.fixture(scope="session")
def browser() -> Iterator[Browser]:
    with sync_playwright() as driver:
        browser = driver.chromium.launch(channel=os.getenv("TRIVIA_BROWSER_CHANNEL"))
        yield browser
        browser.close()


@dataclass
class Clock:
    now_ms: int = 100_000

    def __call__(self) -> int:
        return self.now_ms


@dataclass
class MatchRoom:
    page: Page
    clock: Clock
    match_url: str
    league_url: str

    def control(self, action: str) -> Locator:
        return self.page.locator(f'[data-match="{action}"]')

    def answer(self, letter: str) -> Locator:
        return self.page.locator(f'[data-choice="{letter}"]')

    def saved(self) -> dict[str, Any]:
        response = self.page.request.get(self.match_url)
        assert response.ok
        view = response.json()
        assert isinstance(view, dict)
        return view


@pytest.fixture
def room(browser: Browser, tmp_path: Path) -> Iterator[MatchRoom]:
    clock = Clock()
    with HostServer(tmp_path / "league.db", port=0, clock=clock) as server:
        worker = threading.Thread(target=server.serve_forever)
        worker.start()
        context = browser.new_context(viewport={"width": 1280, "height": 900})
        try:
            page = context.new_page()
            page.set_default_timeout(8_000)
            page.clock.install()
            origin = f"http://127.0.0.1:{server.server_port}"
            page.goto(origin)
            page.get_by_role("button", name="New league").click()
            page.get_by_label("League name").fill("Friday")
            page.get_by_role("button", name="Create league").click()
            page.get_by_label("Questions per team").fill("2")
            page.get_by_role("button", name="Save rules").click()
            expect(page.get_by_role("status")).to_have_text("Rules saved.")
            for name in ("Lions", "Owls"):
                page.get_by_label("Team name").fill(name)
                page.get_by_role("button", name="Add team").click()
                expect(page.get_by_text(name, exact=True)).to_be_visible()
            page.get_by_role("button", name="View fixtures").click()
            page.get_by_role("button", name="Start fixture").first.click()
            questions = [
                {
                    "id": str(i),
                    "type": "multiple_choice",
                    "prompt": f"Prompt {i}?",
                    "choices": ["Red", "Blue", "Green", "Gold"],
                    "correct_choice": "B",
                }
                for i in range(1, 5)
            ]
            page.get_by_label("Question file").set_input_files(
                {
                    "name": "round.json",
                    "mimeType": "application/json",
                    "buffer": json.dumps(questions).encode(),
                }
            )
            page.get_by_role("dialog").get_by_role("button", name="Start fixture").click()
            expect(page.get_by_role("button", name="Show question")).to_be_visible()
            ids = parse_qs(urlsplit(page.url).fragment)
            yield MatchRoom(
                page,
                clock,
                f"{origin}/api/matches/{ids['fixture'][0]}",
                f"{origin}/api/leagues/{ids['league'][0]}",
            )
        finally:
            context.close()
            server.shutdown()
            worker.join()


def test_worked_match_renders_confirmation_and_recovers_standings(room: MatchRoom) -> None:
    page = room.page
    room.control("show").click()
    room.answer("A").click()
    expect(room.answer("A")).to_be_disabled()
    expect(page.get_by_text("Steal", exact=True)).to_be_visible()
    expect(room.control("replace")).to_be_visible()
    # Reload in a displayed steal. Its original deadline survives.
    deadline = room.saved()["deadline_ms"]
    page.reload()
    expect(room.answer("B")).to_be_enabled()
    assert room.saved()["deadline_ms"] == deadline
    room.answer("B").click()
    room.control("next").click()
    room.answer("B").click()
    room.control("next").click()
    room.control("pass").click()
    expect(page.get_by_text("Steal", exact=True)).to_be_visible()
    expect(room.control("replace")).to_be_visible()
    room.clock.now_ms += 15_000
    expect(room.control("next")).to_be_visible()
    with page.expect_response(room.match_url + "/display"):
        room.control("next").click()
    expect(page.get_by_text("Question 4 of 4", exact=True)).to_be_visible()
    expect(page.get_by_role("heading", name=room.saved()["prompt"], exact=True)).to_be_visible()
    expect(room.control("replace")).to_be_visible()
    room.clock.now_ms += 30_000
    expect(page.get_by_text("Steal", exact=True)).to_be_visible()
    room.answer("B").click()

    bundle_requests = []

    def fail_first_refresh(route: Route) -> None:
        bundle_requests.append(route.request.method)
        if len(bundle_requests) == 1:
            route.fulfill(status=503, json={"error": "Temporary refresh failure"})
        else:
            route.continue_()

    page.route(room.league_url, fail_first_refresh)
    room.control("confirm").click()
    standings = page.get_by_role("table", name="League standings")
    expect(standings).to_be_visible()
    expect(standings.locator("tbody tr").first.locator("th, td")).to_have_text(
        ["1", "Owls", "1", "1", "0", "0", "2", "1", "1", "3"]
    )
    expect(standings.locator("tbody tr").nth(1).locator("th, td")).to_have_text(
        ["2", "Lions", "1", "0", "0", "1", "1", "2", "-1", "0"]
    )
    expect(page.get_by_text("1 of 1 complete")).to_be_visible()
    assert len(bundle_requests) >= 2


def test_preparing_a_question_never_spends_time_before_visible_display(room: MatchRoom) -> None:
    page = room.page
    order = []
    prepared_prompt = ""

    def delay_question(route: Route) -> None:
        nonlocal prepared_prompt
        response = route.fetch()
        assert response.ok
        prepared_prompt = response.json()["prompt"]
        expect(page.get_by_role("heading", name=prepared_prompt, exact=True)).to_have_count(0)
        room.clock.now_ms += 45_000
        assert room.saved()["deadline_ms"] is None
        order.append("prepared")
        route.fulfill(response=response)

    def acknowledge_display(route: Route) -> None:
        expect(page.get_by_role("heading", name=prepared_prompt, exact=True)).to_be_visible()
        assert room.saved()["deadline_ms"] is None
        order.append("visible")
        route.continue_()

    page.route(room.match_url + "/prepare", delay_question)
    page.route(room.match_url + "/display", acknowledge_display)
    room.control("show").click()
    expect(room.control("replace")).to_be_visible()
    assert room.saved()["deadline_ms"] == room.clock.now_ms + 30_000
    assert order == ["prepared", "visible"]


def test_visible_answer_counts_while_display_receipt_is_in_transit(room: MatchRoom) -> None:
    page = room.page
    receipts: list[tuple[Route, APIResponse]] = []

    def hold_first_receipt(route: Route) -> None:
        body = route.request.post_data_json
        assert isinstance(body, dict)
        if body.get("action") is None:
            receipts.append((route, route.fetch()))
        else:
            route.continue_()

    page.route(room.match_url + "/display", hold_first_receipt)
    room.control("show").click()
    expect(room.answer("B")).to_be_enabled()
    room.answer("B").click()
    expect(room.control("next")).to_be_visible()
    assert len(receipts) == 1
    route, receipt = receipts[0]
    route.fulfill(response=receipt)
    expect(room.control("next")).to_be_visible()
    assert room.saved()["phase"] == "review"
    assert [team["score"] for team in room.saved()["teams"]] == [1, 0]


def test_modal_defers_steal_until_the_host_can_see_it(room: MatchRoom) -> None:
    page = room.page
    room.control("show").click()
    room.control("replace").click()
    expect(page.get_by_role("dialog")).to_be_visible()
    # Force the room to close the dialog before it learns of the expiry.
    # A delayed poll from the covered opening screen cannot start the steal.
    delayed: list[Route] = []
    page.route(room.match_url, lambda route: delayed.append(route), times=1)
    with page.expect_request(room.match_url):
        page.clock.run_for(700)
    room.clock.now_ms += 30_000
    assert room.saved()["phase"] == "steal_ready"
    room.clock.now_ms += 60_000
    assert room.saved()["phase"] == "steal_ready"
    assert room.saved()["deadline_ms"] is None
    page.get_by_role("button", name="Cancel").click()
    delayed[0].continue_()
    with page.expect_response(room.match_url + "/display"):
        room.control("start-steal").click()
    expect(room.control("replace")).to_be_visible()
    expect(room.answer("B")).to_be_enabled()
    assert room.saved()["deadline_ms"] == room.clock.now_ms + 15_000


def test_visibility_restore_keeps_expired_opener_pending_during_delayed_reload(
    room: MatchRoom,
) -> None:
    page = room.page
    room.control("show").click()
    expect(room.control("replace")).to_be_visible()
    # Headless tab activation differs between browser channels. Deliver the Page
    # Visibility API signal while keeping the real DOM, timers and requests active.
    set_visibility = """hidden => {
        Object.defineProperty(document, 'hidden', {configurable: true, value: hidden});
        Object.defineProperty(document, 'visibilityState', {
            configurable: true, value: hidden ? 'hidden' : 'visible'
        });
        document.dispatchEvent(new Event('visibilitychange'));
    }"""
    page.evaluate(set_visibility, True)
    room.clock.now_ms += 30_000

    pending: list[Route] = []
    page.route(room.league_url, lambda route: pending.append(route))
    with page.expect_request(lambda req: req.url == room.league_url and req.method == "GET"):
        page.evaluate(set_visibility, False)
    # Let multiple polling intervals run while the return-to-tab reload is blocked.
    page.clock.run_for(1500)
    assert len(pending) == 1
    assert room.saved()["phase"] == "steal_ready"
    assert room.saved()["deadline_ms"] is None
    pending[0].continue_()
    expect(room.control("start-steal")).to_be_visible()
    with page.expect_response(room.match_url + "/display"):
        room.control("start-steal").click()
    expect(room.control("replace")).to_be_visible()
    expect(room.answer("A")).to_be_enabled()
    assert room.saved()["deadline_ms"] == room.clock.now_ms + 15_000


def test_trailing_pass_click_cannot_consume_the_stealing_teams_attempt(room: MatchRoom) -> None:
    page = room.page
    room.control("show").click()
    room.control("pass").click()
    expect(page.get_by_text("Steal", exact=True)).to_be_visible()
    expect(room.control("replace")).to_be_visible()
    expect(room.answer("B")).to_be_enabled()
    live = room.saved()
    # The browser delivers the trailing click on the re-rendered Pass button.
    # Pointerdown captures its new revision, so a stale-token guard alone cannot help.
    second_pass = room.control("pass")
    second_pass.dispatch_event("pointerdown")
    with page.expect_response(lambda r: r.url == room.match_url and r.request.method == "GET"):
        second_pass.dispatch_event("click", {"detail": 2})
    assert room.saved()["revision"] == live["revision"]
    assert room.saved()["phase"] == "steal_live"
    room.answer("B").click()
    expect(room.control("next")).to_be_visible()


def test_studio_scores_above_prompt_and_countdown_bell_can_be_muted(room: MatchRoom) -> None:
    page = room.page
    # Count playback requests at the browser media boundary. The test stays silent.
    page.evaluate("""() => {
        window.bellBeats = 0;
        HTMLMediaElement.prototype.play = function () {
            if (this.id === 'countdown-bell') window.bellBeats++;
            return Promise.resolve();
        };
    }""")
    room.control("show").click()
    expect(room.control("replace")).to_be_visible()
    stage = page.locator(".studio-stage")
    scoreboard = stage.locator(".score")
    expect(scoreboard).to_be_visible()
    expect(scoreboard).to_contain_text("Lions")
    expect(scoreboard).to_contain_text("Owls")
    score_box = scoreboard.bounding_box()
    prompt_box = stage.locator(".question").bounding_box()
    assert score_box and prompt_box and score_box["y"] + score_box["height"] <= prompt_box["y"]
    expect(stage.locator("button[data-choice]")).to_have_count(4)
    for letter in "ABCD":
        expect(room.answer(letter)).to_be_visible()

    sound = page.locator("#sound-toggle")
    expect(sound).to_have_attribute("aria-pressed", "true")
    for muted in (False, True):
        if muted:
            sound.click()
            expect(sound).to_have_attribute("aria-pressed", "false")
            room.answer("B").click()
            with page.expect_response(room.match_url + "/display"):
                room.control("next").click()
            expect(page.get_by_text("Question 2 of 4", exact=True)).to_be_visible()
            expect(room.control("replace")).to_be_visible()
        deadline = room.saved()["deadline_ms"]
        for remaining in (4, 3, 2, 1):
            room.clock.now_ms = deadline - remaining * 1_000
            expect(page.get_by_role("timer")).to_have_text(f"{remaining} s")
            expected_beats = 3 if muted else 4 - remaining
            assert page.evaluate("window.bellBeats") == expected_beats

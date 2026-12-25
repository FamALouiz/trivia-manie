import sqlite3
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

from .match import MatchView, act, status
from .questions import read_question_file


def epoch_ms() -> int:
    return time.time_ns() // 1_000_000


@dataclass(frozen=True)
class HostInput:
    line: str | None
    received_ms: int


def _screen(view: MatchView) -> str:
    names = {team.id: team.name for team in view.teams}
    lines = [
        " | ".join(f"{team.name} {team.score}" for team in view.teams),
        f"Question {view.slot}/{view.total_slots}  |  Opener: {names[view.opener_id]}",
    ]
    if view.active_team_id:
        turn = "Steal" if view.phase == "steal_live" else "Opening attempt"
        lines.append(f"{turn}: {names[view.active_team_id]}")
    if view.prompt is not None:
        lines.append(view.prompt)
        for letter, text in zip("ABCD", view.choices, strict=True):
            marker = " [incorrect]" if letter in view.disabled_choices else ""
            lines.append(f"  {letter}. {text}{marker}")
    if view.correct_choice:
        lines.append(f"Correct answer: {view.correct_choice}")
        lines.append(
            f"Point: {names[view.awarded_team_id]}" if view.awarded_team_id else "No point."
        )
    if view.phase == "review" and view.next_opener_id:
        lines.append(f"Next opener: {names[view.next_opener_id]}")
    if view.phase == "confirmed":
        lines.append(
            "League complete." if view.league_status == "complete" else "Result confirmed."
        )
        lines.extend(
            f"{row.rank}. {row.name} — {row.league_points} league points" for row in view.standings
        )
    if view.allowed_actions:
        examples = {"answer": "A/B/C/D", "replace": "replace <file>"}
        commands = "  |  ".join(
            f"{view.revision} {examples.get(action, action)}" for action in view.allowed_actions
        )
        lines.append(f"Controls: {commands}  |  quit")
    return "\n".join(lines)


def _submit(
    db: sqlite3.Connection, view: MatchView, line: str, received_ms: int, clock: Callable[[], int]
) -> MatchView:
    token, _, remainder = line.strip().partition(" ")
    if not token.isdecimal() or not remainder:
        raise ValueError(
            f"Enter a command with its screen number, for example: {view.revision} {view.allowed_actions[0]}"
        )
    revision = int(token)
    if revision != view.revision:
        raise ValueError(f"That screen has closed. Use screen {view.revision}.")
    command, _, argument = remainder.strip().partition(" ")
    action = command.lower()
    choice: str | None = None
    spare: object = None
    if action in ("a", "b", "c", "d") and not argument:
        choice, action = action.upper(), "answer"
    elif action == "answer":
        choice = argument.strip().upper()
    elif action == "replace" and argument.strip():
        spare = read_question_file(Path(argument.strip().strip('"')))
    elif argument:
        raise ValueError(f"Unexpected argument for {action}")
    return act(
        db,
        view.fixture_id,
        action,
        slot=view.slot,
        revision=revision,
        choice=choice,
        replacement=spare,
        now_ms=received_ms,
        display_clock=clock,
    )


def run_host(
    db: sqlite3.Connection,
    fixture_id: int,
    *,
    wait_input: Callable[[float], HostInput | None],
    clock: Callable[[], int] = epoch_ms,
    write: Callable[[str], None] = print,
) -> None:
    """Run the visible host; startup reconciliation keeps an undisplayed steal pending."""
    view = status(db, fixture_id, now_ms=clock())
    write(_screen(view))
    last_countdown: tuple[int, int] | None = None
    while view.phase != "confirmed":
        remaining = max(0, view.deadline_ms - clock()) if view.deadline_ms is not None else None
        if remaining is not None:
            seconds = (remaining + 999) // 1000
            if (view.revision, seconds) != last_countdown:
                write(f"{seconds}s remaining")
                last_countdown = (view.revision, seconds)
        wait_seconds = min(remaining / 1000, 1.0) if remaining is not None else 1.0
        event = wait_input(wait_seconds)
        previous = view
        if event is None:
            view = status(db, fixture_id, now_ms=clock())
        else:
            if event.line is None or event.line.strip().casefold() == "quit":
                return
            try:
                view = _submit(db, view, event.line, event.received_ms, clock)
            except (ValueError, OSError) as exc:
                write(str(exc))
                view = status(db, fixture_id, now_ms=clock())
        if (
            previous.phase == "opening_live"
            and view.phase == "steal_ready"
            and view.slot == previous.slot
            and view.revision == previous.revision + 1
        ):
            view = act(
                db,
                fixture_id,
                "start-steal",
                slot=view.slot,
                revision=view.revision,
                now_ms=clock(),
                display_clock=clock,
            )
        if view.revision != previous.revision:
            write(_screen(view))

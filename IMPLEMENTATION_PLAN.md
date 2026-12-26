# Trivia Manie implementation backlog

The first release is complete when one operator can run a league from registration to final standings through the Python command-line host and resume an interrupted match from SQLite. The rules and worked examples live in the [game specification](GAME_SPEC.md). The shared-screen interface has its own follow-up task.

## Dispatch order

Assign one agent per available task. A task can start as soon as its **direct dependencies** are integrated. The wave is the earliest possible start with enough agents. A slow task in a different branch does not hold up the next wave.

| ID | Deliverable | Direct dependencies | Wave |
| --- | --- | --- | ---: |
| T00 | Reproducible Python environment and automated checks | None | 1 |
| T01 | Create a league, set its rules, and register teams | T00 | 2 |
| T02 | Check a supplier’s question file before a match | T00 | 2 |
| T03 | List round-robin fixtures and their opening teams | T01 | 3 |
| T04 | View the league standings | T03 | 4 |
| T05 | Start a fixture with a validated, saved question set | T02, T03 | 4 |
| T06 | Display, answer, and advance opening questions | T05 | 5 |
| T07 | Play a steal after a wrong answer, pass, or timeout | T06 | 6 |
| T08 | Confirm a result and complete a league | T04, T06 | 6 |
| T09 | Void and replace the current question | T07 | 7 |
| T10 | Run the live host clock and resume interrupted play | T07 | 7 |
| T11 | Verify a complete league through the installed CLI | T08, T09, T10 | 8 |
| T12 | Play on the shared screen (follow-up release) | T11 | 9 |

Two agents can begin T01 and T02 immediately after setup. Once fixtures exist, the standings agent can work from persisted example scores while the kickoff agent builds T05. Likewise, T08 can confirm a match played entirely with correct opening answers while T07 adds steals. T09 owns the correction action and T10 owns the host input loop, so they can proceed together.

## Working agreements

- Each feature owner ships the operator action, the Python behavior, the SQLite changes it needs, and a test at the stated entry point. Keep the command-line layer thin so T12 can call the same engine. The suggested command names below identify actions.
- T00 supplies the package and CLI entry point. T01 establishes the database initializer and transaction pattern. Add feature commands and schema changes alongside the feature that owns them. Keep shared registration edits small. Test every schema addition both on a fresh database and on a database produced by its predecessor.
- T03 supplies stable fixture and team IDs, the designated starter, and the fixture status. T04 owns the confirmed-score storage and standings query. T05 owns the active match and question snapshots. A confirmed score identifies its fixture and the match points of each of its two teams. T08 writes that record in its confirmation transaction.
- T06 supplies the common match-action boundary. Each action received from the host carries the fixture, slot, displayed phase revision, and host-recorded input time. The engine validates and commits the transition, then returns the public view with phase, revision, allowed actions, score, and deadline where applicable. T07–T10 extend or call this boundary. Render from the public view so unrevealed answers stay inside the engine.
- Use a temporary on-disk database for persistence tests and an injected clock for deadline tests. A downstream agent can seed public contract data in tests while an independent feature is under construction. T11 exercises the integrated path using operator commands.

## Task cards

### T00 — Reproducible Python environment and automated checks

**Build.** Target Python 3.12 and verify setup on Windows PowerShell. Use uv with a project-local virtual environment, a committed lockfile, a typed package under `trivia_manie/`, and an installed `trivia-manie` command. Configure Ruff linting and formatting, strict mypy checks, and pytest. Use Python’s built-in `sqlite3`. Document bootstrap and check commands, ignore local environments, caches, and match databases, and make the same checks runnable in CI.

**Acceptance.** From a clean checkout, `uv sync --locked` succeeds and `uv run trivia-manie --help` works. Run `uv run ruff check .`, `uv run ruff format --check .`, `uv run mypy trivia_manie tests --exclude browser_tests`, and `uv run pytest`. Smoke tests exercise the installed entry point and open, write, close, and reopen a temporary SQLite database. This task hands off a working environment for T01 and T02.

### T01 — Create and configure a league

**Build.** Give the operator commands to create a league, edit its three settings, add, rename, and remove teams during setup, and inspect the saved roster and rules. Persist registration order and stable team IDs. Expose the distinction between editable and locked setup for T05.

**Acceptance.** Reopen the database and recover the same league, IDs, roster order, and settings. Defaults are 10 questions per team, 30 opening seconds, and 15 steal seconds. Reject nonpositive or fractional settings, blank names, and team names duplicated after trimming and case folding. A draft can contain one team while registration is underway. Renaming a team preserves its ID.

### T02 — Check a supplied question set

**Build.** Provide a read-only CLI preflight such as `questions check <file> --per-team 2` and a typed loader that T05 can call directly. Validate the ordered JSON list and every item against the [supplier contract](GAME_SPEC.md#question-supplier-contract). Return the validated snapshots in order. Report the failing item or field without printing the answer key. Expose single-question validation for T09.

**Acceptance.** A four-question set passes for two questions per team. Tests reject unreadable or malformed input, the wrong count or type, blank fields, repeated IDs, invalid answer letters, and choices duplicated after normalization. Choice order and answer mapping survive loading. This check needs no league database. T05 checks league-specific usage at kickoff.

### T03 — List fixtures with balanced starters

**Build.** Show all pairings and their assigned starters from the saved roster. Refresh draft fixtures when the roster changes. Persist fixture identity and starter so the operator can later select any fixture by ID. One team yields an empty draft schedule.

**Acceptance.** Four teams yield six distinct fixtures and each team starts once or twice. Five teams yield ten and each starts twice. Every unordered pairing occurs once, including in a two-team league. Reopening or listing fixtures in a different order preserves assignments and IDs for the same roster. A roster edit updates the draft schedule.

### T04 — View standings from confirmed scores

**Build.** Add a standings command backed by registered teams and a SQLite record keyed uniquely by confirmed fixture. Include played, wins, draws, losses, points for and against, difference, league points, and rank. Derive the table from confirmed results so a restart or reread cannot add points.

**Acceptance.** Before play, every registered team appears at zero. Seed confirmed scores for the specification’s [ranking example](GAME_SPEC.md#acceptance-scenarios) and run the real standings command. A, C, B finish in that order. Cover a 0–0 draw, tied first place followed by rank 3, alphabetical display within a tie, and an unconfirmed fixture contributing nothing. Hand T08 the confirmed-score write contract and standings query.

### T05 — Start a fixture atomically

**Build.** Let the operator select an unplayed fixture and supply its question file. In one transaction check the roster, active fixture, configuration, full question set, and league usage. Snapshot the questions, place slot 1 in **Ready**, and lock setup at the first successful kickoff. The public view gives the opener and slot count with the prompt still hidden.

**Acceptance.** A failed first kickoff leaves setup editable and creates no active match. One team cannot start. A valid start locks the roster and settings, saves the supplied order, and survives both reopening and editing the supplier file. Two hosts racing to start fixtures in one league produce one active fixture. Attempting to start another points the operator to the active one. A seen ID is rejected in that league and accepted in a fresh league. Displaying the question in T06 is the event that spends the ID.

### T06 — Play opening questions through final review

**Build.** Implement **Show question**, **Answer**, **Next question**, and status through the CLI and engine. This slice must support a fixture where every opener answers correctly. Display starts the persisted opening deadline and marks the ID seen. Save slot awards, expose the correct answer during review, alternate openers by slot, and end in provisional final review. Establish the display revision, injected clock, and atomic conditional update used by later slices. Route opening misses and expired opening inputs to **Steal ready** for T07.

**Acceptance.** With one question per team, two correct opening answers produce a provisional 1–1. A four-slot fixture opens A, B, A, B. An undisplayed prompt, future question, or live answer key never appears in the public view. A duplicate answer cannot earn a second point. A duplicate **Next question** cannot skip a slot. The next opener’s clock starts when its prompt is displayed, and review has no deadline.

### T07 — Play steals, passes, and missed questions

**Build.** Finish wrong-answer and pass handling and implement **Steal ready → Steal live → Review**. The host displays the pending steal automatically during continuous play and gives it its full configured duration. Share the deadline check between input and timeout events. Support an explicit **Start steal** for recovery. T10 will drive these events while input is idle and after a process restart.

**Acceptance.** Reproduce the [four-slot worked match](GAME_SPEC.md#worked-match), including B stealing and immediately opening the next slot. Run each opening trigger (wrong, pass, timeout) and each steal outcome (correct, wrong, pass, timeout). Only a wrong opening choice is disabled. A closed slot awards at most one point. Play all scheduled slots even if a team has already secured the win. With a deadline of 130, an input at 129.999 qualifies and one at 130 times out. A stale opening input never answers the steal. A timeout racing an answer settles the attempt once.

### T08 — Confirm a result and finish the season

**Build.** Add **Confirm result** to final review. Commit the official scores and terminal fixture status together, release the active fixture, return updated standings, and show season completion when every pairing has a confirmed result. Repeated confirmation returns the recorded outcome.

**Acceptance.** Finish a fixture with correct opening answers through T06 and confirm the draw for one league point each. Seed final-review states for a win and a 0–0 draw and confirm both through the same command. Verify 3/0 and 1/1 respectively. Standings change only on confirmation. An early confirmation is rejected. Two hosts confirming the same fixture produce one recorded result. Interrupt the transaction, reopen the database, and verify a whole provisional or whole confirmed result. A confirmed fixture stays closed. An unplayed fixture is selectable, and confirming the last pairing finishes the league.

### T09 — Correct a question with a spare

**Build.** Add **Void and replace** from opening live, steal ready, steal live, and review, including final review. Use T02’s validator and check league usage and queued IDs. In one transaction reverse any slot award, retain the old ID as seen, snapshot the spare, and return the same slot and opener to **Ready**.

**Acceptance.** Replace after a successful steal and observe the score roll back. The fresh question starts on display with both teams entitled to their usual attempts. Replacing twice still consumes one slot. Reject a queued, previously seen, missing, or invalid spare while preserving the original state and deadline, subject to normal expiry. Locked slots and confirmed fixtures cannot be corrected. Interrupt a replacement and reopen to verify that the award, pending question, and usage history agree. T11 verifies the replacement/confirmation race with both commands available.

### T10 — Run the active host and recover after interruption

**Build.** Keep the interactive CLI responsive on Windows while waiting for input and deliver deadlines when nobody types. Bind activations to the view that received them. Use the same time reconciliation on startup, status, and before handling input. Resume the active fixture from SQLite, render its public view, and distinguish a steal already displayed from a pending steal. Guard against duplicate activations during a view change.

**Acceptance.** Drive the host input loop with a fake clock and no operator input. The opening clock expires and the visible steal starts. Reopen 12 seconds into a 30-second opening and show 18 seconds left. An opening that expired while closed offers **Start steal** with the full allotment on display. A steal already displayed and expired while closed reopens in scoreless review. Ready and review stay untimed. A delayed callback, repeated activation, or stale input from a second host cannot settle a new attempt.

### T11 — Verify the installed game end to end

**Build.** Add an operator-level acceptance run using the installed CLI, a temporary database, small supplied question files, and controlled time. Include a short PowerShell walkthrough for running a real league. Each feature owner keeps the focused tests from their card.

**Acceptance.** Register three teams, choose fixtures out of list order, play through a steal and a timeout, restart during play, replace a scored question, and confirm the fixtures through season completion. Include a draw and verify the resulting standings from a fresh process. Try a previously displayed ID at the next kickoff and recover with a valid set. Race final confirmation against replacement and verify one coherent result. Check the [specification’s acceptance scenarios](GAME_SPEC.md#acceptance-scenarios) against the integrated suite. Run the T00 checks and the documented Windows walkthrough from clean setup. This completes the engine and CLI release.

### T12 — Follow-up release for the shared screen

**Build.** Connect the same commands and public view to the operator’s single display. Cover setup, fixture selection, the opening prompt, automatic steal, countdown, review, replacement, confirmation, standings, and resume. Make the active team, remaining time, and A–D choices readable across the room.

**Acceptance.** Two teams can play the worked match on one device using on-screen controls. Verify the deadline starts when the prompt or steal appears, stale or trailing double-clicks never act on the next phase, answer reveals occur at review, and refresh recovers both pending and displayed steals correctly. League and match results match those produced by the CLI.

Question authoring, category and difficulty selection, open-answer judging, and match tiebreakers remain future product decisions under the [agreed scope](GAME_SPEC.md#what-we-are-building).

# Trivia Manie agent drafts

These are the proposals shared before each implementation slice. The [backlog](IMPLEMENTATION_PLAN.md) defines their dependencies and acceptance tests.

| Slice | Planned commit | Approach, design decisions, and verification |
| --- | --- | --- |
| T00 | `build: bootstrap typed Python CLI and quality checks` | Package a Python 3.12 CLI with uv. Use argparse and an explicit typed command registry. Verify the installed executable and a SQLite write/close/reopen round-trip under Ruff, strict mypy, and pytest. |
| T01 | `feat: persist league setup and team registration` | Model leagues, rules, and teams as immutable records. Write through parameterized SQL in short transactions, enable foreign keys, and store normalized team names for uniqueness. Reopen a temporary database to test stable IDs, ordering, and rollback. |
| T02 | `feat: validate supplied question sets` | Parse incoming JSON into frozen question records. Reuse a single-item validator for batch loading and spares. Test order, answer mapping, duplicate IDs and choices, malformed input, and field-level errors that keep the answer key private. |
| T03 | `feat: generate round-robin fixtures with balanced starters` | Use a circle schedule, typed fixture rows, and a database uniqueness constraint per pairing. Verify even and odd team counts, stable IDs on reopen, and additions and removals. |
| T04 | `feat: rank teams from confirmed fixture scores` | Derive immutable standings rows from saved results keyed by fixture. Test draws, zero-game teams, competition ranks, and the worked three-team ranking. |
| T05 | `feat: start fixtures with an atomic question snapshot` | Commit kickoff, the setup lock, ordered snapshots, and initial match state together. Keep league usage separate from undisplayed question IDs. Test concurrent starts, failed starts, and source-file changes. |
| T06 | `feat: play timed opening attempts and advance match slots` | Expose typed status and action calls over one transaction. Check the displayed revision against stored state, compare host timestamps against absolute deadlines, and project phase-appropriate data. Test duplicates, deadlines, turn order, and provisional review. |
| T07 | `feat: resolve steals, passes, and expired attempts` | Reuse the timed action boundary for passes, steals, and timeouts. Disable a wrong opening choice during the steal and reveal the answer at review. Test the worked match and competing input and expiry events. |
| T08 | `feat: confirm fixture scores and complete the season` | Derive official scores from slot awards and store one result per fixture. Finalize the league when its last fixture closes. Test concurrent confirmations, rollback, wins, and draws. |
| T09 | `feat: void a displayed question and replace it atomically` | Validate a spare before replacing the current slot snapshot. Clear its award, retain the old ID as spent, and return its opener to Ready. Test repeated corrections, unavailable spares, and interrupted writes. |
| T10 | `feat: run a timed, resumable interactive host` | Use one input reader, a deadline-aware queue, and revision-bound terminal commands. Inject a clock and input stream to test idle expiry, stale input, and pending or expired steals after reopening. |
| T11 | `test: verify a league end to end through the installed host` | Run an installed CLI season against a fresh database and verify standings from a fresh process. Race replacement and confirmation, and supply small question sets for a PowerShell walkthrough. |
| T12 HTTP | `feat: serve the shared-screen host on localhost` | Serve packaged static files and explicit JSON routes using the standard library. Reuse the domain commands, capture host time, and test the public view and HTTP behavior on a local ephemeral port. |
| T12 screen | `feat: add Matchday shared-screen league host` | Adapt the Matchday design into responsive HTML, CSS, and JavaScript. Bind operator controls to the rendered revision, keep game rules in Python, and verify setup, play, recovery, and standings through the browser. |

## Review follow-up

| Planned commit | Approach and verification |
| --- | --- |
| `fix: preserve voided questions and harden CLI recovery` | Preserve each voided question, its fixture, slot, and reversed award in the correction transaction. Check populated database upgrades and rollback. Capture terminal input on receipt and handle SQLite operational errors at the CLI boundary. |
| `fix: start shared-screen clocks on visible presentation` | Prepare the requested prompt, bind it to a persisted revision, and start its clock after the visible browser acknowledges that revision. Exercise delayed and duplicate acknowledgements, reopening before display, and pending steals behind a modal. |
| `test: exercise match presentation and recovery in Chromium` | Drive setup, a scored match, a double-click, a delayed display response, and an interrupted standings request through a real browser. Put Playwright in an optional dependency group and run its suite separately in CI. |
| `feat: present matches on the Christmas Studio stage` | Apply the selected Studio B design from the workspace. Place both scores above the question, use the supplied stage and bell assets, and tie reduced-motion-aware cues and muteable bells to the host deadline. |
| `test: verify shared-screen scoreboard and countdown bell` | Inspect scoreboard and answer placement in Chromium, observe bell playback with a silent test double, and verify that muting and repeated clock updates do not replay a beat. |

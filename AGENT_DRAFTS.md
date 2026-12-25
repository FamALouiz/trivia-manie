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

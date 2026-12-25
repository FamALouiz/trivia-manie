# Trivia Manie

## What we are building

Trivia Manie is a local, single-screen trivia league. Two teams play at a time. Everyone sees the question and the same four choices on the big screen. Teams call out A, B, C, or D. One operator clicks the answer or passes for the team whose turn it is.

The first implementation deliverable is a **Python game engine with local SQLite persistence** and a thin command-line entry point that can run a league from registration through final standings. The future shared-screen interface will use the same commands and public game view. The operator’s actions, timing, and screen behavior below are the contract for both. Question authors supply the content separately. Open-answer judging, categories, difficulty selection, and match tiebreakers are future work.

## Match rules at a glance

| League setting | Default | Meaning |
| --- | ---: | --- |
| Questions per team | 10 | Number of distinct question slots each team opens |
| Opening time | 30 seconds | Full time available to the opening team once the question appears |
| Steal time | 15 seconds | Fresh time available to the other team once its steal appears |

All three settings accept positive whole numbers. Set them in league setup. The first successfully started fixture locks the settings and roster for the season.

Each match has twice as many slots as the questions-per-team setting. The designated starter opens the odd slots and the opponent opens the even slots. The opener owns its slot through a steal or replacement. For example, when B steals A’s first question, B gains one match point, A uses its first slot, and B still opens slot 2.

Each team gets one attempt when entitled to answer. A correct answer, including a steal, earns **one match point** and closes the question. A wrong opening answer, pass, or timeout offers a steal. A wrong steal, pass, or timeout closes the question with zero points. Play every scheduled slot, including when a team has already secured the win.

## What the operator and teams see

| Moment | Shared screen | How play continues |
| --- | --- | --- |
| Before the first question or a replacement | Fixture, score, slot number out of total, and opening team. The prompt stays hidden. | The operator selects **Show question**. |
| Opening attempt | Full prompt, A–D in supplied order, active team, countdown, score, and **Pass**. | The opening clock starts as the question appears. The operator’s first valid choice or pass settles the attempt. |
| Steal | Same prompt and choice order, stealing team, fresh countdown, and **Pass**. If the opener chose incorrectly, mark and disable that choice. A pass or timeout leaves all four available. | On an uninterrupted screen the steal starts automatically. Its duration is independent of the opener’s unused time. |
| Question closed | Correct choice, who scored or that neither team scored, updated match score, and next opener if one remains. | This is the untimed break. **Next question** immediately shows the following prompt and starts its clock. **Void and replace** is available for a correction. |
| Last question closed | Correct choice, outcome, and provisional final score. | Offer **Confirm result** and **Void and replace**. Confirmation makes the score official. |

An answer counts when the operator activates a choice. A spoken answer by itself has no timestamp in the game. Keep the correct choice out of the public view until the question closes. The operator may take an untimed break before showing a question or while reviewing a closed question.

## Match transitions and timekeeping

These are observable states. An implementation can choose its own type and method names.

| Current state | Event | Result |
| --- | --- | --- |
| Fixture unplayed | Start a valid fixture with its question set | Save the set and enter **Ready** for slot 1. |
| Ready | Show question | Mark the question as seen, enter **Opening live**, and set its deadline. |
| Opening live | Correct choice | Enter **Review** with one point for the opener. |
| Opening live | Wrong choice, pass, or deadline | Enter **Steal ready**. Preserve the opener’s choice, if any. |
| Steal ready | Steal displayed | Enter **Steal live** and set a new deadline. The visible host does this automatically during continuous play. |
| Steal live | Correct choice | Enter **Review** with one point for the stealing team. |
| Steal live | Wrong choice, pass, or deadline | Enter **Review** with zero points for the slot. |
| Review | Next question, with slots remaining | Lock the reviewed slot. Show the next question to its designated opener and enter **Opening live**. |
| Opening live, Steal ready, Steal live, or Review | Successful void and replace | Reverse the current slot’s award, if any. Enter **Ready** with a fresh question in the same slot. |
| Review of final slot | Confirm result | Finalize the fixture once. Show the result and updated league standings. |

**Deadline rule.** Use a controllable host clock. A choice or pass qualifies only if the host records the input strictly before the active deadline. The deadline itself belongs to the timeout. A displayed countdown is informational. A delayed timer callback cannot extend an attempt. A stale input aimed at a timed-out opening attempt can never answer the steal.

**Interrupted display.** Persist the current phase and absolute deadline. On resume, an already-displayed live attempt has only its remaining time. If the opening deadline passed while the screen was closed, show **Start steal**. Start B’s full timer when the operator displays the pending steal. Use the same rule if the opener’s miss was saved but the steal had yet to appear. If an already-displayed steal expired, go straight to review with zero points. Returning to a ready or review screen leaves it untimed.

**Input handling.** Bind each activation to the fixture, slot, and phase revision it was rendered for. A timeout and a simultaneous answer can settle an attempt only once. Suppress the trailing activation of a double-click across screen transitions, including on a reused answer button or **Next question**. A disabled choice, stale command, or unsupported action leaves the score and current attempt intact. Resolve any independently due timeout as usual.

## Question supplier contract

For a setting of Q questions per team, supply an ordered list of exactly 2 × Q questions. For a setting of ten, the list contains twenty questions. Each item has this shape.

```json
{
  "id": "sample-001",
  "type": "multiple_choice",
  "prompt": "Which number is even?",
  "choices": ["3", "5", "8", "9"],
  "correct_choice": "C"
}
```

IDs are stable across the supplier’s sets. A question has a nonblank ID and prompt, exactly four nonblank, distinct choice texts, and one correct letter A–D. Compare choice texts after trimming whitespace and ignoring case. Preserve display order. The supplier decides question order and which questions make a fair set.

Validate the entire set before starting the fixture. Reject an incorrect count, malformed question, repeated ID, or ID already shown in this league. Identify the problem so the operator can supply a corrected set. A failed start leaves the fixture available. Save a snapshot of the accepted questions, choices, and keys so supplier changes cannot affect an ongoing match.

Everyone can watch earlier fixtures, so **each question ID may appear only once per league**. This includes a question that was shown and later voided. A new league has its own usage history. A four-team league with the default settings plays six fixtures and uses 120 distinct questions before replacements. Validate each fixture at kickoff so the bank can be supplied in batches.

### Correcting an operator mistake

The operator may void the current question from its first display through its review, up to the moment the next question appears or the result is confirmed. A replacement needs a valid question with an ID that is both unseen in the league and separate from any queued question in the match. The host can supply a spare when the correction is needed.

Validate the spare first. If it is unavailable or invalid, explain why and preserve the original question, award, and any running deadline. On success, mark the old question void, reverse its point if one was awarded, and put the replacement in the same slot with the same opener. Show it only when the host is ready. Both teams receive their usual attempt rights on the replacement. Previously locked slots stay settled. Multiple voids in the same slot still produce only one slot result.

## League, fixtures, and standings

- Register at least two teams. Give each a stable ID and a nonblank display name unique within its league after trimming and case-insensitive comparison. The organizer can edit the roster and settings while the league is in setup. Regenerate draft pairings when the roster changes.
- Generate one fixture for each unordered pair of teams. For `n` teams, the fixture count is `n × (n − 1) / 2`. Assign the opening team when generating the fixtures. Across the season, each team’s number of first starts and second starts must differ by at most one. For a reproducible assignment, arrange teams in registration order on a circle of odd size, adding one dummy team if the count is even. Each team starts against the next half of the other positions clockwise. Drop every pairing involving the dummy.
- The operator can choose fixtures in any order. Keep one fixture in progress per league and resume it before starting another. An absent team’s unstarted fixture can wait. The league finishes when every fixture has a confirmed result.
- On confirmation, award **3 league points to the winner and 0 to the loser**, or **1 to each team for a draw**, including 0–0. Always distinguish match points earned by answering questions from league points earned by a result.
- Include all registered teams in the standings, starting at zero. Show played, wins, draws, losses, match points for, match points against, difference, and league points. Compute difference as total match points for minus total match points against.
- Rank by league points, then difference, then total match points for, all descending. Teams equal on all three share a rank, including first place. Use competition ranking (1, 1, 3) and team name for stable display within a tie. Only confirmed fixtures contribute.

## Implementation handoff

Keep match transitions and standings in Python independently of the presentation layer. The command-line host should be able to create and configure a league, register teams, list and start fixtures with supplied question sets, display a question or pending steal, answer, pass, inspect status, void and replace, confirm a result, resume, and view standings. Have the active host process deliver deadline events while waiting for input. On startup and before accepting an input, also reconcile the saved deadline. Inject time for deterministic tests.

SQLite is the source of truth on the host device. Persist the league, settings, teams, fixture assignments, question snapshots and usage, slot outcomes, and the active phase, revision, and deadline. Expose a public view that contains only the prompt, choices, outcomes, and actions appropriate to that phase. Keep future questions and answer keys private until their reveal.

Commit each accepted transition as one transaction before reporting success. This is especially important when replacing a question or confirming a result. Derive scores from each slot’s current award and standings from confirmed fixtures, or provide equivalent guarantees against double counting. Persist the fixture’s terminal status so replaying a confirmation returns the recorded outcome. Restarting the process, retrying an input, or opening the host twice must preserve a single authoritative match state.

## Worked match

The setting is two questions per team. A starts. Read the score as A–B.

| Slot | Opener | What happens | Score after review |
| ---: | --- | --- | --- |
| 1 | A | A picks a wrong choice. B steals correctly. | 0–1 |
| 2 | B | B answers its own question correctly. | 0–2 |
| 3 | A | A passes. B’s steal expires. The answer is revealed. | 0–2 |
| 4 | B | B runs out of time. A steals correctly. | 1–2 |

Each team opened exactly twice. On confirmation, B receives three league points and A receives zero. A records one match point for and two against. B records two for and one against.

## Acceptance scenarios

| Case | Expected observation |
| --- | --- |
| Invalid setup | One team, a duplicate team name, a zero or fractional timer, or an incomplete question set is rejected at its relevant boundary. A failed first kickoff leaves setup editable. |
| Fixture generation | With four teams there are six unique pairings and each team starts either once or twice. With five teams there are ten pairings and everyone starts twice. Playing fixtures out of order preserves the starters. |
| Opening answer | A correct opening choice adds one point, reveals the answer, and offers the next slot to the other team. No steal starts. |
| Steal visibility | A wrong opening choice is disabled during the steal. After a pass or timeout all four choices remain available. In every case the steal clock gets its full configured duration. Two passes close the question for zero points. |
| Exact deadline | Start the opener at second 100 with a 30-second limit. A valid choice at 129.999 counts. In a separate run, a click at 130.000 times out A, and the late choice never submits for B. |
| Restore | Reopen at second 112 in that opening attempt and show 18 seconds remaining. Reopen after 130 with the steal still undisplayed and offer a full 15 seconds on **Start steal**. If the steal was displayed at 130 before closing, reopening at 146 yields a scoreless review. |
| Correction | In slot 1 of the worked match, void after B’s steal. With a valid spare the score becomes 0–0, A opens slot 1 again, and the original ID is spent. With no spare the 0–1 review is preserved. A queued slot 2 question is ineligible as a spare. |
| Interruption and retries | Restart during replacement or final confirmation. Recovery exposes the complete previous or complete new state. Replaying a stale click or double-click cannot award a second point, answer for the other team, or skip a slot. |
| Confirmation | A pending 1–2 result adds nothing to standings. Confirm it twice and B has one game played, one win, and three league points. The completed fixture cannot be played again. |
| Draw | With one question per team, both opening teams answer correctly. The match ends 1–1 and confirmation gives each team one league point. Two scoreless slots yield a 0–0 draw with the same league awards. |
| Ranking | With three teams, confirmed fixtures A–B 4–1, B–C 3–1, and C–A 4–3 give everyone three league points. A ranks first on +2 difference. C and B both have −1, so C ranks second with five points for to B’s four. If all three fixtures instead end 1–1, all three teams share first. |
| Question reuse | A later fixture in the same league rejects any question ID seen in the worked match, even a voided ID. A separate league can accept those questions. |

The first delivery is complete when an operator can finish a league through the command-line host, resume an interrupted match from disk, and reproduce these outcomes with supplied question sets and a controlled clock.

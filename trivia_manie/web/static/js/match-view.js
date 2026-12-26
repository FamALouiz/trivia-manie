import { matchToken, teamName } from "./game-state.js";
import { button, esc, heading } from "./html.js";
import { fixtureBoard, standingsTable } from "./league-views.js";

const letters = ["A", "B", "C", "D"];
export const phases = {
  ready: "Ready to play",
  opening_live: "Opening attempt",
  steal_ready: "Steal ready",
  steal_live: "Steal",
  review: "Question review",
  confirmed: "Confirmed result",
  presenting_opening: "Opening attempt",
  presenting_steal: "Steal",
};

const control = (label, name, m, style = "") =>
  button(label, `data-match="${name}" data-token="${matchToken(m)}"`, style);

const actionLabels = {
  "start-steal": "Start steal",
  pass: "Pass",
  replace: "Void and replace",
  next: "Next question",
  confirm: "Confirm result",
};

function answerButtons(m, canAnswer) {
  return m.choices
    .map((text, i) => {
      const letter = letters[i],
        correct = m.correct_choice === letter,
        missed = m.disabled_choices.includes(letter);
      return `<button class="answer ${correct ? "correct" : missed ? "missed" : ""}" data-token="${matchToken(m)}" data-match="answer" data-choice="${letter}" ${!canAnswer || missed ? "disabled" : ""}>
      <b>${letter}</b><span>${esc(text)}${correct ? "<small>Correct answer</small>" : missed ? "<small>Opening choice · incorrect</small>" : ""}</span></button>`;
    })
    .join("");
}

function questionCard(league, m, presentation) {
  const count = `Question ${m.slot} of ${m.total_slots}`;
  if (m.phase === "ready") {
    return `<section class="studio-ready"><p class="kicker">${count}</p>
      <h2>${esc(teamName(league, m.opener_id))} <em>to open.</em></h2>
      ${control("Show question", "show", m, "gold")}</section>`;
  }

  const presenting = m.phase.startsWith("presenting_");
  const canAnswer =
    m.allowed_actions.includes("answer") ||
    (presenting && presentation?.painted && !presentation.submitted);
  const actor = m.active_team_id
    ? teamName(league, m.active_team_id)
    : m.phase === "steal_ready"
      ? teamName(league, m.teams.find((t) => t.id !== m.opener_id).id)
      : "";
  return `<section class="panel"><div class="line"><p class="kicker">${count}</p><strong>${phases[m.phase]}</strong></div>
    <div class="turn">${esc(actor)} ${m.deadline_ms || presenting ? '<span class="clock" id="clock" role="timer" aria-label="Time remaining"></span>' : ""}</div>
    ${m.prompt ? `<h2 class="question">${esc(m.prompt)}</h2><div class="answers">${answerButtons(m, canAnswer)}</div>` : ""}
    ${
      m.correct_choice
        ? `<p>${m.awarded_team_id ? `Point for <b>${esc(teamName(league, m.awarded_team_id))}</b>.` : "Neither team scored."}
    ${m.next_opener_id ? `Next opener: ${esc(teamName(league, m.next_opener_id))}.` : ""}</p>`
        : ""
    }
    <div class="actions">${presenting && canAnswer ? control("Pass", "pass", m) : ""}${m.allowed_actions
      .filter((a) => a !== "answer")
      .map((a) =>
        control(
          actionLabels[a],
          a,
          m,
          ["confirm", "next", "start-steal"].includes(a) ? "primary" : "",
        ),
      )
      .join("")}</div></section>`;
}

export function matchPage(bundle, m, presentation) {
  const { league } = bundle;
  const score = `<section class="score" aria-label="Scoreboard"><div class="scoreline">${m.teams.map((t) => `<strong>${esc(t.name)}<b>${t.score}</b></strong>`).join("<span>–</span>")}</div></section>`;
  const finalTable =
    m.phase === "confirmed"
      ? `<section class="panel"><h2>League standings</h2>${standingsTable(m.standings)}</section>`
      : "";
  return `<div class="studio-header">${heading(league.name, "Christmas Studio")}</div>
    <div class="studio-stage">${score}${questionCard(league, m, presentation)}</div>${finalTable}
    <p class="studio-rules">${league.rules.questions_per_team} questions per team · ${league.rules.opening_seconds}s opening · ${league.rules.steal_seconds}s steal</p>
    ${m.phase === "confirmed" ? fixtureBoard(bundle) : ""}`;
}

let reveal = null;

export function animatePresentation(main, m) {
  const stage = main.querySelector(".studio-stage");
  if (!stage || !m) return;
  if (m.phase.startsWith("presenting_") && reveal?.token !== matchToken(m)) {
    reveal = {
      token: matchToken(m),
      revision: m.revision,
      fixture: m.fixture_id,
      slot: m.slot,
      role: m.phase === "presenting_steal" ? "steal" : "opening",
      time: performance.now(),
    };
  }
  if (!reveal || reveal.fixture !== m.fixture_id || reveal.slot !== m.slot)
    return;
  const elapsed = performance.now() - reveal.time;
  if (
    elapsed < 260 &&
    (matchToken(m) === reveal.token ||
      (m.phase === reveal.role + "_live" && m.revision === reveal.revision + 1))
  ) {
    stage.dataset.enter = reveal.role;
    stage.style.setProperty("--animation-delay", `-${elapsed}ms`);
  }
}

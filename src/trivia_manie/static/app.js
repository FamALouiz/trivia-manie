const $ = (selector) => document.querySelector(selector);
const main = $("#main");
const dialog = $("#dialog");
const bell = $("#countdown-bell");
const soundToggle = $("#sound-toggle");
let reveal = null;
let beat = null;
let soundEnabled = true;
try {
  soundEnabled = localStorage.getItem("studio-sound") !== "off";
  beat = JSON.parse(sessionStorage.getItem("studio-last-beat"));
} catch {
  /* The host can run without browser storage. */
}
function showSoundSetting() {
  soundToggle.setAttribute("aria-pressed", String(soundEnabled));
  soundToggle.textContent = soundEnabled ? "Sound on" : "Sound off";
}
showSoundSetting();
soundToggle.addEventListener("click", () => {
  soundEnabled = !soundEnabled;
  showSoundSetting();
  if (!soundEnabled) bell.pause();
  try {
    localStorage.setItem("studio-sound", soundEnabled ? "on" : "off");
  } catch {
    /* Session-only setting. */
  }
});
const tabs = {
  match: "Match room",
  fixtures: "Fixtures",
  standings: "Standings",
  setup: "League setup",
};
const letters = ["A", "B", "C", "D"];
const phases = {
  ready: "Ready to play",
  opening_live: "Opening attempt",
  steal_ready: "Steal ready",
  steal_live: "Steal",
  review: "Question review",
  confirmed: "Confirmed result",
  presenting_opening: "Opening attempt",
  presenting_steal: "Steal",
};
const hash = new URLSearchParams(location.hash.slice(1));
const state = {
  leagues: [],
  bundle: null,
  match: null,
  page: "leagues",
  fixtureId: null,
  generation: 0,
  busy: false,
  polling: false,
  loading: false,
  presentation: null,
  refreshFixturesAfter: null,
  clockOffset: 0,
  dialogAction: null,
  continuity: 0,
};
const esc = (value) =>
  String(value).replace(
    /[&<>"']/g,
    (c) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        c
      ],
  );
const button = (label, attrs, style = "") =>
  `<button class="button ${style}" ${attrs}>${label}</button>`;
const action = (label, name, extra = "", style = "") =>
  button(label, `data-do="${name}" ${extra}`, style);
const token = (m) => `${m.fixture_id}:${m.slot}:${m.revision}`;
const control = (label, name, m, style = "") =>
  button(label, `data-match="${name}" data-token="${token(m)}"`, style);
const league = () => state.bundle.league;
const teamName = (id) =>
  league().teams.find((t) => t.id === id)?.name ?? "Team";
const activeFixture = () =>
  state.bundle.fixtures.find((f) => f.status === "active");

// Keep a correction blocking automatic steals through the dialog's close event.
// The server may have settled the opener before the browser's next poll.
const roomCanSeeQuestion = () =>
  !document.hidden && !dialog.open && state.dialogAction?.kind !== "replace";

async function api(path, body) {
  const options =
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify(body),
        };
  const response = await fetch("/api/" + path, {
    ...options,
    cache: "no-store",
  });
  const payload = await response.json();
  if (!response.ok)
    throw new Error(payload.error || `Request failed (${response.status})`);
  return payload;
}

function showError(message) {
  const box = dialog.open ? $("#dialog-error") : $("#error");
  box.textContent = message;
  box.hidden = !message;
}
function setMatch(m) {
  if (state.match && token(state.match) !== token(m)) bell.pause();
  state.match = m;
  state.fixtureId = m.fixture_id;
  state.clockOffset = m.server_time_ms - Date.now();
}
function remember() {
  const params = new URLSearchParams({ page: state.page });
  if (state.bundle) params.set("league", league().id);
  if (state.fixtureId) params.set("fixture", state.fixtureId);
  history.replaceState(null, "", "#" + params);
}
function heading(name, title) {
  return `<p class="kicker">${esc(name)}</p><h1>${esc(title)}</h1>`;
}
function leagueHome() {
  const rows = state.leagues
    .map(
      (
        l,
      ) => `<li class="row"><div><b>${esc(l.name)}</b><small>${l.teams.length} teams · ${esc(l.status)}</small></div>
    ${action("Open", "league", `data-id="${l.id}"`)}</li>`,
    )
    .join("");
  return (
    heading("Trivia Manie", "Leagues") +
    `<div class="grid"><section class="poster"><p class="kicker">League setup</p>
    <h2 class="versus">Start a league</h2><p>Register teams and choose your match rules.</p>
    ${action("New league", "new-league", "", "gold")}</section><aside class="board"><h2>Your leagues</h2>
    ${rows ? `<ul class="rows">${rows}</ul>` : '<p class="muted">Your first league will appear here.</p>'}</aside></div>`
  );
}
function fixtureBoard() {
  const fixtures = state.bundle.fixtures;
  const current = activeFixture();
  const rows = fixtures
    .map((f) => {
      const live = f.status === "active",
        complete = f.status === "confirmed";
      const command = live || complete ? "resume" : "kickoff";
      return `<li class="row ${live ? "live" : ""}"><div><b>${esc(teamName(f.team_a_id))} vs ${esc(teamName(f.team_b_id))}</b>
        <small>${live ? "In progress" : complete ? "Final" : "Opens: " + esc(teamName(f.starter_id))}</small></div>
        ${action(
          live ? "Resume" : complete ? "Result" : "Start fixture",
          command,
          `data-id="${f.id}" ${!live && !complete && current ? "disabled" : ""}`,
        )}</li>`;
    })
    .join("");
  return `<aside class="board"><h2>Fixture board</h2><p class="muted">${fixtures.filter((f) => f.status === "confirmed").length} of ${fixtures.length} complete</p>
    ${rows ? `<ol class="rows">${rows}</ol>` : '<div class="row">Register two teams to create the first fixture.</div>'}</aside>`;
}
function poster(title, description, buttons) {
  return `<section class="poster"><p class="kicker">${esc(league().name)}</p><h2 class="versus">${title}</h2><p>${description}</p>${buttons}</section>`;
}
function fixturesPage() {
  const next =
    activeFixture() ||
    state.bundle.fixtures.find((f) => f.status === "unplayed");
  const hero = next
    ? poster(
        `${esc(teamName(next.team_a_id))}<br><i>vs</i> ${esc(teamName(next.team_b_id))}`,
        next.status === "active"
          ? "Match in progress"
          : `Opens: ${esc(teamName(next.starter_id))}`,
        action(
          next.status === "active" ? "Resume match" : "Start fixture",
          next.status === "active" ? "resume" : "kickoff",
          `data-id="${next.id}"`,
          "gold",
        ),
      )
    : poster(
        league().status === "complete" ? "League complete" : "Set up teams",
        league().status === "complete"
          ? "Every fixture has a confirmed result."
          : "Register the teams before the first fixture.",
        button(
          league().status === "complete" ? "Standings" : "League setup",
          `data-nav="${league().status === "complete" ? "standings" : "setup"}"`,
          "gold",
        ),
      );
  return (
    heading(league().name, tabs[state.page]) +
    `<div class="grid">${hero}${fixtureBoard()}</div>`
  );
}
function setupPage() {
  const l = league(),
    locked = l.status !== "setup";
  const fields = [
    ["questions_per_team", "Questions per team"],
    ["opening_seconds", "Opening time (seconds)"],
    ["steal_seconds", "Steal time (seconds)"],
  ];
  const rows = l.teams
    .map(
      (t) =>
        `<li class="row"><b>${esc(t.name)}</b>${
          locked
            ? ""
            : `<div>
    ${action("Rename", "rename", `data-id="${t.id}" aria-label="Rename ${esc(t.name)}"`)}
    ${action("Remove", "remove", `data-id="${t.id}" aria-label="Remove ${esc(t.name)}"`)}</div>`
        }</li>`,
    )
    .join("");
  return (
    heading(l.name, "League setup") +
    `<div class="setup"><section class="panel"><h2>Match rules</h2>
    <form id="rules-form">${fields.map(([key, label]) => `<label>${label}<input type="number" step="1" min="1" name="${key}" value="${l.rules[key]}" required ${locked ? "readonly" : ""}></label>`).join("")}
    ${locked ? '<p class="muted">Rules locked at first kickoff.</p>' : '<button class="button primary">Save rules</button>'}</form></section>
    <section class="panel"><h2>Teams</h2><ul class="rows">${rows}</ul>
    ${locked ? "" : '<form id="team-form"><label>Team name<input name="name" required autocomplete="off"></label><button class="button primary">Add team</button></form>'}
    ${l.teams.length >= 2 ? '<div class="actions"><button class="button" data-nav="fixtures">View fixtures →</button></div>' : ""}</section></div>`
  );
}
function standingsTable(rows) {
  const labels = [
    "Rank",
    "Team",
    "Played",
    "Wins",
    "Draws",
    "Losses",
    "For",
    "Against",
    "Diff.",
    "League points",
  ];
  return `<div class="scroll"><table aria-label="League standings"><thead><tr>${labels.map((l) => `<th scope="col">${l}</th>`).join("")}</tr></thead>
    <tbody>${rows.map((r) => `<tr><td>${r.rank}</td><th scope="row">${esc(r.name)}</th>${["played", "wins", "draws", "losses", "points_for", "points_against", "difference", "league_points"].map((k) => `<td>${r[k]}</td>`).join("")}</tr>`).join("")}</tbody></table></div>`;
}
function matchPage() {
  const m = state.match;
  if (!m) return fixturesPage();
  const score = `<section class="score" aria-label="Scoreboard"><div class="scoreline">${m.teams.map((t) => `<strong>${esc(t.name)}<b>${t.score}</b></strong>`).join("<span>–</span>")}</div></section>`;
  const count = `Question ${m.slot} of ${m.total_slots}`;
  let card;
  const presenting = m.phase.startsWith("presenting_");
  const canAnswer =
    m.allowed_actions.includes("answer") ||
    (presenting &&
      state.presentation?.painted &&
      !state.presentation.submitted);
  if (m.phase === "ready") {
    card = `<section class="studio-ready"><p class="kicker">${count}</p>
      <h2>${esc(teamName(m.opener_id))} <em>to open.</em></h2>
      ${control("Show question", "show", m, "gold")}</section>`;
  } else {
    const names = {
      "start-steal": "Start steal",
      pass: "Pass",
      replace: "Void and replace",
      next: "Next question",
      confirm: "Confirm result",
    };
    const answers = m.choices
      .map((text, i) => {
        const letter = letters[i],
          correct = m.correct_choice === letter,
          missed = m.disabled_choices.includes(letter);
        return `<button class="answer ${correct ? "correct" : missed ? "missed" : ""}" data-token="${token(m)}" data-match="answer" data-choice="${letter}" ${!canAnswer || missed ? "disabled" : ""}>
        <b>${letter}</b><span>${esc(text)}${correct ? "<small>Correct answer</small>" : missed ? "<small>Opening choice · incorrect</small>" : ""}</span></button>`;
      })
      .join("");
    const actor = m.active_team_id
      ? teamName(m.active_team_id)
      : m.phase === "steal_ready"
        ? teamName(m.teams.find((t) => t.id !== m.opener_id).id)
        : "";
    card = `<section class="panel"><div class="line"><p class="kicker">${count}</p><strong>${phases[m.phase]}</strong></div>
      <div class="turn">${esc(actor)} ${m.deadline_ms || presenting ? '<span class="clock" id="clock" role="timer" aria-label="Time remaining"></span>' : ""}</div>
      ${m.prompt ? `<h2 class="question">${esc(m.prompt)}</h2><div class="answers">${answers}</div>` : ""}
      ${
        m.correct_choice
          ? `<p>${m.awarded_team_id ? `Point for <b>${esc(teamName(m.awarded_team_id))}</b>.` : "Neither team scored."}
      ${m.next_opener_id ? `Next opener: ${esc(teamName(m.next_opener_id))}.` : ""}</p>`
          : ""
      }
      <div class="actions">${presenting && canAnswer ? control("Pass", "pass", m) : ""}${m.allowed_actions
        .filter((a) => a !== "answer")
        .map((a) =>
          control(
            names[a],
            a,
            m,
            ["confirm", "next", "start-steal"].includes(a) ? "primary" : "",
          ),
        )
        .join("")}</div></section>`;
  }
  const finalTable =
    m.phase === "confirmed"
      ? `<section class="panel"><h2>League standings</h2>${standingsTable(m.standings)}</section>`
      : "";
  return `<div class="studio-header">${heading(league().name, "Christmas Studio")}</div>
    <div class="studio-stage">${score}${card}</div>${finalTable}
    <p class="studio-rules">${league().rules.questions_per_team} questions per team · ${league().rules.opening_seconds}s opening · ${league().rules.steal_seconds}s steal</p>
    ${m.phase === "confirmed" ? fixtureBoard() : ""}`;
}
function render() {
  $("#nav").innerHTML = state.bundle
    ? Object.entries(tabs)
        .map(
          ([key, title]) =>
            `<button data-nav="${key}" ${state.page === key ? 'aria-current="page"' : ""}>${title}</button>`,
        )
        .join("")
    : "";
  if (!state.bundle || state.page === "leagues") main.innerHTML = leagueHome();
  else if (state.page === "setup") main.innerHTML = setupPage();
  else if (state.page === "fixtures") main.innerHTML = fixturesPage();
  else if (state.page === "standings")
    main.innerHTML =
      heading(league().name, "Standings") +
      `<section class="panel">${standingsTable(state.bundle.standings)}</section>`;
  else main.innerHTML = matchPage();
  animatePresentation();
  main.setAttribute("aria-busy", "false");
  updateClock();
}
function animatePresentation() {
  const stage = main.querySelector(".studio-stage");
  const m = state.match;
  if (!stage || !m) return;
  if (m.phase.startsWith("presenting_") && reveal?.token !== token(m)) {
    reveal = {
      token: token(m),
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
    (token(m) === reveal.token ||
      (m.phase === reveal.role + "_live" && m.revision === reveal.revision + 1))
  ) {
    stage.dataset.enter = reveal.role;
    stage.style.setProperty("--animation-delay", `-${elapsed}ms`);
  }
}
function playCountdownBeat(m, seconds) {
  if (
    document.hidden ||
    dialog.open ||
    state.loading ||
    state.page !== "match" ||
    seconds < 1 ||
    seconds > 3 ||
    !["opening_live", "steal_live"].includes(m.phase)
  )
    return;
  const key = `${token(m)}:${m.deadline_ms}`;
  if (beat?.key === key && beat.seconds <= seconds) return;
  beat = { key, seconds };
  try {
    sessionStorage.setItem("studio-last-beat", JSON.stringify(beat));
  } catch {
    /* Optional persistence. */
  }
  if (!soundEnabled) return;
  bell.currentTime = 0;
  bell.play().catch(() => {}); // The countdown stays visible when playback is blocked.
}
function updateClock() {
  const clock = $("#clock");
  if (
    clock &&
    state.presentation &&
    state.match?.phase.startsWith("presenting_")
  ) {
    const duration =
      state.match.phase === "presenting_steal"
        ? league().rules.steal_seconds
        : league().rules.opening_seconds;
    const elapsed = state.presentation.painted
      ? Math.floor((performance.now() - state.presentation.started) / 1000)
      : 0;
    clock.textContent = Math.max(0, duration - elapsed) + " s";
    return;
  }
  if (clock && state.match?.deadline_ms) {
    const seconds = Math.ceil(
      Math.max(0, state.match.deadline_ms - Date.now() - state.clockOffset) /
        1000,
    );
    clock.textContent = seconds + " s";
    clock.classList.toggle("low", seconds <= 3);
    playCountdownBeat(state.match, seconds);
  }
}

async function openPage(
  page,
  leagueId = state.bundle?.league.id,
  fixtureId = state.fixtureId,
) {
  const generation = ++state.generation;
  bell.pause();
  state.continuity++;
  state.presentation = null;
  state.refreshFixturesAfter = null;
  state.loading = true;
  try {
    if (page === "leagues" || !leagueId) {
      const leagues = await api("leagues");
      if (generation !== state.generation) return;
      Object.assign(state, {
        leagues,
        bundle: null,
        match: null,
        fixtureId: null,
        page: "leagues",
      });
    } else {
      const bundle = await api(`leagues/${leagueId}`);
      if (generation !== state.generation) return;
      state.bundle = bundle;
      state.page =
        page ||
        (activeFixture()
          ? "match"
          : league().teams.length < 2
            ? "setup"
            : "fixtures");
      state.fixtureId = bundle.fixtures.some(
        (f) => f.id === fixtureId && f.status !== "unplayed",
      )
        ? fixtureId
        : (activeFixture()?.id ?? null);
      state.match = null;
      if (state.page === "match" && state.fixtureId) {
        const m = await api(`matches/${state.fixtureId}`);
        if (generation !== state.generation) return;
        setMatch(m);
      }
    }
    remember();
    render();
  } finally {
    if (generation === state.generation) state.loading = false;
  }
}

// Two animation frames allow a paint between layout and acknowledgement. If
// the tab is hidden in between, release the caller without starting its clock.
function paintedFrame() {
  return new Promise((resolve) => {
    let frame;
    function finish() {
      cancelAnimationFrame(frame);
      document.removeEventListener("visibilitychange", finish);
      resolve();
    }
    document.addEventListener("visibilitychange", finish, { once: true });
    frame = requestAnimationFrame(() => {
      frame = requestAnimationFrame(finish);
    });
  });
}

async function present(action, source, generation, continuity) {
  const visible = () =>
    generation === state.generation &&
    continuity === state.continuity &&
    state.page === "match" &&
    !state.loading &&
    roomCanSeeQuestion();
  if (!visible()) return;
  const payload = await api(`matches/${source.fixture_id}/prepare`, {
    action,
    slot: source.slot,
    revision: source.revision,
  });
  if (!visible()) return;
  if (!payload.phase.startsWith("presenting_")) {
    await acceptView(payload, source, generation, continuity);
    return;
  }
  const presentation = { painted: false, submitted: false, started: 0 };
  state.presentation = presentation;
  setMatch(payload);
  render();
  try {
    await paintedFrame();
    if (!visible() || state.presentation !== presentation) return;
    presentation.started = performance.now();
    presentation.painted = true;
    render();
    const live = await api(`matches/${payload.fixture_id}/display`, {
      slot: payload.slot,
      revision: payload.revision,
    });
    await acceptView(live, payload, generation, continuity);
  } finally {
    if (state.presentation === presentation) {
      state.presentation = null;
      if (visible() && state.match?.phase.startsWith("presenting_")) {
        const fresh = await api(`matches/${payload.fixture_id}`);
        await acceptView(fresh, payload, generation, continuity);
      }
    }
  }
}

async function submitPresented(view, action, choice) {
  const presentation = state.presentation;
  if (!presentation?.painted || presentation.submitted) return;
  presentation.submitted = true;
  const generation = state.generation,
    continuity = state.continuity;
  try {
    const result = await api(`matches/${view.fixture_id}/display`, {
      slot: view.slot,
      revision: view.revision,
      action,
      choice,
    });
    await acceptView(result, view, generation, continuity);
  } catch (error) {
    showError(error.message);
  } finally {
    presentation.submitted = false;
  }
}

async function acceptView(m, previous, generation, continuity) {
  if (
    generation !== state.generation ||
    state.page !== "match" ||
    state.loading
  )
    return;
  if (state.match && m.revision < state.match.revision) return;
  const continuous =
    continuity === state.continuity &&
    roomCanSeeQuestion() &&
    (previous?.phase === "opening_live" ||
      previous?.phase === "presenting_opening") &&
    m.fixture_id === previous.fixture_id &&
    m.slot === previous.slot &&
    m.revision ===
      previous.revision + (previous.phase === "presenting_opening" ? 2 : 1);
  if (m.phase === "steal_ready" && continuous) {
    setMatch(m);
    render();
    await present("start-steal", m, generation, continuity);
    return;
  }
  setMatch(m);
  if (
    !previous ||
    previous.revision !== m.revision ||
    previous.phase !== m.phase
  ) {
    render();
    $("#announce").textContent = `${phases[m.phase]}. Question ${m.slot}.`;
    if (m.phase === "confirmed") {
      state.refreshFixturesAfter = Date.now();
    }
  } else updateClock();
}

async function poll() {
  const m = state.match;
  if (
    state.busy ||
    state.polling ||
    state.loading ||
    state.presentation ||
    document.hidden ||
    state.page !== "match" ||
    !m
  )
    return;
  state.polling = true;
  const generation = state.generation,
    continuity = state.continuity;
  try {
    if (m.phase === "confirmed") {
      if (
        state.refreshFixturesAfter === null ||
        Date.now() < state.refreshFixturesAfter
      )
        return;
      state.refreshFixturesAfter = Date.now() + 1500;
      const bundle = await api(`leagues/${m.league_id}`);
      if (generation === state.generation) {
        state.bundle = bundle;
        state.refreshFixturesAfter = null;
        showError("");
        render();
      }
      return;
    }
    const fresh = await api(`matches/${m.fixture_id}`);
    if (!state.busy && generation === state.generation)
      await acceptView(fresh, m, generation, continuity);
  } catch (error) {
    showError(error.message);
  } finally {
    state.polling = false;
  }
}

function openDialog(kind, id, m) {
  const labels = {
    "new-league": ["New league", "Create league"],
    rename: ["Rename team", "Save name"],
    remove: ["Remove team", "Remove team"],
    kickoff: ["Start fixture", "Start fixture"],
    replace: ["Void and replace", "Replace question"],
  };
  const [title, submit] = labels[kind];
  $("#dialog-title").textContent = title;
  $("#dialog-submit").textContent = submit;
  const team = state.bundle?.league.teams.find((t) => t.id === id);
  if (kind === "new-league" || kind === "rename") {
    $("#dialog-fields").innerHTML =
      `<label>${kind === "rename" ? "Team" : "League"} name<input name="name" required autocomplete="off" value="${esc(team?.name ?? "")}"></label>`;
  } else if (kind === "remove") {
    $("#dialog-fields").textContent = `Remove ${team.name} from this league?`;
  } else {
    const instructions =
      kind === "kickoff"
        ? `Supply an ordered JSON list of ${2 * league().rules.questions_per_team} questions.`
        : "Supply one unused question as a JSON object.";
    $("#dialog-fields").innerHTML =
      `<p>${instructions}</p><label>Question file<input type="file" name="file" accept=".json,application/json" required></label>`;
  }
  state.dialogAction = { kind, id, view: m };
  if (kind === "replace") state.continuity++;
  $("#dialog-error").hidden = true;
  dialog.showModal();
  bell.pause();
}

dialog.addEventListener("close", () => {
  const resumeMatch =
    state.dialogAction?.kind === "replace" && state.page === "match";
  state.dialogAction = null;
  if (resumeMatch) {
    void openPage("match").catch((error) => showError(error.message));
  }
});

async function sendMatch(action, view, extra = {}) {
  const generation = state.generation,
    continuity = state.continuity;
  if (["show", "start-steal", "next"].includes(action)) {
    await present(action, view, generation, continuity);
    return;
  }
  const m = await api(`matches/${view.fixture_id}`, {
    action,
    slot: view.slot,
    revision: view.revision,
    ...extra,
  });
  await acceptView(m, view, generation, continuity);
}
async function submitDialog(form) {
  const { kind, id, view } = state.dialogAction;
  const fields = new FormData(form);
  if (kind === "kickoff" || kind === "replace") {
    const file = fields.get("file");
    if (!file || !file.size) throw new Error("Choose a question file.");
    let data;
    try {
      data = JSON.parse((await file.text()).replace(/^\uFEFF/, ""));
    } catch {
      throw new Error("The question file must contain valid JSON.");
    }
    if (kind === "replace") {
      if (!state.match || token(view) !== token(state.match))
        throw new Error(
          "The match has moved on. Close this dialog and select the current question.",
        );
      await sendMatch("replace", view, { replacement: data });
    } else {
      const m = await api(`fixtures/${id}/start`, { questions: data });
      await openPage("match", m.league_id, m.fixture_id);
    }
  } else if (kind === "new-league") {
    const bundle = await api("leagues", { name: fields.get("name") });
    await openPage("setup", bundle.league.id, null);
  } else {
    state.bundle = await api(`leagues/${league().id}`, {
      action: kind + "-team",
      team_id: id,
      name: fields.get("name"),
    });
    render();
  }
  dialog.close();
}
async function run(operation) {
  if (state.busy) return;
  state.busy = true;
  showError("");
  try {
    await operation();
  } catch (error) {
    showError(error.message);
  } finally {
    state.busy = false;
  }
}
document.addEventListener("submit", (event) => {
  const form = event.target;
  if (!(form instanceof HTMLFormElement)) return;
  event.preventDefault();
  void run(async () => {
    if (form.id === "dialog-form") return submitDialog(form);
    const data = Object.fromEntries(new FormData(form));
    const body =
      form.id === "team-form"
        ? { action: "add-team", name: data.name }
        : {
            action: "configure",
            ...Object.fromEntries(
              Object.entries(data).map(([k, v]) => [k, Number(v)]),
            ),
          };
    state.bundle = await api(`leagues/${league().id}`, body);
    render();
    $("#announce").textContent =
      form.id === "team-form" ? "Team added." : "Rules saved.";
  });
});

let pointerToken = null,
  lastActivation = null;
document.addEventListener("pointerdown", (event) => {
  pointerToken =
    event.target.closest("button[data-match]")?.dataset.token ?? null;
});
document.addEventListener("keydown", (event) => {
  if (event.repeat && ["Enter", " "].includes(event.key))
    event.preventDefault();
});
document.addEventListener("click", (event) => {
  const b = event.target.closest("button");
  if (!b || b.disabled) return;
  if (b.id === "dialog-cancel") {
    dialog.close();
    return;
  }
  if (b.id === "fullscreen") {
    const change = document.fullscreenElement
      ? document.exitFullscreen()
      : document.documentElement.requestFullscreen();
    change.catch((error) => showError(error.message));
    return;
  }
  if (b.dataset.nav) {
    void run(() => openPage(b.dataset.nav));
    return;
  }
  if (b.dataset.do) {
    const kind = b.dataset.do,
      id = Number(b.dataset.id);
    if (kind === "league") void run(() => openPage(null, id, null));
    else if (kind === "resume")
      void run(() => openPage("match", league().id, id));
    else if (!state.busy) openDialog(kind, id, null);
    return;
  }
  if (!b.dataset.match || state.loading || !state.match) return;
  const view = state.match,
    now = performance.now(),
    displayed = b.dataset.token;
  if (
    displayed !== token(view) ||
    (event.detail > 0 && pointerToken !== displayed)
  )
    return;
  if (
    event.detail > 1 ||
    (event.detail > 0 &&
      lastActivation &&
      now - lastActivation.time < 650 &&
      lastActivation.token !== displayed &&
      Math.abs(lastActivation.x - event.clientX) < 8 &&
      Math.abs(lastActivation.y - event.clientY) < 8)
  )
    return;
  lastActivation = {
    token: displayed,
    time: now,
    x: event.clientX,
    y: event.clientY,
  };
  if (view.phase.startsWith("presenting_")) {
    if (["answer", "pass"].includes(b.dataset.match)) {
      void submitPresented(view, b.dataset.match, b.dataset.choice);
    }
    return;
  }
  if (state.busy) return;
  if (b.dataset.match === "replace") openDialog("replace", null, view);
  else
    void run(() =>
      sendMatch(b.dataset.match, view, { choice: b.dataset.choice }),
    );
});
document.addEventListener("fullscreenchange", () => {
  $("#fullscreen").textContent = document.fullscreenElement
    ? "Exit full screen"
    : "Full screen";
});
document.addEventListener("visibilitychange", () => {
  bell.pause();
  state.continuity++;
  if (!document.hidden && state.page === "match" && state.bundle) {
    void openPage("match").catch((error) => showError(error.message));
  }
});
setInterval(updateClock, 100);
setInterval(poll, 350);
openPage(
  hash.get("page") in tabs ? hash.get("page") : null,
  Number(hash.get("league")),
  Number(hash.get("fixture")),
).catch((error) => {
  main.setAttribute("aria-busy", "false");
  showError(error.message);
});

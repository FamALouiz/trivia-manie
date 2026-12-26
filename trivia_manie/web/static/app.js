import { activeFixture, matchToken, state } from "./js/game-state.js";
import { esc, heading } from "./js/html.js";
import { fixturesPage, leagueHome, setupPage, standingsTable } from "./js/league-views.js";
import { animatePresentation, matchPage, phases } from "./js/match-view.js";

const $ = (selector) => document.querySelector(selector);
const main = $("#main");
const dialog = $("#dialog");
const bell = $("#countdown-bell");
const soundToggle = $("#sound-toggle");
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
const hash = new URLSearchParams(location.hash.slice(1));
const league = () => state.bundle.league;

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
  if (state.match && matchToken(state.match) !== matchToken(m)) bell.pause();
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
function render() {
  $("#nav").innerHTML = state.bundle
    ? Object.entries(tabs)
        .map(
          ([key, title]) =>
            `<button data-nav="${key}" ${state.page === key ? 'aria-current="page"' : ""}>${title}</button>`,
        )
        .join("")
    : "";
  if (!state.bundle || state.page === "leagues") main.innerHTML = leagueHome(state.leagues);
  else if (state.page === "setup") main.innerHTML = setupPage(league());
  else if (state.page === "fixtures" || (state.page === "match" && !state.match))
    main.innerHTML = fixturesPage(state.bundle, tabs[state.page]);
  else if (state.page === "standings")
    main.innerHTML =
      heading(league().name, "Standings") +
      `<section class="panel">${standingsTable(state.bundle.standings)}</section>`;
  else main.innerHTML = matchPage(state.bundle, state.match, state.presentation);
  animatePresentation(main, state.match);
  main.setAttribute("aria-busy", "false");
  updateClock();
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
  const key = `${matchToken(m)}:${m.deadline_ms}`;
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
        (activeFixture(state.bundle)
          ? "match"
          : league().teams.length < 2
            ? "setup"
            : "fixtures");
      state.fixtureId = bundle.fixtures.some(
        (f) => f.id === fixtureId && f.status !== "unplayed",
      )
        ? fixtureId
        : (activeFixture(state.bundle)?.id ?? null);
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
      if (!state.match || matchToken(view) !== matchToken(state.match))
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
    displayed !== matchToken(view) ||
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

import { api } from "./api.js";
import { pauseBell, updateClock } from "./countdown.js";
import { matchToken, state } from "./game-state.js";
import { phases } from "./match-view.js";
import { announce, render, showError } from "./screen.js";

const dialog = document.getElementById("dialog");
let polling = false;
let roomContinuity = 0;
let refreshFixturesAfter = null;

// Keep a correction blocking automatic steals through the dialog's close event.
// The server may have settled the opener before the browser's next poll.
const roomCanSeeQuestion = () =>
  !document.hidden && !dialog.open && state.dialogAction?.kind !== "replace";

export function interruptPresentation() {
  roomContinuity++;
  pauseBell();
}

export function resetMatchSession() {
  interruptPresentation();
  state.presentation = null;
  refreshFixturesAfter = null;
}

export function setMatch(m) {
  if (state.match && matchToken(state.match) !== matchToken(m)) pauseBell();
  state.match = m;
  state.fixtureId = m.fixture_id;
  state.clockOffset = m.server_time_ms - Date.now();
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
    continuity === roomContinuity &&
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

export async function submitPresented(view, action, choice) {
  const presentation = state.presentation;
  if (!presentation?.painted || presentation.submitted) return;
  presentation.submitted = true;
  const generation = state.generation,
    continuity = roomContinuity;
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
    continuity === roomContinuity &&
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
    announce(`${phases[m.phase]}. Question ${m.slot}.`);
    if (m.phase === "confirmed") {
      refreshFixturesAfter = Date.now();
    }
  } else updateClock();
}

export async function poll() {
  const m = state.match;
  if (
    state.busy ||
    polling ||
    state.loading ||
    state.presentation ||
    document.hidden ||
    state.page !== "match" ||
    !m
  )
    return;
  polling = true;
  const generation = state.generation,
    continuity = roomContinuity;
  try {
    if (m.phase === "confirmed") {
      if (
        refreshFixturesAfter === null ||
        Date.now() < refreshFixturesAfter
      )
        return;
      refreshFixturesAfter = Date.now() + 1500;
      const bundle = await api(`leagues/${m.league_id}`);
      if (generation === state.generation) {
        state.bundle = bundle;
        refreshFixturesAfter = null;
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
    polling = false;
  }
}

export async function sendMatch(action, view, extra = {}) {
  const generation = state.generation,
    continuity = roomContinuity;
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

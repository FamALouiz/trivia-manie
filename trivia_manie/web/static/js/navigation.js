import { api } from "./api.js";
import { activeFixture, state } from "./game-state.js";
import { interruptPresentation, resetMatchSession, setMatch } from "./match-session.js";
import { render, showError, tabs } from "./screen.js";

function remember() {
  const params = new URLSearchParams({ page: state.page });
  if (state.bundle) params.set("league", state.bundle.league.id);
  if (state.fixtureId) params.set("fixture", state.fixtureId);
  history.replaceState(null, "", "#" + params);
}

export async function openPage(
  page,
  leagueId = state.bundle?.league.id,
  fixtureId = state.fixtureId,
) {
  const generation = ++state.generation;
  resetMatchSession();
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
      const active = activeFixture(bundle);
      state.page =
        page ||
        (active
          ? "match"
          : bundle.league.teams.length < 2
            ? "setup"
            : "fixtures");
      state.fixtureId = bundle.fixtures.some(
        (f) => f.id === fixtureId && f.status !== "unplayed",
      )
        ? fixtureId
        : (active?.id ?? null);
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

export function startNavigation() {
  document.addEventListener("visibilitychange", () => {
    interruptPresentation();
    if (!document.hidden && state.page === "match" && state.bundle) {
      void openPage("match").catch((error) => showError(error.message));
    }
  });

  const hash = new URLSearchParams(location.hash.slice(1));
  openPage(
    Object.hasOwn(tabs, hash.get("page")) ? hash.get("page") : null,
    Number(hash.get("league")),
    Number(hash.get("fixture")),
  ).catch((error) => {
    document.getElementById("main").setAttribute("aria-busy", "false");
    showError(error.message);
  });
}

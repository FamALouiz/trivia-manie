import { updateClock } from "./countdown.js";
import { state } from "./game-state.js";
import { heading } from "./html.js";
import { fixturesPage, leagueHome, setupPage, standingsTable } from "./league-views.js";
import { animatePresentation, matchPage } from "./match-view.js";

const main = document.getElementById("main");
const dialog = document.getElementById("dialog");

export const tabs = {
  match: "Match room",
  fixtures: "Fixtures",
  standings: "Standings",
  setup: "League setup",
};

export function showError(message) {
  const box = document.getElementById(dialog.open ? "dialog-error" : "error");
  box.textContent = message;
  box.hidden = !message;
}

export function announce(message) {
  document.getElementById("announce").textContent = message;
}

export async function runAction(operation) {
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

export function render() {
  document.getElementById("nav").innerHTML = state.bundle
    ? Object.entries(tabs)
        .map(
          ([key, title]) =>
            `<button data-nav="${key}" ${state.page === key ? 'aria-current="page"' : ""}>${title}</button>`,
        )
        .join("")
    : "";
  if (!state.bundle || state.page === "leagues") main.innerHTML = leagueHome(state.leagues);
  else if (state.page === "setup") main.innerHTML = setupPage(state.bundle.league);
  else if (state.page === "fixtures" || (state.page === "match" && !state.match))
    main.innerHTML = fixturesPage(state.bundle, tabs[state.page]);
  else if (state.page === "standings")
    main.innerHTML =
      heading(state.bundle.league.name, "Standings") +
      `<section class="panel">${standingsTable(state.bundle.standings)}</section>`;
  else main.innerHTML = matchPage(state.bundle, state.match, state.presentation);
  animatePresentation(main, state.match);
  main.setAttribute("aria-busy", "false");
  updateClock();
}

export function bindFullscreen() {
  const button = document.getElementById("fullscreen");
  button.addEventListener("click", () => {
    const change = document.fullscreenElement
      ? document.exitFullscreen()
      : document.documentElement.requestFullscreen();
    change.catch((error) => showError(error.message));
  });
  document.addEventListener("fullscreenchange", () => {
    button.textContent = document.fullscreenElement ? "Exit full screen" : "Full screen";
  });
}

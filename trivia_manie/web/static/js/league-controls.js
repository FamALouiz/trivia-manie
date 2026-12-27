import { api } from "./api.js";
import { openDialog } from "./dialogs.js";
import { state } from "./game-state.js";
import { openPage } from "./navigation.js";
import { announce, render, runAction } from "./screen.js";

async function saveLeagueForm(form) {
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
  state.bundle = await api(`leagues/${state.bundle.league.id}`, body);
  render();
  announce(form.id === "team-form" ? "Team added." : "Rules saved.");
}

export function bindLeagueControls() {
  document.getElementById("main").addEventListener("submit", (event) => {
    event.preventDefault();
    void runAction(() => saveLeagueForm(event.target));
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-nav], button[data-do]");
    if (!button || button.disabled) return;
    if (button.dataset.nav) {
      void runAction(() => openPage(button.dataset.nav));
      return;
    }
    const kind = button.dataset.do;
    const id = Number(button.dataset.id);
    if (kind === "league") void runAction(() => openPage(null, id, null));
    else if (kind === "resume")
      void runAction(() => openPage("match", state.bundle.league.id, id));
    else if (!state.busy) openDialog(kind, id, null);
  });
}

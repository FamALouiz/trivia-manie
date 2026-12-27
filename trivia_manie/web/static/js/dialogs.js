import { api } from "./api.js";
import { matchToken, state } from "./game-state.js";
import { esc } from "./html.js";
import { interruptPresentation, sendMatch } from "./match-session.js";
import { openPage } from "./navigation.js";
import { render, runAction, showError } from "./screen.js";

const dialog = document.getElementById("dialog");
const dialogFields = document.getElementById("dialog-fields");
const labels = {
  "new-league": ["New league", "Create league"],
  rename: ["Rename team", "Save name"],
  remove: ["Remove team", "Remove team"],
  kickoff: ["Start fixture", "Start fixture"],
  replace: ["Void and replace", "Replace question"],
};

export function openDialog(kind, id, view) {
  const [title, submit] = labels[kind];
  document.getElementById("dialog-title").textContent = title;
  document.getElementById("dialog-submit").textContent = submit;
  const team = state.bundle?.league.teams.find((t) => t.id === id);
  if (kind === "new-league" || kind === "rename") {
    dialogFields.innerHTML =
      `<label>${kind === "rename" ? "Team" : "League"} name<input name="name" required autocomplete="off" value="${esc(team?.name ?? "")}"></label>`;
  } else if (kind === "remove") {
    dialogFields.textContent = `Remove ${team.name} from this league?`;
  } else {
    const instructions =
      kind === "kickoff"
        ? `Supply an ordered JSON list of ${2 * state.bundle.league.rules.questions_per_team} questions.`
        : "Supply one unused question as a JSON object.";
    dialogFields.innerHTML =
      `<p>${instructions}</p><label>Question file<input type="file" name="file" accept=".json,application/json" required></label>`;
  }
  state.dialogAction = { kind, id, view };
  interruptPresentation();
  document.getElementById("dialog-error").hidden = true;
  dialog.showModal();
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
    state.bundle = await api(`leagues/${state.bundle.league.id}`, {
      action: kind + "-team",
      team_id: id,
      name: fields.get("name"),
    });
    render();
  }
  dialog.close();
}

export function bindDialogs() {
  document.getElementById("dialog-cancel").addEventListener("click", () => dialog.close());
  const form = document.getElementById("dialog-form");
  form.addEventListener("submit", (event) => {
    event.preventDefault();
    void runAction(() => submitDialog(form));
  });
  dialog.addEventListener("close", () => {
    const resumeMatch =
      state.dialogAction?.kind === "replace" && state.page === "match";
    state.dialogAction = null;
    if (resumeMatch) {
      void openPage("match").catch((error) => showError(error.message));
    }
  });
}

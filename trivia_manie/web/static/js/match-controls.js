import { openDialog } from "./dialogs.js";
import { matchToken, state } from "./game-state.js";
import { sendMatch, submitPresented } from "./match-session.js";
import { runAction } from "./screen.js";

export function bindMatchControls() {
  let pointerToken = null;
  let lastActivation = null;
  document.addEventListener("pointerdown", (event) => {
    pointerToken =
      event.target.closest("button[data-match]")?.dataset.token ?? null;
  });
  document.addEventListener("keydown", (event) => {
    if (event.repeat && ["Enter", " "].includes(event.key))
      event.preventDefault();
  });
  document.addEventListener("click", (event) => {
    const button = event.target.closest("button[data-match]");
    if (!button || button.disabled || state.loading || !state.match) return;
    const view = state.match;
    const now = performance.now();
    const { match: action, choice, token: displayed } = button.dataset;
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
      if (["answer", "pass"].includes(action)) {
        void submitPresented(view, action, choice);
      }
      return;
    }
    if (state.busy) return;
    if (action === "replace") openDialog(action, null, view);
    else void runAction(() => sendMatch(action, view, { choice }));
  });
}

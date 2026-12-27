import { matchToken, state } from "./game-state.js";

const bell = document.getElementById("countdown-bell");
const soundToggle = document.getElementById("sound-toggle");
let beat = null;
let soundEnabled = true;

function showSoundSetting() {
  soundToggle.setAttribute("aria-pressed", String(soundEnabled));
  soundToggle.textContent = soundEnabled ? "Sound on" : "Sound off";
}

export function startCountdown() {
  try {
    soundEnabled = localStorage.getItem("studio-sound") !== "off";
    beat = JSON.parse(sessionStorage.getItem("studio-last-beat"));
  } catch {
    /* The host can run without browser storage. */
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
  setInterval(updateClock, 100);
}

export function pauseBell() {
  bell.pause();
}

function playCountdownBeat(m, seconds) {
  if (
    document.hidden ||
    document.getElementById("dialog").open ||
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

export function updateClock() {
  const clock = document.getElementById("clock");
  if (
    clock &&
    state.presentation &&
    state.match?.phase.startsWith("presenting_")
  ) {
    const duration =
      state.match.phase === "presenting_steal"
        ? state.bundle.league.rules.steal_seconds
        : state.bundle.league.rules.opening_seconds;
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

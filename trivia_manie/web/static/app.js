import { startCountdown } from "./js/countdown.js";
import { bindDialogs } from "./js/dialogs.js";
import { bindLeagueControls } from "./js/league-controls.js";
import { bindMatchControls } from "./js/match-controls.js";
import { poll } from "./js/match-session.js";
import { startNavigation } from "./js/navigation.js";
import { bindFullscreen } from "./js/screen.js";

bindFullscreen();
bindDialogs();
bindLeagueControls();
bindMatchControls();
startCountdown();
setInterval(poll, 350);
startNavigation();

import { activeFixture, teamName } from "./game-state.js";
import { action, button, esc, heading } from "./html.js";

export function leagueHome(leagues) {
  const rows = leagues
    .map(
      (league) => `<li class="row"><div><b>${esc(league.name)}</b><small>${league.teams.length} teams · ${esc(league.status)}</small></div>
    ${action("Open", "league", `data-id="${league.id}"`)}</li>`,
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

export function fixtureBoard(bundle) {
  const { league, fixtures } = bundle;
  const current = activeFixture(bundle);
  const rows = fixtures
    .map((f) => {
      const live = f.status === "active",
        complete = f.status === "confirmed";
      const command = live || complete ? "resume" : "kickoff";
      return `<li class="row ${live ? "live" : ""}"><div><b>${esc(teamName(league, f.team_a_id))} vs ${esc(teamName(league, f.team_b_id))}</b>
        <small>${live ? "In progress" : complete ? "Final" : "Opens: " + esc(teamName(league, f.starter_id))}</small></div>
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

function poster(league, title, description, buttons) {
  return `<section class="poster"><p class="kicker">${esc(league.name)}</p><h2 class="versus">${title}</h2><p>${description}</p>${buttons}</section>`;
}

export function fixturesPage(bundle, title) {
  const { league, fixtures } = bundle;
  const next = activeFixture(bundle) || fixtures.find((f) => f.status === "unplayed");
  const hero = next
    ? poster(
        league,
        `${esc(teamName(league, next.team_a_id))}<br><i>vs</i> ${esc(teamName(league, next.team_b_id))}`,
        next.status === "active"
          ? "Match in progress"
          : `Opens: ${esc(teamName(league, next.starter_id))}`,
        action(
          next.status === "active" ? "Resume match" : "Start fixture",
          next.status === "active" ? "resume" : "kickoff",
          `data-id="${next.id}"`,
          "gold",
        ),
      )
    : poster(
        league,
        league.status === "complete" ? "League complete" : "Set up teams",
        league.status === "complete"
          ? "Every fixture has a confirmed result."
          : "Register the teams before the first fixture.",
        button(
          league.status === "complete" ? "Standings" : "League setup",
          `data-nav="${league.status === "complete" ? "standings" : "setup"}"`,
          "gold",
        ),
      );
  return (
    heading(league.name, title) +
    `<div class="grid">${hero}${fixtureBoard(bundle)}</div>`
  );
}

export function setupPage(league) {
  const locked = league.status !== "setup";
  const fields = [
    ["questions_per_team", "Questions per team"],
    ["opening_seconds", "Opening time (seconds)"],
    ["steal_seconds", "Steal time (seconds)"],
  ];
  const rows = league.teams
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
    heading(league.name, "League setup") +
    `<div class="setup"><section class="panel"><h2>Match rules</h2>
    <form id="rules-form">${fields.map(([key, label]) => `<label>${label}<input type="number" step="1" min="1" name="${key}" value="${league.rules[key]}" required ${locked ? "readonly" : ""}></label>`).join("")}
    ${locked ? '<p class="muted">Rules locked at first kickoff.</p>' : '<button class="button primary">Save rules</button>'}</form></section>
    <section class="panel"><h2>Teams</h2><ul class="rows">${rows}</ul>
    ${locked ? "" : '<form id="team-form"><label>Team name<input name="name" required autocomplete="off"></label><button class="button primary">Add team</button></form>'}
    ${league.teams.length >= 2 ? '<div class="actions"><button class="button" data-nav="fixtures">View fixtures →</button></div>' : ""}</section></div>`
  );
}

export function standingsTable(rows) {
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

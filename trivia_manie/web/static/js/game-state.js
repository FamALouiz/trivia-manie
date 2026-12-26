export const state = {
  leagues: [],
  bundle: null,
  match: null,
  page: "leagues",
  fixtureId: null,
  generation: 0,
  busy: false,
  polling: false,
  loading: false,
  presentation: null,
  refreshFixturesAfter: null,
  clockOffset: 0,
  dialogAction: null,
  continuity: 0,
};

export function matchToken(match) {
  return `${match.fixture_id}:${match.slot}:${match.revision}`;
}

export function teamName(league, id) {
  return league.teams.find((team) => team.id === id)?.name ?? "Team";
}

export function activeFixture(bundle) {
  return bundle.fixtures.find((fixture) => fixture.status === "active");
}

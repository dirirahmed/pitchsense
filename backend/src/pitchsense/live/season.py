"""Full-season Monte Carlo simulator.

Given a league's matches and a per-match probability distribution, replay the whole
season `n_simulations` times:

- For each simulation, draw a home win / draw / away win for every match from its
  own probability triple.
- Convert to points: 3 for a win, 1 for a draw, 0 for a loss.
- Tally points per team across the full fixture list.
- Rank teams and record title, top-4 / top-6, and relegation outcomes.

After the simulations, report per-team probabilities (title, Europe, relegation)
alongside the expected final points.

Why reuse predictions rather than re-running Monte Carlo per-match: the model's
pre-match probabilities already summarise the match's expected distribution. The
season simulator only has to sample from them to get an unbiased estimate of each
team's end-of-season fate.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

import numpy as np

DEFAULT_SIMULATIONS: Final = 10_000
HOME_WIN_POINTS: Final = 3
DRAW_POINTS: Final = 1
AWAY_WIN_POINTS: Final = 0
TOP_EUROPE_POSITIONS: Final = 4  # top 4 for Champions League
TOP_EUROPA_POSITIONS: Final = 6  # top 6 for Europa League / conference


@dataclass(frozen=True, slots=True)
class MatchFixture:
    home_team_api_id: int
    away_team_api_id: int
    # Predicted probabilities for home_win / draw / away_win.
    home_prob: float
    draw_prob: float
    away_prob: float


@dataclass(frozen=True, slots=True)
class TeamOutcome:
    team_api_id: int
    title_probability: float
    top_4_probability: float
    top_6_probability: float
    relegation_probability: float
    expected_points: float
    median_points: float
    expected_position: float


@dataclass(frozen=True, slots=True)
class SeasonResult:
    n_simulations: int
    n_matches: int
    teams: list[TeamOutcome] = field(default_factory=list)


def _draw_outcomes(fixtures: list[MatchFixture], rng: np.random.Generator) -> np.ndarray:
    """Return an (n_matches,) array of 0/1/2 outcomes drawn from each match's distribution."""
    probs = np.array(
        [(f.home_prob, f.draw_prob, f.away_prob) for f in fixtures],
        dtype=np.float64,
    )
    # Normalise in case of rounding drift.
    row_sums = probs.sum(axis=1, keepdims=True)
    probs = probs / row_sums
    thresholds = np.cumsum(probs, axis=1)
    samples = rng.random(size=(len(fixtures), 1))
    # First index where the cumulative probability exceeds the sample.
    return np.argmax(thresholds > samples, axis=1)


def simulate_season(
    fixtures: list[MatchFixture],
    n_simulations: int = DEFAULT_SIMULATIONS,
    rng: np.random.Generator | None = None,
) -> SeasonResult:
    """Run the Monte Carlo season simulation and summarise per-team outcomes."""
    if rng is None:
        rng = np.random.default_rng()
    if not fixtures:
        return SeasonResult(n_simulations=0, n_matches=0, teams=[])

    team_ids: set[int] = set()
    for fixture in fixtures:
        team_ids.add(fixture.home_team_api_id)
        team_ids.add(fixture.away_team_api_id)
    teams = sorted(team_ids)
    team_index = {team_id: i for i, team_id in enumerate(teams)}
    n_teams = len(teams)

    # Points per (simulation, team).
    all_points = np.zeros((n_simulations, n_teams), dtype=np.int32)

    # Vectorise home/away team lookups.
    home_indices = np.array([team_index[f.home_team_api_id] for f in fixtures])
    away_indices = np.array([team_index[f.away_team_api_id] for f in fixtures])

    for sim_index in range(n_simulations):
        outcomes = _draw_outcomes(fixtures, rng)
        home_wins = outcomes == 0
        draws = outcomes == 1
        away_wins = outcomes == 2
        # Vectorised accumulation via np.add.at (handles repeated indices).
        np.add.at(all_points[sim_index], home_indices[home_wins], HOME_WIN_POINTS)
        np.add.at(all_points[sim_index], home_indices[draws], DRAW_POINTS)
        np.add.at(all_points[sim_index], away_indices[draws], DRAW_POINTS)
        np.add.at(all_points[sim_index], away_indices[away_wins], HOME_WIN_POINTS)

    # Rank each simulation's teams by points (higher is better → smaller rank number).
    # argsort returns ascending; negate to flip, then argsort again to get rankings.
    ranks = (-all_points).argsort(axis=1).argsort(axis=1)  # 0 = top team per simulation

    champions = (ranks == 0).mean(axis=0)
    top_4 = (ranks < TOP_EUROPE_POSITIONS).mean(axis=0)
    top_6 = (ranks < TOP_EUROPA_POSITIONS).mean(axis=0)
    # Last 3 teams relegated in most European leagues. Use n_teams - 3 for all leagues.
    n_relegation = max(1, min(3, n_teams // 7))
    relegation = (ranks >= n_teams - n_relegation).mean(axis=0)
    expected_points = all_points.mean(axis=0)
    median_points = np.median(all_points, axis=0)
    expected_position = (ranks + 1).mean(axis=0)

    outcomes_list = [
        TeamOutcome(
            team_api_id=team_id,
            title_probability=float(champions[i]),
            top_4_probability=float(top_4[i]),
            top_6_probability=float(top_6[i]),
            relegation_probability=float(relegation[i]),
            expected_points=float(expected_points[i]),
            median_points=float(median_points[i]),
            expected_position=float(expected_position[i]),
        )
        for i, team_id in enumerate(teams)
    ]
    # Sort by expected position ascending (best first).
    outcomes_list.sort(key=lambda t: t.expected_position)

    return SeasonResult(
        n_simulations=n_simulations,
        n_matches=len(fixtures),
        teams=outcomes_list,
    )

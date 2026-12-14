"""Tests for the full-season Monte Carlo simulator."""

from __future__ import annotations

import numpy as np
import pytest

from pitchsense.live.season import MatchFixture, simulate_season


def _round_robin(team_ids: list[int]) -> list[tuple[int, int]]:
    """Every team plays every other team once at home and once away."""
    return [(home, away) for home in team_ids for away in team_ids if home != away]


def test_empty_fixtures_returns_empty_result() -> None:
    result = simulate_season([])

    assert result.n_simulations == 0
    assert result.n_matches == 0
    assert result.teams == []


def test_probabilities_sum_to_one_per_team() -> None:
    """Every team is either champion or not; title_probability is bounded."""
    team_ids = [1, 2, 3, 4]
    fixtures = [MatchFixture(home, away, 0.5, 0.25, 0.25) for home, away in _round_robin(team_ids)]

    result = simulate_season(fixtures, n_simulations=1000, rng=np.random.default_rng(42))

    assert len(result.teams) == len(team_ids)
    # Across all teams, exactly one team wins the title per simulation.
    total_title_prob = sum(team.title_probability for team in result.teams)
    assert total_title_prob == pytest.approx(1.0, abs=0.01)


def test_consistently_favoured_team_wins_most_of_the_time() -> None:
    """Team 1 is given a huge home-win probability against every other team."""
    team_ids = [1, 2, 3, 4]
    fixtures = []
    for home, away in _round_robin(team_ids):
        if home == 1:
            fixtures.append(MatchFixture(home, away, 0.9, 0.05, 0.05))
        elif away == 1:
            fixtures.append(MatchFixture(home, away, 0.1, 0.1, 0.8))
        else:
            fixtures.append(MatchFixture(home, away, 0.4, 0.3, 0.3))

    result = simulate_season(fixtures, n_simulations=500, rng=np.random.default_rng(0))

    team_1 = next(t for t in result.teams if t.team_api_id == 1)
    other_teams = [t for t in result.teams if t.team_api_id != 1]
    for other in other_teams:
        assert team_1.title_probability > other.title_probability


def test_outcomes_are_sorted_by_expected_position() -> None:
    team_ids = [1, 2, 3]
    fixtures = [MatchFixture(h, a, 0.5, 0.3, 0.2) for h, a in _round_robin(team_ids)]

    result = simulate_season(fixtures, n_simulations=500, rng=np.random.default_rng(1))

    positions = [team.expected_position for team in result.teams]
    assert positions == sorted(positions)


def test_relegation_probability_respects_league_size() -> None:
    """Small leagues still produce some relegation outcome rather than crashing."""
    team_ids = list(range(1, 5))  # 4 teams → 1 relegation
    fixtures = [MatchFixture(h, a, 0.4, 0.3, 0.3) for h, a in _round_robin(team_ids)]

    result = simulate_season(fixtures, n_simulations=200, rng=np.random.default_rng(2))

    # Every team's relegation probability should be <= 1 and the sum across the
    # league equals the count of relegated teams per simulation (1 here).
    total_relegation = sum(team.relegation_probability for team in result.teams)
    assert total_relegation == pytest.approx(1.0, abs=0.05)

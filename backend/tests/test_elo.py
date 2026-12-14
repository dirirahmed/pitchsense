"""Tests for the Elo rating math."""

from __future__ import annotations

from pitchsense.ml.elo import (
    HOME_ADVANTAGE,
    K_FACTOR,
    STARTING_RATING,
    MatchResult,
    actual_home_score,
    compute_history,
    expected_home_score,
    update_once,
)


def test_equal_ratings_give_even_odds_when_home_advantage_zero() -> None:
    assert expected_home_score(1500.0, 1500.0, home_advantage=0.0) == 0.5


def test_home_advantage_tilts_expectation_toward_home() -> None:
    expected = expected_home_score(1500.0, 1500.0, home_advantage=100.0)

    assert expected > 0.5


def test_stronger_team_has_higher_expectation() -> None:
    expected = expected_home_score(1700.0, 1500.0, home_advantage=0.0)

    assert expected > 0.5


def test_actual_scores_cover_all_outcomes() -> None:
    assert actual_home_score(2, 0) == 1.0
    assert actual_home_score(1, 1) == 0.5
    assert actual_home_score(0, 3) == 0.0


def test_update_is_zero_sum() -> None:
    """Points gained by one team are exactly the points lost by the other."""
    home_new, away_new = update_once(1500.0, 1500.0, 2, 0)

    assert (home_new - 1500.0) == -(away_new - 1500.0)


def test_home_win_increases_home_rating() -> None:
    home_new, _ = update_once(1500.0, 1500.0, 2, 0)

    assert home_new > 1500.0


def test_losing_as_favourite_costs_more_than_losing_as_underdog() -> None:
    """Upsets should move ratings more than expected losses."""
    # Strong home team loses — big drop.
    favourite_loss_new, _ = update_once(1700.0, 1400.0, 0, 1)
    # Weak home team loses — small drop.
    underdog_loss_new, _ = update_once(1400.0, 1700.0, 0, 1)

    favourite_drop = 1700.0 - favourite_loss_new
    underdog_drop = 1400.0 - underdog_loss_new
    assert favourite_drop > underdog_drop


def test_compute_history_streams_updates_in_order() -> None:
    matches = [
        MatchResult(1, 10, 20, 1, 0),  # home 10 beats 20
        MatchResult(2, 20, 10, 0, 0),  # draw; 10 away, 20 home
        MatchResult(3, 10, 30, 3, 0),  # home 10 beats a brand-new 30
    ]

    updates = list(compute_history(matches))

    assert len(updates) == 3
    # Team 10's post rating after match 1 is its pre rating for match 2.
    assert updates[0].home_post == updates[1].away_pre
    # Brand-new team 30 enters at the starting rating.
    assert updates[2].away_pre == STARTING_RATING


def test_constants_are_set_sensibly() -> None:
    # Guards against accidentally setting parameters that would silently break everything.
    assert 1000.0 <= STARTING_RATING <= 2000.0
    assert 10.0 <= K_FACTOR <= 50.0
    assert 50.0 <= HOME_ADVANTAGE <= 200.0

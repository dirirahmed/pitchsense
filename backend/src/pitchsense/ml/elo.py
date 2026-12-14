"""Dynamic Elo rating system.

Ratings evolve chronologically through every historical match. For each match:

- The expected home score is derived from the two teams' pre-match ratings plus a
  constant home-advantage bonus added to the home team's rating.
- The actual home score is 1 for a home win, 0.5 for a draw, 0 for an away win.
- Each team's rating moves by ``K * (actual - expected)``.

The *pre-match* rating is the value safe to use as a model feature: using the
post-match rating would leak the match's own outcome into its features.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Final

STARTING_RATING: Final = 1500.0
K_FACTOR: Final = 20.0
HOME_ADVANTAGE: Final = 100.0


@dataclass(frozen=True, slots=True)
class MatchResult:
    """The minimum per-match information needed to update Elo."""

    match_api_id: int
    home_team_api_id: int
    away_team_api_id: int
    home_goals: int
    away_goals: int


@dataclass(frozen=True, slots=True)
class EloUpdate:
    """Pre- and post-match Elo ratings for both sides of one match."""

    match_api_id: int
    home_team_api_id: int
    away_team_api_id: int
    home_pre: float
    away_pre: float
    home_post: float
    away_post: float


def expected_home_score(
    home_rating: float,
    away_rating: float,
    home_advantage: float = HOME_ADVANTAGE,
) -> float:
    """Expected score for the home team between 0 and 1.

    Larger gaps in favour of the home team push the value toward 1; a strong away
    team pushes it toward 0; equal teams (after the home-advantage bonus) → 0.5.
    """
    rating_diff = (home_rating + home_advantage) - away_rating
    return float(1.0 / (1.0 + 10.0 ** (-rating_diff / 400.0)))


def actual_home_score(home_goals: int, away_goals: int) -> float:
    if home_goals > away_goals:
        return 1.0
    if home_goals < away_goals:
        return 0.0
    return 0.5


def update_once(
    home_rating: float,
    away_rating: float,
    home_goals: int,
    away_goals: int,
    k: float = K_FACTOR,
    home_advantage: float = HOME_ADVANTAGE,
) -> tuple[float, float]:
    """Return ``(new_home_rating, new_away_rating)`` after one match."""
    expected = expected_home_score(home_rating, away_rating, home_advantage=home_advantage)
    actual = actual_home_score(home_goals, away_goals)
    delta = k * (actual - expected)
    return home_rating + delta, away_rating - delta


def compute_history(
    matches: Iterable[MatchResult],
    starting_rating: float = STARTING_RATING,
    k: float = K_FACTOR,
    home_advantage: float = HOME_ADVANTAGE,
) -> Iterator[EloUpdate]:
    """Yield Elo updates in order, one per match.

    Caller is responsible for sorting ``matches`` chronologically — doing it here
    would force a materialisation the caller may not want.
    """
    ratings: dict[int, float] = {}
    for match in matches:
        home_pre = ratings.get(match.home_team_api_id, starting_rating)
        away_pre = ratings.get(match.away_team_api_id, starting_rating)
        home_post, away_post = update_once(
            home_pre,
            away_pre,
            match.home_goals,
            match.away_goals,
            k=k,
            home_advantage=home_advantage,
        )
        ratings[match.home_team_api_id] = home_post
        ratings[match.away_team_api_id] = away_post
        yield EloUpdate(
            match_api_id=match.match_api_id,
            home_team_api_id=match.home_team_api_id,
            away_team_api_id=match.away_team_api_id,
            home_pre=home_pre,
            away_pre=away_pre,
            home_post=home_post,
            away_post=away_post,
        )

"""Full-season Monte Carlo endpoint.

Given a league + season, run `n_simulations` full-season rollouts using the stored
pre-match predictions (gradient boosting probabilities), and report each team's
title / top-4 / top-6 / relegation probabilities.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from pitchsense.db.models import League, Match, Prediction, Team
from pitchsense.db.session import get_engine
from pitchsense.live.season import DEFAULT_SIMULATIONS, MatchFixture, simulate_season

router = APIRouter(tags=["season"])

MAX_SIMULATIONS = 50_000


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


class TeamOutcomeOut(BaseModel):
    team_api_id: int
    team_name: str
    title_probability: float
    top_4_probability: float
    top_6_probability: float
    relegation_probability: float
    expected_points: float
    median_points: float
    expected_position: float


class SeasonSimulationResponse(BaseModel):
    league_id: int
    league_name: str
    season: str
    n_simulations: int
    n_matches: int
    teams: list[TeamOutcomeOut]


@router.get("/season-simulation", response_model=SeasonSimulationResponse)
def run_season_simulation(
    session: SessionDep,
    league_id: int = Query(..., description="League id (ESD id)"),
    season: str = Query("2015/2016"),
    n_simulations: int = Query(DEFAULT_SIMULATIONS, ge=100, le=MAX_SIMULATIONS),
) -> SeasonSimulationResponse:
    league = session.get(League, league_id)
    if league is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="League not found")

    stmt = (
        select(
            Match.match_api_id,
            Match.home_team_api_id,
            Match.away_team_api_id,
            Prediction.gb_h,
            Prediction.gb_d,
            Prediction.gb_a,
        )
        .join(Prediction, Prediction.match_api_id == Match.match_api_id)
        .where(Match.league_id == league_id)
        .where(Match.season == season)
    )
    rows = session.execute(stmt).all()
    if not rows:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No prediction rows for league {league_id} in {season}",
        )

    fixtures = [
        MatchFixture(
            home_team_api_id=row.home_team_api_id,
            away_team_api_id=row.away_team_api_id,
            home_prob=float(row.gb_h),
            draw_prob=float(row.gb_d),
            away_prob=float(row.gb_a),
        )
        for row in rows
    ]

    result = simulate_season(fixtures, n_simulations=n_simulations)

    team_ids = {outcome.team_api_id for outcome in result.teams}
    team_rows = session.execute(select(Team).where(Team.team_api_id.in_(team_ids))).scalars().all()
    team_names = {team.team_api_id: team.long_name for team in team_rows}

    team_outs = [
        TeamOutcomeOut(
            team_api_id=outcome.team_api_id,
            team_name=team_names.get(outcome.team_api_id, f"team {outcome.team_api_id}"),
            title_probability=outcome.title_probability,
            top_4_probability=outcome.top_4_probability,
            top_6_probability=outcome.top_6_probability,
            relegation_probability=outcome.relegation_probability,
            expected_points=outcome.expected_points,
            median_points=outcome.median_points,
            expected_position=outcome.expected_position,
        )
        for outcome in result.teams
    ]

    return SeasonSimulationResponse(
        league_id=league_id,
        league_name=league.name,
        season=season,
        n_simulations=result.n_simulations,
        n_matches=result.n_matches,
        teams=team_outs,
    )

"""REST endpoints for Elo history and evaluation-lab data.

These support two new frontend views that arrive in the follow-up commit:

- A team page showing how the team's Elo rating evolved across seasons.
- A model-evaluation lab comparing walk-forward metrics across every season.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import date
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from sqlalchemy import select
from sqlalchemy.orm import Session

from pitchsense.db.models import EvaluationRun, Match, Team, TeamElo
from pitchsense.db.session import get_engine

router = APIRouter(tags=["analytics"])


def get_session() -> Iterator[Session]:
    with Session(get_engine()) as session:
        yield session


SessionDep = Annotated[Session, Depends(get_session)]


class EloSnapshot(BaseModel):
    match_api_id: int
    match_date: date
    season: str
    rating: float
    side: str
    opponent_name: str
    opponent_rating: float


class TeamEloHistory(BaseModel):
    team_api_id: int
    team_name: str
    starting_rating: float
    current_rating: float
    peak_rating: float
    history: list[EloSnapshot]


@router.get("/teams/{team_api_id}/elo-history", response_model=TeamEloHistory)
def get_elo_history(
    team_api_id: int,
    session: SessionDep,
    limit: int = Query(200, ge=1, le=2000),
) -> TeamEloHistory:
    team = session.get(Team, team_api_id)
    if team is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Team not found")

    stmt = (
        select(
            TeamElo.match_api_id,
            TeamElo.pre_rating,
            TeamElo.post_rating,
            TeamElo.side,
            Match.match_date,
            Match.season,
            Match.home_team_api_id,
            Match.away_team_api_id,
        )
        .join(Match, Match.match_api_id == TeamElo.match_api_id)
        .where(TeamElo.team_api_id == team_api_id)
        .order_by(Match.match_date, TeamElo.match_api_id)
        .limit(limit)
    )
    rows = session.execute(stmt).all()

    if not rows:
        return TeamEloHistory(
            team_api_id=team_api_id,
            team_name=team.long_name,
            starting_rating=1500.0,
            current_rating=1500.0,
            peak_rating=1500.0,
            history=[],
        )

    opponent_ids = {r.away_team_api_id if r.side == "home" else r.home_team_api_id for r in rows}
    opponents = {
        t.team_api_id: t.long_name
        for t in session.execute(select(Team).where(Team.team_api_id.in_(opponent_ids)))
        .scalars()
        .all()
    }

    opp_rating_rows = session.execute(
        select(TeamElo.match_api_id, TeamElo.team_api_id, TeamElo.pre_rating).where(
            TeamElo.match_api_id.in_({r.match_api_id for r in rows})
        )
    ).all()
    opp_rating_lookup = {(r.match_api_id, r.team_api_id): r.pre_rating for r in opp_rating_rows}

    history: list[EloSnapshot] = []
    for row in rows:
        opponent_id = row.away_team_api_id if row.side == "home" else row.home_team_api_id
        history.append(
            EloSnapshot(
                match_api_id=row.match_api_id,
                match_date=row.match_date,
                season=row.season,
                rating=row.post_rating,
                side=row.side,
                opponent_name=opponents.get(opponent_id, f"team {opponent_id}"),
                opponent_rating=opp_rating_lookup.get((row.match_api_id, opponent_id), 1500.0),
            )
        )

    ratings_over_time = [point.rating for point in history]
    return TeamEloHistory(
        team_api_id=team_api_id,
        team_name=team.long_name,
        starting_rating=rows[0].pre_rating,
        current_rating=ratings_over_time[-1],
        peak_rating=max(ratings_over_time),
        history=history,
    )


class EvaluationSeasonRow(BaseModel):
    model_name: str
    season: str
    n_train: int
    n_test: int
    accuracy: float
    log_loss: float
    brier: float
    precision_macro: float
    recall_macro: float
    f1_macro: float


class EvaluationResponse(BaseModel):
    strategy: str
    rows: list[EvaluationSeasonRow]


@router.get("/evaluation/{strategy}", response_model=EvaluationResponse)
def get_evaluation_results(strategy: str, session: SessionDep) -> EvaluationResponse:
    stmt = (
        select(EvaluationRun)
        .where(EvaluationRun.strategy == strategy)
        .order_by(EvaluationRun.season, EvaluationRun.model_name)
    )
    runs = session.execute(stmt).scalars().all()
    if not runs:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No evaluation rows for strategy {strategy!r}",
        )

    rows = [
        EvaluationSeasonRow(
            model_name=run.model_name,
            season=run.season,
            n_train=run.n_train,
            n_test=run.n_test,
            accuracy=run.accuracy,
            log_loss=run.log_loss,
            brier=run.brier,
            precision_macro=run.precision_macro,
            recall_macro=run.recall_macro,
            f1_macro=run.f1_macro,
        )
        for run in runs
    ]
    return EvaluationResponse(strategy=strategy, rows=rows)

"""Compute Elo ratings for every historical match and load them into PostgreSQL.

Reads matches chronologically, folds them through `pitchsense.ml.elo`, and writes
one row per (match, team) into ``team_elo``. Idempotent via ON CONFLICT DO NOTHING
on the composite primary key; re-run cleanly after changing the Elo parameters by
first truncating ``team_elo`` (left to the caller so a partial run can be resumed).

Usage (from backend/):
    uv run python -m pitchsense.etl.compute_elo
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from typing import cast

from sqlalchemy import Engine, Table, select, text
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pitchsense.db.models import Match, TeamElo
from pitchsense.db.session import get_engine
from pitchsense.etl.load_esd import BATCH_SIZE, batched
from pitchsense.ml.elo import MatchResult, compute_history

logger = logging.getLogger(__name__)


def collect_match_results(engine: Engine) -> list[MatchResult]:
    """Return every match as a MatchResult, sorted chronologically."""
    stmt = select(
        Match.match_api_id,
        Match.home_team_api_id,
        Match.away_team_api_id,
        Match.home_goals,
        Match.away_goals,
    ).order_by(Match.match_date, Match.match_api_id)
    with engine.connect() as connection:
        rows = connection.execute(stmt).all()
    return [
        MatchResult(
            match_api_id=row.match_api_id,
            home_team_api_id=row.home_team_api_id,
            away_team_api_id=row.away_team_api_id,
            home_goals=row.home_goals,
            away_goals=row.away_goals,
        )
        for row in rows
    ]


def build_rows(matches: Sequence[MatchResult]) -> list[dict[str, object]]:
    """Fold matches through the Elo engine, returning one row per (match, team)."""
    rows: list[dict[str, object]] = []
    for update in compute_history(matches):
        rows.append(
            {
                "match_api_id": update.match_api_id,
                "team_api_id": update.home_team_api_id,
                "side": "home",
                "pre_rating": update.home_pre,
                "post_rating": update.home_post,
            }
        )
        rows.append(
            {
                "match_api_id": update.match_api_id,
                "team_api_id": update.away_team_api_id,
                "side": "away",
                "pre_rating": update.away_pre,
                "post_rating": update.away_post,
            }
        )
    return rows


def write_rows(engine: Engine, rows: Sequence[dict[str, object]]) -> int:
    if not rows:
        return 0
    table = cast(Table, TeamElo.__table__)
    inserted = 0
    with engine.begin() as connection:
        for chunk in batched(iter(rows), BATCH_SIZE):
            stmt = (
                pg_insert(table)
                .values(chunk)
                .on_conflict_do_nothing(index_elements=["match_api_id", "team_api_id"])
                .returning(table.c.match_api_id)
            )
            inserted += len(connection.execute(stmt).fetchall())
    return inserted


def compute_and_load(engine: Engine | None = None, *, truncate: bool = False) -> int:
    """Return the number of rows inserted."""
    if engine is None:
        engine = get_engine()

    if truncate:
        with engine.begin() as connection:
            connection.execute(text("DELETE FROM team_elo"))

    logger.info("Loading matches...")
    matches = collect_match_results(engine)
    logger.info("Computing Elo over %d matches", len(matches))
    rows = build_rows(matches)
    logger.info("Writing %d (match, team) rows", len(rows))
    return write_rows(engine, rows)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument(
        "--truncate",
        action="store_true",
        help="Clear existing team_elo rows first (use after changing Elo parameters)",
    )
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    try:
        inserted = compute_and_load(truncate=args.truncate)
    except Exception as error:
        print(f"Elo computation failed: {error}", file=sys.stderr)
        return 1

    print(f"team_elo_rows_inserted={inserted}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

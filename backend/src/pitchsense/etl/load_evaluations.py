"""Load walk-forward evaluation results into the `evaluation_runs` table.

The train script writes `walkforward.csv`; this ETL upserts those rows so the API
can serve them without re-running training.

Usage (from backend/):
    uv run python -m pitchsense.etl.load_evaluations ../data/artifacts/walkforward.csv
"""

from __future__ import annotations

import argparse
import logging
import sys
from collections.abc import Sequence
from pathlib import Path
from typing import cast

import pandas as pd
from sqlalchemy import Engine, Table
from sqlalchemy.dialects.postgresql import insert as pg_insert

from pitchsense.db.models import EvaluationRun
from pitchsense.db.session import get_engine

logger = logging.getLogger(__name__)

STRATEGY = "walk_forward"
REQUIRED_COLUMNS: tuple[str, ...] = (
    "model_name",
    "season",
    "n_train",
    "n_test",
    "accuracy",
    "log_loss",
    "brier",
    "precision_macro",
    "recall_macro",
    "f1_macro",
)


def load_evaluations(csv_path: Path, engine: Engine | None = None) -> int:
    if engine is None:
        engine = get_engine()

    df = pd.read_csv(csv_path)
    missing = [column for column in REQUIRED_COLUMNS if column not in df.columns]
    if missing:
        raise ValueError(f"Walk-forward CSV is missing columns: {missing}")

    df = df.assign(strategy=STRATEGY)
    records = df[list(("strategy", *REQUIRED_COLUMNS))].to_dict(orient="records")
    if not records:
        return 0

    table = cast(Table, EvaluationRun.__table__)
    with engine.begin() as connection:
        stmt = pg_insert(table).values(records)
        update_cols = {
            column: stmt.excluded[column]
            for column in (
                "n_train",
                "n_test",
                "accuracy",
                "log_loss",
                "brier",
                "precision_macro",
                "recall_macro",
                "f1_macro",
            )
        }
        stmt = stmt.on_conflict_do_update(
            index_elements=["strategy", "model_name", "season"],
            set_=update_cols,
        )
        connection.execute(stmt)
    return len(records)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0] if __doc__ else None)
    parser.add_argument("csv", type=Path, help="Path to walkforward.csv")
    parser.add_argument("-v", "--verbose", action="store_true")
    args = parser.parse_args(argv)

    logging.basicConfig(
        level=logging.INFO if args.verbose else logging.WARNING,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
    )

    if not args.csv.is_file():
        print(f"CSV not found: {args.csv}", file=sys.stderr)
        return 1

    n = load_evaluations(args.csv)
    print(f"evaluation_runs_upserted={n}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""Walk-forward validation across historical seasons.

A single train/test split (2015/16) only tells us how the model did on one hold-out
season. Walk-forward evaluation retrains at every season boundary and reports the
model's performance across the whole history:

    train 2008/09              → test 2009/10
    train 2008/09..2009/10     → test 2010/11
    train 2008/09..2010/11     → test 2011/12
    ...                        → ...

Each pass uses an expanding window — the model always sees every match before the
test season and nothing after. The last pass's metrics match what a season-only
split would report; the earlier passes reveal whether the models are consistent or
whether their 2015/16 performance was a lucky draw.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.pipeline import Pipeline

from pitchsense.ml.evaluation import Metrics, evaluate
from pitchsense.ml.features import FEATURE_COLUMNS

logger = logging.getLogger(__name__)

# How many prior seasons must exist before we attempt to train. Below this the
# training set is too small to be informative, so the earliest seasons are skipped.
MIN_PRIOR_SEASONS = 2


@dataclass(frozen=True, slots=True)
class SeasonResult:
    """Metrics for one model on one held-out season."""

    model_name: str
    season: str
    n_train: int
    n_test: int
    metrics: Metrics

    def row(self) -> dict[str, object]:
        return {
            "model_name": self.model_name,
            "season": self.season,
            "n_train": self.n_train,
            "n_test": self.n_test,
            "accuracy": self.metrics.accuracy,
            "log_loss": self.metrics.log_loss,
            "brier": self.metrics.brier,
            "precision_macro": self.metrics.precision_macro,
            "recall_macro": self.metrics.recall_macro,
            "f1_macro": self.metrics.f1_macro,
        }


ModelFactory = Callable[..., Pipeline]


def ordered_seasons(table: pd.DataFrame) -> list[str]:
    return sorted(table["season"].dropna().unique().tolist())


def walk_forward(
    table: pd.DataFrame,
    model_factories: dict[str, ModelFactory],
    min_prior_seasons: int = MIN_PRIOR_SEASONS,
) -> list[SeasonResult]:
    """Fit each model on all seasons before the target and score it on the target season.

    `table` must already have the FEATURE_COLUMNS and an `outcome` column.
    """
    seasons = ordered_seasons(table)
    if len(seasons) <= min_prior_seasons:
        return []

    results: list[SeasonResult] = []
    for i, target in enumerate(seasons):
        if i < min_prior_seasons:
            continue
        train = table[table["season"] < target]
        test = table[table["season"] == target]
        if len(train) == 0 or len(test) == 0:
            continue

        x_train = train[FEATURE_COLUMNS].to_numpy()
        y_train = train["outcome"].to_numpy()
        x_test = test[FEATURE_COLUMNS].to_numpy()
        y_test = test["outcome"].to_numpy()

        for model_name, factory in model_factories.items():
            model = factory()
            model.fit(x_train, y_train)
            y_proba = model.predict_proba(x_test)
            # sklearn may reorder classes based on what appeared in y_train.
            raw_classes = getattr(model, "classes_", [0, 1, 2])
            class_list: list[int] = list(map(int, raw_classes))
            y_proba = _align_to_three_classes(y_proba, class_list)
            metrics = evaluate(y_test, y_proba)
            results.append(
                SeasonResult(
                    model_name=model_name,
                    season=target,
                    n_train=len(train),
                    n_test=len(test),
                    metrics=metrics,
                )
            )
            logger.info(
                "[%s @ %s] n_train=%d n_test=%d acc=%.3f log_loss=%.3f",
                model_name,
                target,
                len(train),
                len(test),
                metrics.accuracy,
                metrics.log_loss,
            )
    return results


def _align_to_three_classes(y_proba: np.ndarray, classes: Sequence[int]) -> np.ndarray:
    """If sklearn only saw a subset of the three classes during fit, pad missing columns.

    Shouldn't happen on real data (every season has wins, draws and away wins), but
    defensive against small synthetic test fixtures.
    """
    classes = list(map(int, classes))
    if classes == [0, 1, 2]:
        return y_proba
    full = np.zeros((y_proba.shape[0], 3))
    for column_index, class_label in enumerate(classes):
        if 0 <= class_label <= 2:
            full[:, class_label] = y_proba[:, column_index]
    return full


def summarise(results: Sequence[SeasonResult]) -> pd.DataFrame:
    """Flatten walk-forward results into a plain DataFrame for CSV export."""
    return pd.DataFrame([r.row() for r in results])

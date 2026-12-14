"""Tests for walk-forward validation and the enhanced evaluation metrics."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from pitchsense.ml.evaluation import (
    brier_score_multiclass,
    calibration_curve_home,
    evaluate,
)
from pitchsense.ml.features import FEATURE_COLUMNS
from pitchsense.ml.models import make_logistic_regression
from pitchsense.ml.walkforward import ordered_seasons, summarise, walk_forward

# ---- enhanced metrics ----------------------------------------------------------------


def test_brier_rewards_calibrated_probabilities() -> None:
    y_true = np.array([0, 1, 2, 0])
    perfect = np.eye(3)[y_true]
    confident_wrong = np.tile([0.0, 0.0, 1.0], (4, 1))

    assert brier_score_multiclass(y_true, perfect) == pytest.approx(0.0)
    assert brier_score_multiclass(y_true, confident_wrong) > 0.5


def test_evaluate_populates_every_field() -> None:
    y_true = np.array([0, 1, 2, 0, 1, 2, 0, 1, 2, 0])
    y_proba = np.full((10, 3), 1.0 / 3)

    metrics = evaluate(y_true, y_proba)

    assert metrics.n_samples == 10
    assert metrics.accuracy == pytest.approx(0.4)  # ties fall to class 0
    assert metrics.brier == pytest.approx(0.6666, abs=1e-3)
    assert 0.0 <= metrics.precision_macro <= 1.0
    assert 0.0 <= metrics.recall_macro <= 1.0
    assert 0.0 <= metrics.f1_macro <= 1.0
    assert len(metrics.confusion_matrix) == 3
    assert len(metrics.calibration) >= 1


def test_calibration_curve_is_monotonic_for_well_calibrated_predictions() -> None:
    rng = np.random.default_rng(0)
    n = 10_000
    # Simulate home-win rates matching the predicted probabilities exactly.
    predicted_home = rng.uniform(0.0, 1.0, size=n)
    is_home_win = rng.binomial(1, predicted_home) == 1
    y_true = np.where(is_home_win, 0, 1)
    probs = np.zeros((n, 3))
    probs[:, 0] = predicted_home
    probs[:, 1] = (1.0 - predicted_home) * 0.5
    probs[:, 2] = (1.0 - predicted_home) * 0.5

    curve = calibration_curve_home(y_true, probs, n_bins=5)

    assert len(curve) == 5
    for point in curve:
        # Within sampling noise, empirical frequency should track the bin center.
        assert abs(point.empirical_rate - point.bin_center) < 0.08


# ---- walk-forward --------------------------------------------------------------------


def _synthetic_table(n_per_season: int = 200, seasons: int = 4) -> pd.DataFrame:
    rng = np.random.default_rng(42)
    rows = []
    for season_index in range(seasons):
        season = f"20{10 + season_index:02d}/20{11 + season_index:02d}"
        for match_index in range(n_per_season):
            features = {col: float(rng.normal()) for col in FEATURE_COLUMNS}
            # Make outcome mildly learnable from the elo_diff feature.
            logit = features["elo_diff"] * 1.0 + float(rng.normal(0, 1))
            if logit > 0.5:
                outcome = 0
            elif logit < -0.5:
                outcome = 2
            else:
                outcome = 1
            rows.append(
                {
                    "match_api_id": season_index * n_per_season + match_index,
                    "season": season,
                    "outcome": outcome,
                    **features,
                }
            )
    return pd.DataFrame(rows)


def test_ordered_seasons_sorts_lexicographically() -> None:
    table = pd.DataFrame({"season": ["2015/2016", "2013/2014", "2014/2015"]})

    assert ordered_seasons(table) == ["2013/2014", "2014/2015", "2015/2016"]


def test_walk_forward_skips_early_seasons_and_evaluates_later_ones() -> None:
    table = _synthetic_table(n_per_season=120, seasons=4)
    factories = {"lr": make_logistic_regression}

    results = walk_forward(table, factories, min_prior_seasons=2)

    # 4 seasons, 2 prior required → evaluate seasons 3 and 4.
    assert len(results) == 2
    test_seasons = sorted({r.season for r in results})
    assert test_seasons == ["2012/2013", "2013/2014"]
    # Training set should grow as we walk forward.
    seasons_to_sizes = {r.season: r.n_train for r in results}
    assert seasons_to_sizes["2013/2014"] > seasons_to_sizes["2012/2013"]


def test_walk_forward_returns_empty_when_too_few_seasons() -> None:
    table = _synthetic_table(n_per_season=50, seasons=2)
    factories = {"lr": make_logistic_regression}

    results = walk_forward(table, factories, min_prior_seasons=2)

    assert results == []


def test_summarise_produces_one_row_per_result() -> None:
    table = _synthetic_table(n_per_season=80, seasons=4)
    results = walk_forward(table, {"lr": make_logistic_regression})

    frame = summarise(results)

    assert set(frame.columns) >= {"model_name", "season", "accuracy", "log_loss", "brier"}
    assert len(frame) == len(results)

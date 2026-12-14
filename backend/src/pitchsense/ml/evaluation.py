"""Evaluation metrics for the three-way match prediction task.

Each `evaluate` call returns:

- `accuracy` — share of matches whose highest-probability class matches the result.
- `log_loss` — negative log-likelihood of the true class. Rewards calibrated
  probabilities and heavily punishes a confident wrong call. Lower is better.
- `brier` — multi-class Brier score: mean squared error between predicted probability
  vectors and one-hot truth vectors. Bounded, symmetric, and well-defined for the
  always-home baseline (unlike log loss, which blows up).
- `precision_macro`, `recall_macro`, `f1_macro` — class-balanced versions of the
  standard classification metrics, computed with `zero_division=0` so a class the
  model never predicts contributes 0 rather than raising.
- `confusion_matrix` — 3x3 array of actual-vs-predicted class counts.
- `calibration` — a list of (predicted probability bin, empirical frequency, count)
  tuples for the home-win class, for reliability plots.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

import numpy as np
from sklearn.metrics import (
    accuracy_score,
    confusion_matrix,
    f1_score,
    log_loss,
    precision_score,
    recall_score,
)

EPSILON: Final = 1e-15
N_CALIBRATION_BINS: Final = 10


@dataclass(frozen=True, slots=True)
class CalibrationPoint:
    bin_center: float
    empirical_rate: float
    n_samples: int


@dataclass(frozen=True, slots=True)
class Metrics:
    accuracy: float
    log_loss: float
    brier: float
    precision_macro: float
    recall_macro: float
    f1_macro: float
    n_samples: int
    confusion_matrix: list[list[int]] = field(default_factory=list)
    calibration: list[CalibrationPoint] = field(default_factory=list)

    def as_dict(self) -> dict[str, object]:
        return {
            "accuracy": self.accuracy,
            "log_loss": self.log_loss,
            "brier": self.brier,
            "precision_macro": self.precision_macro,
            "recall_macro": self.recall_macro,
            "f1_macro": self.f1_macro,
            "n_samples": self.n_samples,
            "confusion_matrix": self.confusion_matrix,
            "calibration": [
                {
                    "bin_center": point.bin_center,
                    "empirical_rate": point.empirical_rate,
                    "n_samples": point.n_samples,
                }
                for point in self.calibration
            ],
        }


def brier_score_multiclass(y_true: np.ndarray, y_proba: np.ndarray) -> float:
    """Mean squared error between one-hot truth and the predicted probability vectors."""
    n_classes = y_proba.shape[1]
    one_hot = np.eye(n_classes)[y_true]
    return float(np.mean(np.sum((y_proba - one_hot) ** 2, axis=1)))


def calibration_curve_home(
    y_true: np.ndarray,
    y_proba: np.ndarray,
    n_bins: int = N_CALIBRATION_BINS,
) -> list[CalibrationPoint]:
    """Bin predicted home-win probability and report the empirical home-win rate per bin."""
    home_probs = y_proba[:, 0]
    is_home_win = (y_true == 0).astype(float)
    bin_edges = np.linspace(0.0, 1.0, n_bins + 1)
    bin_index = np.clip(np.digitize(home_probs, bin_edges[1:-1]), 0, n_bins - 1)

    points: list[CalibrationPoint] = []
    for i in range(n_bins):
        mask = bin_index == i
        n = int(mask.sum())
        if n == 0:
            continue
        points.append(
            CalibrationPoint(
                bin_center=float((bin_edges[i] + bin_edges[i + 1]) / 2),
                empirical_rate=float(is_home_win[mask].mean()),
                n_samples=n,
            )
        )
    return points


def evaluate(y_true: np.ndarray, y_proba: np.ndarray) -> Metrics:
    """Return the full metric suite for one set of predicted probabilities."""
    if y_proba.ndim != 2 or y_proba.shape[1] != 3:
        raise ValueError(f"Expected (n, 3) probability matrix, got shape {y_proba.shape}")
    if y_true.shape[0] != y_proba.shape[0]:
        raise ValueError(
            f"Labels and probabilities length mismatch: {y_true.shape[0]} vs {y_proba.shape[0]}"
        )

    y_pred = np.argmax(y_proba, axis=1)
    acc = float(accuracy_score(y_true, y_pred))
    loss = float(log_loss(y_true, np.clip(y_proba, EPSILON, 1 - EPSILON), labels=[0, 1, 2]))
    brier = brier_score_multiclass(y_true, y_proba)
    precision = float(precision_score(y_true, y_pred, average="macro", zero_division=0))
    recall = float(recall_score(y_true, y_pred, average="macro", zero_division=0))
    f1 = float(f1_score(y_true, y_pred, average="macro", zero_division=0))
    cm = confusion_matrix(y_true, y_pred, labels=[0, 1, 2]).tolist()
    calibration = calibration_curve_home(y_true, y_proba)

    return Metrics(
        accuracy=acc,
        log_loss=loss,
        brier=brier,
        precision_macro=precision,
        recall_macro=recall,
        f1_macro=f1,
        n_samples=int(y_true.shape[0]),
        confusion_matrix=cm,
        calibration=calibration,
    )

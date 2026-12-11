"""Conformal prediction helpers for calibrated verification confidence."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Iterable

from app.schemas import CalibrationSample, VerificationStatusType


@dataclass
class ConformalResult:
    is_calibrated: bool
    alpha: float
    q_hat: float | None
    calibration_size: int
    empirical_coverage: float | None
    scores: list[float]
    prediction_set: list[VerificationStatusType]
    nonconformity_score: float


class ConformalCalibrator:
    def __init__(self, alpha: float = 0.10) -> None:
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be strictly between 0 and 1")
        self.alpha = alpha

    @staticmethod
    def fit_scores(
        samples: Iterable[CalibrationSample],
        alpha: float = 0.10,
    ) -> tuple[float, float, list[float]]:
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be strictly between 0 and 1")
        sample_list = list(samples)
        scores = sorted(max(0.0, min(1.0, s.nonconformity_score)) for s in sample_list)
        if len(scores) < 5:
            raise ValueError("At least 5 calibration samples are required")
        rank = math.ceil((len(scores) + 1) * (1.0 - alpha)) - 1
        rank = max(0, min(len(scores) - 1, rank))
        q_hat = scores[rank]
        coverage = sum(
            1 for s in sample_list
            if s.is_correct and max(0.0, min(1.0, s.nonconformity_score)) <= q_hat
        ) / len(sample_list)
        return q_hat, coverage, scores

    def fit(self, alpha: float, samples: list[CalibrationSample]) -> ConformalResult:
        if not 0.0 < alpha < 1.0:
            raise ValueError("alpha must be strictly between 0 and 1")
        q_hat, coverage, scores = self.fit_scores(samples, alpha)
        self.alpha = alpha
        return ConformalResult(
            is_calibrated=True,
            alpha=alpha,
            q_hat=q_hat,
            calibration_size=len(samples),
            empirical_coverage=coverage,
            scores=scores,
            prediction_set=[],
            nonconformity_score=0.0,
        )

    def predict(
        self,
        nonconformity_score: float,
        q_hat: float | None,
        calibration_size: int,
    ) -> tuple[list[VerificationStatusType], bool]:
        score = max(0.0, min(1.0, float(nonconformity_score)))
        if q_hat is None or calibration_size < 5:
            return ["UNCERTAIN", "UNSUPPORTED"], False
        if score <= q_hat:
            return ["VERIFIED", "UNCERTAIN"], True
        return ["UNCERTAIN", "UNSUPPORTED"], True

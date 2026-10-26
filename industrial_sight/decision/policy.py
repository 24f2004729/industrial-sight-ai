"""Independent decision policy engine with dual-threshold hysteresis and fail-closed safety."""

import math
from typing import Optional
from industrial_sight.config import DecisionConfig
from industrial_sight.schemas import (
    DecisionEnum,
    ReasonCode,
    CapturedFrame,
    PredictionOutput,
    FrameQuality,
)


class DecisionPolicyEngine:
    """Evaluates frame quality and prediction scores to produce deterministic operational decisions."""

    POLICY_VERSION = "v1.0-hysteresis"

    def __init__(self, config: Optional[DecisionConfig] = None):
        self.config = config or DecisionConfig()

    def evaluate(
        self,
        frame_meta: Optional[CapturedFrame],
        prediction: Optional[PredictionOutput],
    ) -> tuple[DecisionEnum, ReasonCode, str]:
        """
        Evaluate frame and model output.
        Returns:
            (decision, reason_code, diagnostic_explanation)
        """
        # Rule 1: Frame quality failure -> Fail closed to REVIEW
        if frame_meta is None or not frame_meta.quality.is_valid:
            reason = (
                frame_meta.quality.reason_code
                if frame_meta and frame_meta.quality.reason_code
                else ReasonCode.FRAME_INVALID
            )
            detail = (
                frame_meta.quality.details
                if frame_meta and frame_meta.quality.details
                else "Frame missing or failed optical quality criteria"
            )
            return DecisionEnum.REVIEW, reason, detail

        # Rule 2: Prediction validity failure -> Fail closed to REVIEW / FAULT (Never silent PASS)
        if prediction is None:
            return (
                DecisionEnum.REVIEW,
                ReasonCode.MODEL_UNAVAILABLE,
                "Model prediction is null; cannot authorize acceptance",
            )

        # Rule 3: Non-finite score check (NaN, Infinity)
        score = prediction.score
        if not math.isfinite(score) or score < 0.0 or score > 1.0:
            return (
                DecisionEnum.REVIEW,
                ReasonCode.MODEL_OUTPUT_INVALID,
                f"Prediction anomaly score is non-finite or out-of-range: {score}",
            )

        # Rule 4: Threshold Evaluation with Dual-Boundary Hysteresis
        if score < self.config.accept_below:
            return (
                DecisionEnum.PASS,
                ReasonCode.SCORE_BELOW_ACCEPTANCE,
                f"Score {score:.4f} is strictly below acceptance threshold {self.config.accept_below:.2f}",
            )
        elif score >= self.config.reject_above:
            return (
                DecisionEnum.REJECT,
                ReasonCode.ANOMALY_ABOVE_THRESHOLD,
                f"Score {score:.4f} exceeds rejection threshold {self.config.reject_above:.2f}",
            )
        else:
            return (
                DecisionEnum.REVIEW,
                ReasonCode.SCORE_IN_REVIEW_BAND,
                f"Score {score:.4f} lies in intermediate review band [{self.config.accept_below:.2f}, {self.config.reject_above:.2f})",
            )

"""Unit tests for the Decision Policy Engine."""

import math
import pytest
from industrial_sight.config import DecisionConfig
from industrial_sight.decision.policy import DecisionPolicyEngine
from industrial_sight.schemas import (
    CapturedFrame,
    FrameQuality,
    PredictionOutput,
    DecisionEnum,
    ReasonCode,
)


@pytest.fixture
def policy_engine():
    config = DecisionConfig(accept_below=0.35, reject_above=0.70)
    return DecisionPolicyEngine(config=config)


@pytest.fixture
def valid_frame():
    return CapturedFrame(
        frame_id="frame-100",
        source_id="test-source",
        captured_at="2026-10-26T12:00:00Z",
        width=640,
        height=480,
        channels=3,
        image_hash="hash-123",
        quality=FrameQuality(is_valid=True),
    )


def test_decision_pass_below_acceptance(policy_engine, valid_frame):
    pred = PredictionOutput(
        label="normal",
        score=0.20,
        threshold=0.70,
        decision=DecisionEnum.PASS,
        reason_code=ReasonCode.SCORE_BELOW_ACCEPTANCE,
    )
    decision, reason, detail = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.PASS
    assert reason == ReasonCode.SCORE_BELOW_ACCEPTANCE


def test_decision_reject_above_threshold(policy_engine, valid_frame):
    pred = PredictionOutput(
        label="suspected_defect",
        score=0.85,
        threshold=0.70,
        decision=DecisionEnum.REJECT,
        reason_code=ReasonCode.ANOMALY_ABOVE_THRESHOLD,
    )
    decision, reason, detail = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.REJECT
    assert reason == ReasonCode.ANOMALY_ABOVE_THRESHOLD


def test_decision_review_in_intermediate_band(policy_engine, valid_frame):
    pred = PredictionOutput(
        label="normal",
        score=0.50,
        threshold=0.70,
        decision=DecisionEnum.REVIEW,
        reason_code=ReasonCode.SCORE_IN_REVIEW_BAND,
    )
    decision, reason, detail = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.REVIEW
    assert reason == ReasonCode.SCORE_IN_REVIEW_BAND


def test_boundary_exact_accept_below(policy_engine, valid_frame):
    # Score exactly equal to accept_below (0.35) should not be PASS, must be REVIEW
    pred = PredictionOutput(
        label="normal",
        score=0.35,
        threshold=0.70,
        decision=DecisionEnum.REVIEW,
        reason_code=ReasonCode.SCORE_IN_REVIEW_BAND,
    )
    decision, reason, _ = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.REVIEW
    assert reason == ReasonCode.SCORE_IN_REVIEW_BAND


def test_boundary_exact_reject_above(policy_engine, valid_frame):
    # Score exactly equal to reject_above (0.70) must be REJECT
    pred = PredictionOutput(
        label="suspected_defect",
        score=0.70,
        threshold=0.70,
        decision=DecisionEnum.REJECT,
        reason_code=ReasonCode.ANOMALY_ABOVE_THRESHOLD,
    )
    decision, reason, _ = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.REJECT
    assert reason == ReasonCode.ANOMALY_ABOVE_THRESHOLD


def test_fail_closed_on_nan_score(policy_engine, valid_frame):
    pred = PredictionOutput(
        label="corrupt",
        score=float("nan"),
        threshold=0.70,
        decision=DecisionEnum.REVIEW,
        reason_code=ReasonCode.MODEL_OUTPUT_INVALID,
    )
    decision, reason, _ = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.REVIEW
    assert reason == ReasonCode.MODEL_OUTPUT_INVALID


def test_fail_closed_on_infinite_score(policy_engine, valid_frame):
    pred = PredictionOutput(
        label="corrupt",
        score=float("inf"),
        threshold=0.70,
        decision=DecisionEnum.REVIEW,
        reason_code=ReasonCode.MODEL_OUTPUT_INVALID,
    )
    decision, reason, _ = policy_engine.evaluate(valid_frame, pred)
    assert decision == DecisionEnum.REVIEW
    assert reason == ReasonCode.MODEL_OUTPUT_INVALID


def test_fail_closed_on_null_prediction(policy_engine, valid_frame):
    decision, reason, _ = policy_engine.evaluate(valid_frame, None)
    assert decision == DecisionEnum.REVIEW
    assert reason == ReasonCode.MODEL_UNAVAILABLE


def test_fail_closed_on_blurry_frame(policy_engine):
    blurry_frame = CapturedFrame(
        frame_id="frame-blurry",
        source_id="test",
        captured_at="2026-10-26T12:00:00Z",
        width=640,
        height=480,
        channels=3,
        image_hash="hash-blur",
        quality=FrameQuality(
            is_valid=False,
            is_blurry=True,
            reason_code=ReasonCode.FRAME_BLURRY,
            details="Laplacian variance low",
        ),
    )
    pred = PredictionOutput(
        label="normal",
        score=0.10,  # Even with low score, optical defect MUST NOT PASS
        threshold=0.70,
        decision=DecisionEnum.PASS,
        reason_code=ReasonCode.SCORE_BELOW_ACCEPTANCE,
    )
    decision, reason, _ = policy_engine.evaluate(blurry_frame, pred)
    assert decision == DecisionEnum.REVIEW
    assert reason == ReasonCode.FRAME_BLURRY

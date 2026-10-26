"""Automated fault injection suite verifying the Section 12.1 Minimum Fault Matrix."""

import math
import tempfile
from pathlib import Path
import pytest

from industrial_sight.config import SystemConfig
from industrial_sight.service import InspectionService
from industrial_sight.control.simulator_adapter import SimulatorControllerAdapter
from industrial_sight.control.state_machine import InspectionStateMachine, StateTransitionError
from industrial_sight.persistence.database import create_db_engine, get_session_factory
from industrial_sight.persistence.repository import InspectionRepository
from industrial_sight.vision.inference import BaseInferenceEngine
from industrial_sight.schemas import (
    ModelMetadata,
    PredictionOutput,
    DecisionEnum,
    ReasonCode,
    ActionVerificationStatus,
    SystemState,
)


class FaultyInferenceEngine(BaseInferenceEngine):
    """Inference engine that raises exceptions or returns corrupted outputs."""

    def __init__(self, mode: str = "exception"):
        self.mode = mode
        self._meta = ModelMetadata(name="FaultyEngine", version="fault-v1", is_mock=True)

    @property
    def metadata(self) -> ModelMetadata:
        return self._meta

    def infer(self, tensor, raw_bgr=None):
        if self.mode == "exception":
            raise RuntimeError("Injected fault: GPU CUDA kernel panic / memory fault")
        elif self.mode == "nan":
            return PredictionOutput(
                label="corrupted",
                score=float("nan"),
                threshold=0.70,
                decision=DecisionEnum.REVIEW,
                reason_code=ReasonCode.MODEL_OUTPUT_INVALID,
            ), 5.0
        elif self.mode == "inf":
            return PredictionOutput(
                label="corrupted",
                score=float("inf"),
                threshold=0.70,
                decision=DecisionEnum.REVIEW,
                reason_code=ReasonCode.MODEL_OUTPUT_INVALID,
            ), 5.0
        raise ValueError("Unknown mode")


@pytest.fixture
def service_env():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "fault_test.db")
        engine = create_db_engine(db_path)
        repo = InspectionRepository(get_session_factory(engine))
        config = SystemConfig()
        controller = SimulatorControllerAdapter()
        service = InspectionService(config=config, controller=controller, repository=repo)
        yield service, controller, repo
        engine.dispose()


# Fault 1: Camera unavailable
def test_fault_camera_unavailable(service_env):
    service, _, _ = service_env
    from industrial_sight.capture.webcam_source import WebcamCaptureSource
    cam = WebcamCaptureSource(device_index=999)
    assert cam.initialize() is False
    frame, meta = cam.capture()
    assert frame is None
    assert meta.quality.is_valid is False
    assert meta.quality.reason_code == ReasonCode.FRAME_INVALID


# Fault 2: Corrupt / Blurry frame rejected
def test_fault_corrupt_frame_rejected(service_env):
    service, controller, _ = service_env
    sess_id = service.start_session(mode="dry_run", source="samples")
    res = service.inspect_file("samples/sample_corrupted.png", session_id=sess_id)
    assert res.quality.is_valid is False
    assert res.prediction.decision == DecisionEnum.REVIEW
    assert res.action is None  # Actuator never moved


# Fault 3: Inference exception -> Safe failure (no PASS fallback)
def test_fault_inference_exception(service_env):
    service, _, _ = service_env
    service.vision_engine = FaultyInferenceEngine(mode="exception")
    sess_id = service.start_session(mode="simulation", source="samples")

    with pytest.raises(RuntimeError) as exc_info:
        service.inspect_file("samples/sample_normal.png", session_id=sess_id)
    assert "Injected fault" in str(exc_info.value)


# Fault 4: NaN / Non-finite score rejected
def test_fault_nan_score_rejected(service_env):
    service, _, _ = service_env
    service.vision_engine = FaultyInferenceEngine(mode="nan")
    sess_id = service.start_session(mode="simulation", source="samples")
    res = service.inspect_file("samples/sample_normal.png", session_id=sess_id)
    assert res.prediction.decision == DecisionEnum.REVIEW
    assert res.prediction.reason_code == ReasonCode.MODEL_OUTPUT_INVALID
    assert res.action is None


# Fault 5: Controller rejection
def test_fault_controller_rejection(service_env):
    service, controller, _ = service_env
    controller.fault_inject_rejection = True
    sess_id = service.start_session(mode="simulation", source="samples")
    res = service.inspect_file("samples/sample_defect.png", session_id=sess_id)
    assert res.action["status"] == "REJECTED"
    assert res.verification["status"] == ActionVerificationStatus.FAILED.value


# Fault 6: Controller timeout yields UNKNOWN (never duplicate blindly)
def test_fault_controller_timeout_yields_unknown(service_env):
    service, controller, _ = service_env
    controller.fault_inject_timeout = True
    sess_id = service.start_session(mode="simulation", source="samples")
    res = service.inspect_file("samples/sample_defect.png", session_id=sess_id)
    assert res.action["status"] == "TIMEOUT"
    assert res.verification["status"] == ActionVerificationStatus.UNKNOWN.value


# Fault 7: Duplicate request prevented by Idempotency
def test_fault_duplicate_request_idempotency(service_env):
    service, controller, _ = service_env
    sess_id = service.start_session(mode="simulation", source="samples")
    idemp_key = "unique-batch-trans-001"

    res1 = service.inspect_file("samples/sample_normal.png", session_id=sess_id, idempotency_key=idemp_key)
    assert res1.action["status"] == "EXECUTED"

    # Resend identical inspection with same idempotency key
    res2 = service.inspect_file("samples/sample_normal.png", session_id=sess_id, idempotency_key=idemp_key)
    assert res2.action["status"] == "IDEMPOTENT_DUPLICATE_IGNORED"


# Fault 8: Safety interlock active blocks command
def test_fault_interlock_open_blocks_actuation(service_env):
    service, controller, _ = service_env
    controller.safety_interlock_open = True
    sess_id = service.start_session(mode="simulation", source="samples")

    # When interlock is open, controller reports not ready, service halts to FAULT
    res = service.inspect_file("samples/sample_normal.png", session_id=sess_id)
    assert res.action is None  # Blocked
    assert service.state_machine.current_state == SystemState.FAULT
    reason, detail = service.state_machine.fault_info
    assert reason == ReasonCode.CONTROLLER_NOT_READY


# Fault 9: Model/Config mismatch threshold constraint
def test_fault_invalid_config_threshold():
    from industrial_sight.config import DecisionConfig
    with pytest.raises(ValueError) as exc_info:
        # accept_below > reject_above is an illegal boundary condition
        DecisionConfig(accept_below=0.85, reject_above=0.30)
    assert "cannot be greater than" in str(exc_info.value)

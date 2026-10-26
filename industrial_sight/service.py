"""Core industrial inspection service orchestrating capture, vision, policy, control, and persistence."""

import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Dict, Any
import numpy as np

from industrial_sight.config import SystemConfig, load_config
from industrial_sight.capture.base import BaseCaptureSource, compute_image_hash
from industrial_sight.capture.file_source import FileImageSource
from industrial_sight.vision.preprocess import preprocess_image
from industrial_sight.vision.inference import (
    BaseInferenceEngine,
    PyTorchAnomalyInferenceEngine,
    ClassicalCVInferenceEngine,
)
from industrial_sight.decision.policy import DecisionPolicyEngine
from industrial_sight.control.base_adapter import BaseControllerAdapter
from industrial_sight.control.simulator_adapter import SimulatorControllerAdapter
from industrial_sight.control.ros2_adapter import ROS2ControllerAdapter
from industrial_sight.control.state_machine import InspectionStateMachine
from industrial_sight.verification.verifier import ActionOutcomeVerifier
from industrial_sight.persistence.database import create_db_engine, get_session_factory
from industrial_sight.persistence.repository import InspectionRepository
from industrial_sight.observability.logging_config import get_logger
from industrial_sight.observability.metrics import GLOBAL_METRICS, MetricsTracker
from industrial_sight.schemas import (
    InspectionResult,
    CapturedFrame,
    ControlCommand,
    ControlResponse,
    VerificationResult,
    DecisionEnum,
    ReasonCode,
    SystemState,
    TimingBreakdown,
    ActionVerificationStatus,
)


class InspectionService:
    """Unified service coordinator managing the end-to-end industrial inspection cycle."""

    def __init__(
        self,
        config: Optional[SystemConfig] = None,
        inference_engine: Optional[BaseInferenceEngine] = None,
        controller: Optional[BaseControllerAdapter] = None,
        repository: Optional[InspectionRepository] = None,
        metrics: Optional[MetricsTracker] = None,
    ):
        self.config = config or load_config()
        self.logger = get_logger("service")

        # Persistence
        if repository:
            self.repo = repository
        else:
            engine = create_db_engine(self.config.storage.sqlite_path)
            self.repo = InspectionRepository(get_session_factory(engine))

        # Metrics
        self.metrics = metrics or GLOBAL_METRICS

        # Vision engine
        if inference_engine:
            self.vision_engine = inference_engine
        elif self.config.vision.model_type == "classical_cv":
            self.vision_engine = ClassicalCVInferenceEngine()
        else:
            self.vision_engine = PyTorchAnomalyInferenceEngine(
                model_path=self.config.vision.model_path,
                device=self.config.vision.device,
            )

        # Decision policy
        self.policy_engine = DecisionPolicyEngine(self.config.decision)

        # Controller adapter
        if controller:
            self.controller = controller
        elif self.config.control.adapter == "ros2":
            self.controller = ROS2ControllerAdapter()
        else:
            self.controller = SimulatorControllerAdapter(
                physical_actuation_enabled=self.config.control.physical_actuation_enabled
            )

        # Action verifier
        self.verifier = ActionOutcomeVerifier(self.controller)

        # Capture sources
        self.file_source = FileImageSource(
            blur_threshold=self.config.camera.blur_threshold,
            min_brightness=self.config.camera.min_brightness,
            max_brightness=self.config.camera.max_brightness,
        )
        self.file_source.initialize()

        # State machine
        self.state_machine = InspectionStateMachine(initial_state=SystemState.READY)

    def start_session(self, mode: Optional[str] = None, source: Optional[str] = None) -> str:
        s_mode = mode or self.config.app.mode
        s_source = source or self.config.camera.source
        session_id = self.repo.start_session(mode=s_mode, source=s_source, config_version="v1.0")
        self.logger.info(f"Started inspection session {session_id} in {s_mode} mode")
        return session_id

    def end_session(self, session_id: str, status: str = "COMPLETED") -> None:
        self.repo.end_session(session_id, status=status)
        self.logger.info(f"Ended inspection session {session_id} with status {status}")

    def inspect_file(
        self,
        file_path: str,
        session_id: str,
        idempotency_key: Optional[str] = None,
    ) -> InspectionResult:
        """Run complete closed-loop inspection on a disk image file."""
        t_start = time.perf_counter()
        t_capture_start = time.perf_counter()

        # 1. State: READY -> CAPTURE
        if self.state_machine.current_state == SystemState.FAULT:
            raise RuntimeError(f"Cannot inspect: System is in FAULT state ({self.state_machine.fault_info})")

        self.state_machine.transition_to(SystemState.CAPTURE)

        # 2. Acquire & Validate Frame
        self.file_source.set_target_file(file_path)
        raw_img, frame_meta = self.file_source.capture()
        t_capture = (time.perf_counter() - t_capture_start) * 1000.0

        return self._process_frame(
            raw_img=raw_img,
            frame_meta=frame_meta,
            session_id=session_id,
            t_capture_ms=t_capture,
            t_start=t_start,
            idempotency_key=idempotency_key,
        )

    def inspect_frame_buffer(
        self,
        raw_bgr: np.ndarray,
        source_id: str,
        session_id: str,
        idempotency_key: Optional[str] = None,
    ) -> InspectionResult:
        """Run complete closed-loop inspection on a live or in-memory frame buffer."""
        t_start = time.perf_counter()
        t_capture_start = time.perf_counter()

        if self.state_machine.current_state == SystemState.FAULT:
            raise RuntimeError(f"Cannot inspect: System is in FAULT state ({self.state_machine.fault_info})")

        self.state_machine.transition_to(SystemState.CAPTURE)

        from industrial_sight.capture.base import validate_frame_quality
        quality = validate_frame_quality(
            raw_bgr,
            blur_threshold=self.config.camera.blur_threshold,
            min_brightness=self.config.camera.min_brightness,
            max_brightness=self.config.camera.max_brightness,
        )
        img_hash = compute_image_hash(raw_bgr)
        now = datetime.now(timezone.utc).isoformat()
        frame_meta = CapturedFrame(
            frame_id=f"frame-{uuid.uuid4().hex[:12]}",
            source_id=source_id,
            captured_at=now,
            width=raw_bgr.shape[1] if raw_bgr is not None and len(raw_bgr.shape) == 3 else 0,
            height=raw_bgr.shape[0] if raw_bgr is not None and len(raw_bgr.shape) == 3 else 0,
            channels=raw_bgr.shape[2] if raw_bgr is not None and len(raw_bgr.shape) == 3 else 0,
            image_hash=img_hash,
            quality=quality,
        )
        t_capture = (time.perf_counter() - t_capture_start) * 1000.0

        return self._process_frame(
            raw_img=raw_bgr,
            frame_meta=frame_meta,
            session_id=session_id,
            t_capture_ms=t_capture,
            t_start=t_start,
            idempotency_key=idempotency_key,
        )

    def _process_frame(
        self,
        raw_img: Optional[np.ndarray],
        frame_meta: CapturedFrame,
        session_id: str,
        t_capture_ms: float,
        t_start: float,
        idempotency_key: Optional[str] = None,
    ) -> InspectionResult:
        inspection_id = f"insp-{uuid.uuid4().hex[:12]}"
        idemp = idempotency_key or f"idemp-{inspection_id}"

        # Check optical quality failure: fail closed to REVIEW
        if not frame_meta.quality.is_valid:
            self.state_machine.transition_to(SystemState.REVIEW)
            dec, reason, detail = self.policy_engine.evaluate(frame_meta, None)
            total_ms = (time.perf_counter() - t_start) * 1000.0
            timings = TimingBreakdown(
                capture=round(t_capture_ms, 2),
                total=round(total_ms, 2),
            )
            from industrial_sight.schemas import PredictionOutput
            pred = PredictionOutput(
                label="invalid_frame",
                score=1.0,
                threshold=self.config.decision.reject_above,
                decision=DecisionEnum.REVIEW,
                reason_code=reason,
            )
            result = InspectionResult(
                inspection_id=inspection_id,
                session_id=session_id,
                captured_at=frame_meta.captured_at,
                source_id=frame_meta.source_id,
                image_hash=frame_meta.image_hash,
                quality=frame_meta.quality,
                model=self.vision_engine.metadata,
                prediction=pred,
                timing_ms=timings,
                status="completed_review",
            )
            self.repo.record_inspection(result)
            self.metrics.record_inspection(
                decision="REVIEW",
                latencies={"capture": t_capture_ms, "total": total_ms},
            )
            self.state_machine.transition_to(SystemState.READY)
            return result

        # 3. State: CAPTURE -> INFER
        self.state_machine.transition_to(SystemState.INFER)
        tensor, t_prep = preprocess_image(raw_img, normalize_imagenet=False)
        pred, t_inf = self.vision_engine.infer(tensor, raw_bgr=raw_img)

        # 4. State: INFER -> DECIDE
        self.state_machine.transition_to(SystemState.DECIDE)
        t_dec_start = time.perf_counter()
        decision, reason, detail = self.policy_engine.evaluate(frame_meta, pred)
        t_dec = (time.perf_counter() - t_dec_start) * 1000.0

        # Update prediction with authoritative policy decision
        pred.decision = decision
        pred.reason_code = reason

        # 5. Closed-Loop Control & Verification
        action_dict = None
        ver_dict = None
        t_act = 0.0
        t_ver = 0.0

        if decision in (DecisionEnum.PASS, DecisionEnum.REJECT):
            # Verify controller readiness and safety gate
            if not self.controller.is_ready():
                self.state_machine.transition_to(
                    SystemState.FAULT,
                    reason=ReasonCode.CONTROLLER_NOT_READY,
                    detail="Actuator controller not ready or interlock open",
                )
                self.logger.error("Controller not ready; blocking sort command")
            else:
                self.state_machine.transition_to(SystemState.ACTUATE)
                t_act_start = time.perf_counter()
                cmd_id = f"cmd-{uuid.uuid4().hex[:12]}"
                cmd_action = "ROUTE_PASS" if decision == DecisionEnum.PASS else "ROUTE_REJECT"
                cmd = ControlCommand(
                    command_id=cmd_id,
                    inspection_id=inspection_id,
                    idempotency_key=idemp,
                    action=cmd_action,
                    timestamp=datetime.now(timezone.utc).isoformat(),
                )
                response = self.controller.execute(cmd, idempotency_key=idemp)
                t_act = (time.perf_counter() - t_act_start) * 1000.0

                action_dict = {
                    "command_id": cmd.command_id,
                    "command": cmd.action,
                    "idempotency_key": idemp,
                    "status": response.status,
                    "controller_ref": response.controller_ref,
                }

                # 6. Verification
                self.state_machine.transition_to(SystemState.VERIFY)
                t_ver_start = time.perf_counter()
                v_res = self.verifier.verify_action(cmd.command_id, response)
                t_ver = (time.perf_counter() - t_ver_start) * 1000.0

                ver_dict = {
                    "status": v_res.status.value,
                    "evidence": v_res.evidence,
                    "latency_ms": round(t_ver, 2),
                    "verified_at": v_res.verified_at,
                }

                self.state_machine.transition_to(SystemState.COMPLETE)
        else:
            # Intermediate REVIEW band: Divert to review bin without actuation
            self.state_machine.transition_to(SystemState.REVIEW)

        t_total = (time.perf_counter() - t_start) * 1000.0
        timings = TimingBreakdown(
            capture=round(t_capture_ms, 2),
            preprocess=round(t_prep, 2),
            inference=round(t_inf, 2),
            decision=round(t_dec, 2),
            action=round(t_act, 2),
            verification=round(t_ver, 2),
            total_before_control=round(t_capture_ms + t_prep + t_inf + t_dec, 2),
            total=round(t_total, 2),
        )

        res = InspectionResult(
            inspection_id=inspection_id,
            session_id=session_id,
            captured_at=frame_meta.captured_at,
            source_id=frame_meta.source_id,
            image_hash=frame_meta.image_hash,
            quality=frame_meta.quality,
            model=self.vision_engine.metadata,
            prediction=pred,
            timing_ms=timings,
            status="complete",
            action=action_dict,
            verification=ver_dict,
        )

        # 7. Persistence & Observability
        self.repo.record_inspection(res)
        self.metrics.record_inspection(
            decision=decision.value,
            latencies={
                "capture": t_capture_ms,
                "preprocess": t_prep,
                "inference": t_inf,
                "decision": t_dec,
                "action": t_act,
                "verification": t_ver,
                "total": t_total,
            },
            action_status=action_dict.get("status") if action_dict else None,
            verification_status=ver_dict.get("status") if ver_dict else None,
        )

        # Transition back to READY for next cycle
        if self.state_machine.current_state in (SystemState.COMPLETE, SystemState.REVIEW):
            self.state_machine.transition_to(SystemState.READY)

        return res

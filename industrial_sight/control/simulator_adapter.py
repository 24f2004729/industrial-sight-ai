"""Deterministic closed-loop simulation controller with idempotency defense."""

import time
from datetime import datetime, timezone
from typing import Dict, Optional, Any
from threading import Lock

from industrial_sight.control.base_adapter import BaseControllerAdapter
from industrial_sight.schemas import (
    ControlCommand,
    ControlResponse,
    VerificationResult,
    ActionVerificationStatus,
    ReasonCode,
)


class SimulatorControllerAdapter(BaseControllerAdapter):
    """
    Deterministic simulator representing a high-speed pneumatic diverter / sorting chute.
    Guarantees idempotency and simulates physical sensor verification.
    """

    def __init__(self, physical_actuation_enabled: bool = False):
        super().__init__(name="DeterministicSorterSimulator")
        self.physical_actuation_enabled = physical_actuation_enabled
        self._lock = Lock()

        # Simulated physical state
        self._current_chute: str = "NEUTRAL"
        self._command_history: Dict[str, Dict[str, Any]] = {}
        self._idempotency_registry: Dict[str, str] = {}  # idempotency_key -> command_id

        # Fault injection toggles for reliability testing
        self.fault_inject_timeout: bool = False
        self.fault_inject_rejection: bool = False
        self.fault_inject_verification_failure: bool = False
        self.safety_interlock_open: bool = False
        self.is_stopped: bool = False

    def is_ready(self) -> bool:
        """Controller is ready only when not stopped and safety interlocks are intact."""
        with self._lock:
            if self.is_stopped:
                return False
            if self.safety_interlock_open:
                return False
            return True

    def execute(
        self,
        command: ControlCommand,
        idempotency_key: str,
        timeout_s: float = 2.0,
    ) -> ControlResponse:
        t0 = time.perf_counter()
        with self._lock:
            # 1. Check Safety Interlock
            if self.safety_interlock_open:
                return ControlResponse(
                    command_id=command.command_id,
                    accepted=False,
                    status="REJECTED",
                    reason="Safety interlock open; physical/simulated movement prohibited"
                )

            # 2. Check Software Stop
            if self.is_stopped:
                return ControlResponse(
                    command_id=command.command_id,
                    accepted=False,
                    status="REJECTED",
                    reason="Controller is in software STOP state"
                )

            # 3. Idempotency Check: Protect against duplicate network dispatch
            if idempotency_key in self._idempotency_registry:
                prior_cmd_id = self._idempotency_registry[idempotency_key]
                prior_record = self._command_history[prior_cmd_id]
                return ControlResponse(
                    command_id=command.command_id,
                    accepted=True,
                    status="IDEMPOTENT_DUPLICATE_IGNORED",
                    controller_ref=f"sim-actuator-{prior_cmd_id}",
                    reason=f"Idempotency match: Action already executed under {prior_cmd_id}"
                )

            # 4. Fault Injection: Rejection
            if self.fault_inject_rejection:
                return ControlResponse(
                    command_id=command.command_id,
                    accepted=False,
                    status="REJECTED",
                    reason="Injected fault: Actuator pressure lost"
                )

            # 5. Fault Injection: Timeout
            if self.fault_inject_timeout:
                return ControlResponse(
                    command_id=command.command_id,
                    accepted=False,
                    status="TIMEOUT",
                    reason="Injected fault: Actuator communication timed out"
                )

            # 6. Normal Simulated Actuation
            target_chute = (
                "CHUTE_PASS" if "PASS" in command.action else (
                    "CHUTE_REJECT" if "REJECT" in command.action else "HOLD_BIN"
                )
            )
            self._current_chute = target_chute
            controller_ref = f"sim-chute-{command.command_id[:8]}"

            # Record execution in history
            self._idempotency_registry[idempotency_key] = command.command_id
            self._command_history[command.command_id] = {
                "command": command,
                "target_chute": target_chute,
                "executed_at": datetime.now(timezone.utc).isoformat(),
                "status": "EXECUTED",
                "simulated": not self.physical_actuation_enabled,
            }

            return ControlResponse(
                command_id=command.command_id,
                accepted=True,
                status="EXECUTED",
                controller_ref=controller_ref,
                reason="Simulated diverter actuated successfully"
            )

    def verify(self, command_id: str, timeout_s: float = 2.0) -> VerificationResult:
        t0 = time.perf_counter()
        timestamp = datetime.now(timezone.utc).isoformat()

        with self._lock:
            # Fault Injection: Verification failure
            if self.fault_inject_verification_failure:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return VerificationResult(
                    action_id=command_id,
                    status=ActionVerificationStatus.FAILED,
                    evidence="Injected fault: Optical sensor reported item drop mismatch",
                    latency_ms=round(elapsed_ms, 2),
                    verified_at=timestamp
                )

            # Fault Injection: Timeout -> Returns UNKNOWN (critical safety rule: never blind retry)
            if self.fault_inject_timeout:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return VerificationResult(
                    action_id=command_id,
                    status=ActionVerificationStatus.UNKNOWN,
                    evidence="Verification sensor query timed out; outcome unknown",
                    latency_ms=round(elapsed_ms, 2),
                    verified_at=timestamp
                )

            if command_id not in self._command_history:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return VerificationResult(
                    action_id=command_id,
                    status=ActionVerificationStatus.FAILED,
                    evidence=f"No command record found for ID {command_id}",
                    latency_ms=round(elapsed_ms, 2),
                    verified_at=timestamp
                )

            cmd_info = self._command_history[command_id]
            expected_chute = cmd_info["target_chute"]

            # Independent sensor verification: verify physical sensor matches commanded chute
            if self._current_chute == expected_chute:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return VerificationResult(
                    action_id=command_id,
                    status=ActionVerificationStatus.CONFIRMED,
                    evidence=f"Sensor confirmed item arrival in {expected_chute}",
                    latency_ms=round(elapsed_ms, 2),
                    verified_at=timestamp
                )
            else:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                return VerificationResult(
                    action_id=command_id,
                    status=ActionVerificationStatus.FAILED,
                    evidence=f"Sensor mismatch: Diverter at {self._current_chute}, expected {expected_chute}",
                    latency_ms=round(elapsed_ms, 2),
                    verified_at=timestamp
                )

    def stop(self, reason: str) -> bool:
        with self._lock:
            self.is_stopped = True
            self._current_chute = "NEUTRAL"
            return True

    def reset(self) -> bool:
        """Reset stopped or faulted controller state."""
        with self._lock:
            self.is_stopped = False
            self.safety_interlock_open = False
            self.fault_inject_timeout = False
            self.fault_inject_rejection = False
            self.fault_inject_verification_failure = False
            self._current_chute = "NEUTRAL"
            return True

"""Action outcome verifier adhering to fail-safe industrial reconciliation."""

import time
from datetime import datetime, timezone
from typing import Optional
from industrial_sight.control.base_adapter import BaseControllerAdapter
from industrial_sight.schemas import (
    ControlResponse,
    VerificationResult,
    ActionVerificationStatus,
)


class ActionOutcomeVerifier:
    """Verifies that commanded physical/simulated sorting actions succeeded."""

    def __init__(self, controller: BaseControllerAdapter):
        self.controller = controller

    def verify_action(
        self,
        command_id: str,
        response: ControlResponse,
        timeout_s: float = 2.0,
    ) -> VerificationResult:
        """
        Verify physical/simulated outcome.
        If response timed out or was rejected, outcome cannot be confirmed.
        """
        timestamp = datetime.now(timezone.utc).isoformat()

        # If status was TIMEOUT during command submission, outcome is UNKNOWN (Critical safety rule: never blind retry)
        if response.status == "TIMEOUT":
            return VerificationResult(
                action_id=command_id,
                status=ActionVerificationStatus.UNKNOWN,
                evidence="Controller timed out during command submission; physical state unconfirmed",
                latency_ms=0.0,
                verified_at=timestamp,
            )

        # If the command was rejected outright, verification fails
        if not response.accepted:
            return VerificationResult(
                action_id=command_id,
                status=ActionVerificationStatus.FAILED,
                evidence=f"Action not accepted by controller: {response.reason}",
                latency_ms=0.0,
                verified_at=timestamp,
            )

        # Query controller sensor/feedback verification
        return self.controller.verify(command_id, timeout_s=timeout_s)

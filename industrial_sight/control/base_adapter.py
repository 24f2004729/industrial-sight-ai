"""Abstract controller adapter contract for closed-loop industrial actuation."""

from abc import ABC, abstractmethod
from typing import Optional
from industrial_sight.schemas import ControlCommand, ControlResponse, VerificationResult


class BaseControllerAdapter(ABC):
    """Abstract interface for all control actuators (Simulator, PLC, ROS 2, Servo)."""

    def __init__(self, name: str):
        self.name = name

    @abstractmethod
    def is_ready(self) -> bool:
        """Check controller hardware communication and safety interlock state."""
        pass

    @abstractmethod
    def execute(
        self,
        command: ControlCommand,
        idempotency_key: str,
        timeout_s: float = 2.0,
    ) -> ControlResponse:
        """
        Dispatch a validated sorting or diverter command.
        Must enforce idempotency and bounded timeout.
        """
        pass

    @abstractmethod
    def verify(self, command_id: str, timeout_s: float = 2.0) -> VerificationResult:
        """
        Confirm whether the commanded physical/simulated action was actually achieved.
        Must return CONFIRMED, FAILED, or UNKNOWN.
        """
        pass

    @abstractmethod
    def stop(self, reason: str) -> bool:
        """Device-specific software stop (NOT a hardware E-Stop replacement)."""
        pass

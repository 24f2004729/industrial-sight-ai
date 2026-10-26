"""Optional ROS 2 control adapter stub with environment availability checks."""

from typing import Optional
from industrial_sight.control.base_adapter import BaseControllerAdapter
from industrial_sight.schemas import ControlCommand, ControlResponse, VerificationResult, ActionVerificationStatus

# Check if ROS 2 Python client is installed in current environment
try:
    import rclpy
    from rclpy.node import Node
    ROS2_AVAILABLE = True
except ImportError:
    ROS2_AVAILABLE = False


class ROS2ControllerAdapter(BaseControllerAdapter):
    """
    Adapter for industrial robot control over ROS 2 topics/actions.
    Adheres strictly to the safety rule: only enabled when genuine ROS 2 runtime exists.
    """

    def __init__(self, node_name: str = "industrial_sight_controller_adapter"):
        super().__init__(name="ROS2ControllerAdapter")
        self.node_name = node_name
        self.ros2_available = ROS2_AVAILABLE
        self._is_active = False

    def is_ready(self) -> bool:
        """Returns True only if ROS 2 middleware is genuinely installed and configured."""
        if not self.ros2_available:
            return False
        return self._is_active

    def execute(
        self,
        command: ControlCommand,
        idempotency_key: str,
        timeout_s: float = 2.0,
    ) -> ControlResponse:
        if not self.ros2_available:
            return ControlResponse(
                command_id=command.command_id,
                accepted=False,
                status="REJECTED",
                reason="ROS 2 (rclpy) is not installed or available on this platform",
            )
        return ControlResponse(
            command_id=command.command_id,
            accepted=False,
            status="REJECTED",
            reason="ROS 2 physical bridge requires hardware safety review and specific node configuration",
        )

    def verify(self, command_id: str, timeout_s: float = 2.0) -> VerificationResult:
        return VerificationResult(
            action_id=command_id,
            status=ActionVerificationStatus.FAILED,
            evidence="ROS 2 hardware verification not available without physical robotic arm feedback",
            latency_ms=0.0,
            verified_at="",
        )

    def stop(self, reason: str) -> bool:
        return True

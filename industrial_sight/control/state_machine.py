"""Deterministic 8-state inspection lifecycle finite state machine."""

from typing import Set, Dict, Optional
from industrial_sight.schemas import SystemState, ReasonCode


class StateTransitionError(Exception):
    """Raised when an illegal state transition is attempted."""
    pass


class InspectionStateMachine:
    """
    Enforces deterministic state transitions for the industrial inspection loop:
    IDLE -> READY -> CAPTURE -> INFER -> DECIDE -> ACTUATE -> VERIFY -> COMPLETE
    with explicit branches for REVIEW and FAULT.
    """

    ALLOWED_TRANSITIONS: Dict[SystemState, Set[SystemState]] = {
        SystemState.IDLE: {SystemState.READY, SystemState.FAULT},
        SystemState.READY: {SystemState.CAPTURE, SystemState.IDLE, SystemState.FAULT},
        SystemState.CAPTURE: {SystemState.INFER, SystemState.FAULT, SystemState.REVIEW},
        SystemState.INFER: {SystemState.DECIDE, SystemState.FAULT},
        SystemState.DECIDE: {SystemState.ACTUATE, SystemState.REVIEW, SystemState.FAULT},
        SystemState.ACTUATE: {SystemState.VERIFY, SystemState.FAULT},
        SystemState.VERIFY: {SystemState.COMPLETE, SystemState.FAULT},
        SystemState.COMPLETE: {SystemState.READY, SystemState.IDLE},
        SystemState.REVIEW: {SystemState.READY, SystemState.FAULT, SystemState.IDLE},
        SystemState.FAULT: {SystemState.IDLE, SystemState.READY},
    }

    def __init__(self, initial_state: SystemState = SystemState.IDLE):
        self._state = initial_state
        self._fault_reason: Optional[ReasonCode] = None
        self._fault_detail: Optional[str] = None
        self._transition_history = [initial_state]

    @property
    def current_state(self) -> SystemState:
        return self._state

    @property
    def fault_info(self) -> tuple[Optional[ReasonCode], Optional[str]]:
        return self._fault_reason, self._fault_detail

    def transition_to(
        self,
        new_state: SystemState,
        reason: Optional[ReasonCode] = None,
        detail: Optional[str] = None,
    ) -> SystemState:
        """Attempt transition to new_state; validates against state graph."""
        allowed = self.ALLOWED_TRANSITIONS.get(self._state, set())
        if new_state not in allowed:
            raise StateTransitionError(
                f"Illegal state transition attempted from {self._state.value} to {new_state.value}. "
                f"Permitted targets: {[s.value for s in allowed]}"
            )

        if new_state == SystemState.FAULT:
            self._fault_reason = reason or ReasonCode.UNKNOWN_ERROR
            self._fault_detail = detail or "System entered FAULT state"

        self._state = new_state
        self._transition_history.append(new_state)
        return self._state

    def reset_fault(self, target_state: SystemState = SystemState.READY) -> SystemState:
        """Clear active fault if in FAULT state and transition to target."""
        if self._state != SystemState.FAULT:
            raise StateTransitionError(f"Cannot reset fault when in state {self._state.value}")
        self._fault_reason = None
        self._fault_detail = None
        return self.transition_to(target_state)

    def get_history(self) -> list[SystemState]:
        return list(self._transition_history)

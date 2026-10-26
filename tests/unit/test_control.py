"""Unit tests for the Closed-Loop Control, State Machine, and Verification."""

import pytest
from industrial_sight.control.state_machine import InspectionStateMachine, StateTransitionError
from industrial_sight.control.simulator_adapter import SimulatorControllerAdapter
from industrial_sight.verification.verifier import ActionOutcomeVerifier
from industrial_sight.schemas import (
    SystemState,
    ControlCommand,
    ReasonCode,
    ActionVerificationStatus,
)


def test_state_machine_happy_path():
    sm = InspectionStateMachine(initial_state=SystemState.IDLE)
    assert sm.current_state == SystemState.IDLE

    assert sm.transition_to(SystemState.READY) == SystemState.READY
    assert sm.transition_to(SystemState.CAPTURE) == SystemState.CAPTURE
    assert sm.transition_to(SystemState.INFER) == SystemState.INFER
    assert sm.transition_to(SystemState.DECIDE) == SystemState.DECIDE
    assert sm.transition_to(SystemState.ACTUATE) == SystemState.ACTUATE
    assert sm.transition_to(SystemState.VERIFY) == SystemState.VERIFY
    assert sm.transition_to(SystemState.COMPLETE) == SystemState.COMPLETE
    assert sm.transition_to(SystemState.READY) == SystemState.READY


def test_state_machine_illegal_transition():
    sm = InspectionStateMachine(initial_state=SystemState.IDLE)
    with pytest.raises(StateTransitionError):
        sm.transition_to(SystemState.ACTUATE)  # Cannot jump straight from IDLE to ACTUATE


def test_state_machine_fault_and_reset():
    sm = InspectionStateMachine(initial_state=SystemState.CAPTURE)
    sm.transition_to(SystemState.FAULT, reason=ReasonCode.FRAME_INVALID, detail="Sensor corrupt")
    assert sm.current_state == SystemState.FAULT
    reason, detail = sm.fault_info
    assert reason == ReasonCode.FRAME_INVALID

    # Reset back to READY
    sm.reset_fault(SystemState.READY)
    assert sm.current_state == SystemState.READY


def test_simulator_idempotency_prevents_duplicate_movement():
    sim = SimulatorControllerAdapter(physical_actuation_enabled=False)
    assert sim.is_ready() is True

    cmd1 = ControlCommand(
        command_id="cmd-1",
        inspection_id="insp-100",
        idempotency_key="idemp-key-unique-123",
        action="ROUTE_REJECT",
        timestamp="2026-10-26T12:00:00Z"
    )

    resp1 = sim.execute(cmd1, idempotency_key=cmd1.idempotency_key)
    assert resp1.accepted is True
    assert resp1.status == "EXECUTED"

    # Resend command with identical idempotency_key
    cmd2 = ControlCommand(
        command_id="cmd-2",
        inspection_id="insp-100",
        idempotency_key="idemp-key-unique-123",
        action="ROUTE_REJECT",
        timestamp="2026-10-26T12:00:01Z"
    )
    resp2 = sim.execute(cmd2, idempotency_key=cmd2.idempotency_key)
    assert resp2.accepted is True
    assert resp2.status == "IDEMPOTENT_DUPLICATE_IGNORED"


def test_action_verifier_confirmed_flow():
    sim = SimulatorControllerAdapter(physical_actuation_enabled=False)
    verifier = ActionOutcomeVerifier(sim)

    cmd = ControlCommand(
        command_id="cmd-verify-1",
        inspection_id="insp-200",
        idempotency_key="idemp-verify-1",
        action="ROUTE_PASS",
        timestamp="2026-10-26T12:00:00Z"
    )
    resp = sim.execute(cmd, idempotency_key=cmd.idempotency_key)
    v_res = verifier.verify_action(cmd.command_id, resp)

    assert v_res.status == ActionVerificationStatus.CONFIRMED
    assert "Sensor confirmed" in v_res.evidence


def test_action_verifier_timeout_yields_unknown_status():
    sim = SimulatorControllerAdapter(physical_actuation_enabled=False)
    sim.fault_inject_timeout = True
    verifier = ActionOutcomeVerifier(sim)

    cmd = ControlCommand(
        command_id="cmd-timeout-1",
        inspection_id="insp-300",
        idempotency_key="idemp-timeout-1",
        action="ROUTE_REJECT",
        timestamp="2026-10-26T12:00:00Z"
    )
    resp = sim.execute(cmd, idempotency_key=cmd.idempotency_key)
    v_res = verifier.verify_action(cmd.command_id, resp)

    assert v_res.status == ActionVerificationStatus.UNKNOWN

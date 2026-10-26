# ADR 0003: Safety Gate and State Machine Simulation

## Status
Accepted

## Context
Directly driving physical robot arms or high-speed pneumatic diverters from machine learning predictions presents significant collision, damage, and human injury risks. Commands must not be issued directly from inference models.

## Decision
Enforce an independent 8-state finite state machine (`IDLE -> READY -> CAPTURE -> INFER -> DECIDE -> ACTUATE -> VERIFY -> COMPLETE`). Controller communication is gated by safety interlocks and idempotency checks. Physical actuation is disabled by default (`physical_actuation_enabled: false`), utilizing a deterministic simulator with sensor verification feedback.

## Consequences
- No physical movement occurs without explicit hardware enablement and interlock validation.
- All actuation states (accepted, executed, timed out, unconfirmed) are independently verified.
- Unhandled model timeouts or corrupt inputs fail closed to REVIEW or FAULT.

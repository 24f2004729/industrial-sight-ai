# IndustrialSight AI — Cyber-Physical Safety Specification

**Standard Reference:** ISO 13849-1 (Safety of machinery), IEC 62061, ANSI/RIA R15.06  
**Safety Classification:** Level 1 Prototype / Closed-Loop Simulation with Safe Gate Architecture

---

## 1. Golden Safety Axioms

1. **Software is NOT an Emergency Stop:**  
   Neither a Python script, a FastAPI endpoint, nor a Streamlit button constitutes a safety-rated Emergency Stop (E-Stop). Physical machines MUST incorporate independent hard-wired, dual-channel E-Stop circuits that directly remove motor/pneumatic power regardless of software state.

2. **Physical Actuation Disabled by Default:**  
   The system defaults to `physical_actuation_enabled: false`. Physical robot adapters remain completely unpowered until:
   - Device-specific risk assessments are formally signed off.
   - Physical light curtains, interlocks, and perimeter fencing are verified.
   - Competent operator supervision is active in an enclosed cell.

3. **Fail-Closed Architecture (No Silent Acceptance):**  
   Any sensor fault, optical blur, overexposure, model timeout, NaN score, or controller disconnect immediately forces the inspection lifecycle into `REVIEW` or `FAULT`. Sorter diverters never route suspected or uncertain items to the PASS bin.

4. **Zero Blind Retries on Ambiguous Execution:**  
   If an actuation command times out after dispatch, the state machine classifies the outcome as `UNKNOWN`. Blind automated retries are forbidden to prevent duplicate mechanical strikes or conveyor collisions.

---

## 2. Safety Interlock Architecture

```
[ Physical Guard / Light Curtain ]
                 │
                 ├── (Hardwired) ──▶ [ Safety Relay / E-Stop Contactor ] ──▶ [ Actuator Power Cut ]
                 │
                 └── (Digital Input) ──▶ [ Controller Interlock Check ]
                                                    │
                                                    ▼
                                          [ Safety Gate Validator ]
                                                    │
                                     ┌──────────────┴──────────────┐
                                     │ Interlock Intact?           │
                                    YES                            NO
                                     │                             │
                                     ▼                             ▼
                          [ Dispatch Actuation ]        [ Transition to FAULT ]
                                                        [ Sorter Diverter Halted ]
```

---

## 3. Safe Recovery & Reset Protocol

When the system latches into `FAULT`:
1. Sorter diverter mechanism immediately assumes neutral/safe position.
2. The reason code (e.g. `CONTROLLER_NOT_READY`, `FRAME_INVALID`, `INTERLOCK_OPEN`) is recorded in the immutable audit log.
3. The operator must:
   - Identify and clear the physical or sensor obstruction.
   - Confirm interlock closure.
   - Press the verified **RESET FAULTS & RESTORE READY** button on the console.

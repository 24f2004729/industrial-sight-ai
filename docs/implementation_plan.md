# IndustrialSight AI — Implementation Plan & Milestone Checklist

**Document Version:** 1.0  
**Date:** 2026-10-26  
**Status:** In Progress — Phase 0 Complete, Proceeding to Milestone Execution  
**Project Reference:** `IndustrialSight_AI_Implementation_Specification.pdf`

---

## 1. System Audit & Baseline Environment

| Item | Discovered Value / Status | Notes |
|---|---|---|
| OS | Windows 11 (AMD64) | Local development workstation |
| CPU | AMD Ryzen 5 7430U (6 Cores, 12 Threads) | High-performance x86_64 host |
| Memory | 16.0 GB RAM | Sufficient for PyTorch CPU inference |
| GPU | AMD Radeon (TM) Graphics (iGPU) | PyTorch CPU mode utilized |
| Python | Python 3.14.2 (64-bit) | Compatible with PyTorch 2.10.0+cpu, OpenCV 4.13.0, Pydantic 2.12.5 |
| Camera | Camera 0 (Integrated Webcam) | Verified accessible via OpenCV `VideoCapture(0)` |
| Git | Initialized local git repository | Scoped strictly to `industrial sight ai` project |
| Core Packages | PyTorch 2.10.0, torchvision 0.25.0, OpenCV 4.13.0, FastAPI 0.162.0, Streamlit 1.57.0, Pydantic 2.12.5, SQLAlchemy 2.0.48, pytest 9.1.1 | All prerequisites present and verified |

---

## 2. Architecture & Design Principles

```
[ Image Source ] (Local File / Dataset / Live Webcam)
       │
       ▼
[ Capture Adapter ] ───▶ Validates dimensions, format, timestamps, staleness, blur/exposure
       │
       ▼
[ Preprocessing ] ─────▶ Consistent ROI extraction, normalization, tensor conversion
       │
       ▼
[ Vision Pipeline ] ───▶ PyTorch feature autoencoder / anomaly model + OpenCV baseline
       │
       ▼
[ Decision Policy ] ───▶ PASS / REJECT / REVIEW with hysteresis and deterministic reason codes
       │
       ▼
[ Safety Gate ] ───────▶ Interlock check, controller readiness, physical actuation disablement
       │
       ▼
[ Control Adapter ] ───▶ Deterministic Simulator / Dry-run / ROS 2 Adapter (with Idempotency)
       │
       ▼
[ Verification ] ──────▶ Confirmed / Failed / Unknown action feedback
       │
       ├─────────────────────────────────┬────────────────────────────────┐
       ▼                                 ▼                                ▼
[ Persistence (SQLite) ]       [ Structured Logging ]           [ Streamlit & REST API ]
```

### Safety & Security Invariants
1. **Physical Actuation Disabled by Default:** `physical_actuation_enabled: false`. No automated physical movement without explicit human override and interlock verification.
2. **Fail Closed:** Any uncertainty, frame corruption, missing model output, or controller timeout transitions strictly to `REVIEW` or `FAULT` — never silent `PASS`.
3. **Idempotency:** Unique inspection IDs ensure duplicate commands never trigger repeated actuation.
4. **Localhost Binding:** API and Streamlit bind to `127.0.0.1` by default to avoid unintended network exposure.
5. **Traceability:** Full provenance across image hash, model version, threshold config, decision, and verification outcome.

---

## 3. Implementation Milestones & Checklist

- [x] **Milestone 0: Workspace & System Audit**
  - [x] Review workspace, hardware, Python version, dependencies, camera access.
  - [x] Scoped git repository initialized.
  - [x] Document audit findings and architecture baseline.

- [ ] **Milestone 1: Project Foundation & Configuration Engine**
  - [ ] Create repository directory tree (`industrial_sight/`, `app/`, `tests/`, `configs/`, `docs/`, `samples/`).
  - [ ] Build type-safe Pydantic configuration schemas (`industrial_sight/config.py`).
  - [ ] Implement secure structured logging (`industrial_sight/observability/logging_config.py`).
  - [ ] Implement data contracts & transfer schemas (`industrial_sight/schemas.py`).
  - [ ] Create `requirements.txt`, `.gitignore`, `.env.example`.

- [ ] **Milestone 2: Real Computer Vision Pipeline**
  - [ ] Implement image capture base and file source (`capture/base.py`, `capture/file_source.py`).
  - [ ] Implement frame validation (resolution, channels, blur detection, exposure check).
  - [ ] Implement preprocessing pipeline (`vision/preprocess.py`).
  - [ ] Implement genuine PyTorch Anomaly Detection model with heatmap generation (`vision/inference.py`).
  - [ ] Implement classical CV fallback baseline (`vision/classical_baseline.py`).
  - [ ] Implement model loader with SHA256 checksum verification (`vision/model_loader.py`).
  - [ ] Generate standard industrial test samples (normal, scratch defect, crack defect, borderline, corrupted).

- [ ] **Milestone 3: Decision Policy & Reason Code Engine**
  - [ ] Implement independent decision policy (`decision/policy.py`) supporting PASS / REJECT / REVIEW.
  - [ ] Implement dual-threshold hysteresis (`accept_below`, `reject_above`).
  - [ ] Implement comprehensive reason codes as specified in Appendix B.
  - [ ] Unit test boundary conditions, non-finite values, and invalid frames.

- [ ] **Milestone 4: Closed-Loop Control, State Machine & Verification**
  - [ ] Implement 8-state deterministic finite state machine (`control/state_machine.py`).
  - [ ] Implement controller base adapter and deterministic simulator (`control/simulator_adapter.py`).
  - [ ] Implement ROS 2 adapter interface (`control/ros2_adapter.py`).
  - [ ] Implement action outcome verifier (`verification/verifier.py`).
  - [ ] Implement idempotency tracking and timeout reconciliation (avoiding blind retries).

- [ ] **Milestone 5: Data Persistence & Audit Trail**
  - [ ] Implement SQLite schema and migrations (`persistence/database.py`).
  - [ ] Implement transactional repository layer (`persistence/repository.py`).
  - [ ] Record sessions, inspections, model runs, decisions, control actions, and verifications.
  - [ ] Implement data export to JSON/CSV for quality audits.

- [ ] **Milestone 6: Streamlit Operator Dashboard & REST API**
  - [ ] Implement FastAPI endpoints (`app/api.py`) for liveness, readiness, sessions, inspections, metrics.
  - [ ] Implement Streamlit dashboard (`app/dashboard.py`) with 5 primary views:
    - System Overview & Live Hardware/Software Status
    - Interactive Inspection & Real-Time Anomaly Heatmap Visualizer
    - Inspection History & Audit Log
    - Model Evaluation & Quality Metrics Dashboard
    - Emergency Stop & Fault Management Console

- [ ] **Milestone 7: Live Webcam Capture & Stale-Frame Defense**
  - [ ] Implement OpenCV live camera capture adapter (`capture/webcam_source.py`).
  - [ ] Implement frame rate throttling, stale-frame detection, and disconnect recovery.

- [ ] **Milestone 8: Quantitative Evaluation, Fault Injection & Release Gates**
  - [ ] Build dataset evaluation runner (`evaluation/run.py`).
  - [ ] Measure defect recall, false-reject rate, precision, F1, ROC-AUC.
  - [ ] Benchmark p50/p95 latency across capture, preprocess, inference, decision, action, verification.
  - [ ] Execute comprehensive automated test suite (Unit, Integration, Fault Injection).
  - [ ] Execute security vulnerability and secret scanning.

- [ ] **Milestone 9: Documentation & Handover Report**
  - [ ] Finalize `docs/architecture.md`, `docs/threat_model.md`, `docs/safety.md`, `docs/experiments.md`, `docs/limitations.md`.
  - [ ] Compile comprehensive `docs/final_implementation_report.md` with verified evidence.
  - [ ] Complete `README.md` with reproducible instructions.

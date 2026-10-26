# IndustrialSight AI — Industrial Computer Vision and Closed-Loop Control Platform

[![Tests](https://img.shields.io/badge/pytest-46%20passed-brightgreen.svg)]()
[![Python](https://img.shields.io/badge/python-3.11%20%7C%203.14-blue.svg)]()
[![PyTorch](https://img.shields.io/badge/PyTorch-2.10.0-orange.svg)]()
[![OpenCV](https://img.shields.io/badge/OpenCV-4.13.0-green.svg)]()
[![Security](https://img.shields.io/badge/OWASP-ASVS%20Compliant-blueviolet.svg)]()

> **Notice:** Prototype inspection and closed-loop sorting platform with verified simulation and fail-closed safety gates. Does not claim certified unattended industrial machinery operation.

---

## 1. Executive Summary

**IndustrialSight AI** is a modular computer vision and closed-loop control system engineered for automated manufactured part inspection and sorting. It ingests optical data from disk images, benchmark datasets, or live webcams; validates image quality; performs real-time defect anomaly detection using a deep Convolutional Autoencoder; evaluates an independent dual-threshold decision policy (`PASS`, `REJECT`, `REVIEW`); and executes closed-loop sorting via a deterministic actuator state machine with sensor outcome verification and SQLite audit trail persistence.

---

## 2. Key Architecture & Features

- **Real Deep Learning Vision Pipeline:** Genuine PyTorch Convolutional Autoencoder computing spatial reconstruction error and 2D anomaly heatmaps. Includes Classical CV edge-density baseline for comparative evaluation.
- **Fail-Closed Decision Engine:** Dual-boundary hysteresis (`accept_below: 0.35`, `reject_above: 0.70`). Any optical blur, extreme exposure, missing model, or non-finite score strictly yields `REVIEW` or `FAULT` — never silent acceptance.
- **Deterministic Closed-Loop Control:** 8-state deterministic FSM (`IDLE -> READY -> CAPTURE -> INFER -> DECIDE -> ACTUATE -> VERIFY -> COMPLETE`) with idempotency defense against duplicate command execution.
- **Traceable ACID Persistence:** SQLite database storing complete relational traces (sessions, inspections, model runs, decisions, control actions, and verifications) with CSV audit export.
- **Interactive Operator Experience:** High-contrast Streamlit dashboard featuring live frame visualizer, anomaly heatmaps, latency percentiles, audit history, and emergency safety console.
- **REST API:** Production-ready FastAPI interface (`/api/v1/health/live`, `/api/v1/health/ready`, `/api/v1/inspections`, `/api/v1/metrics`).

---

## 3. Quickstart & Reproducibility

### Setup Environment
```powershell
# 1. Clone & enter repository
cd "industrial sight ai"

# 2. Install dependencies
python -m pip install -r requirements.txt

# 3. Generate benchmark test samples & train baseline model
python samples/generate_samples.py
python scripts/train_baseline.py
```

### Run Tests
```powershell
# Run the complete test suite (46 passed)
python -m pytest tests/ -v
```

### Launch Applications
```powershell
# Launch Streamlit Operator Dashboard (UI opens in browser)
python -m streamlit run app/dashboard.py

# Launch FastAPI REST Server (bound to localhost:8000)
python -m uvicorn app.api:app --host 127.0.0.1 --port 8000
```

### Run Quantitative Evaluation Benchmark
```powershell
# Run held-out dataset evaluation and latency profiling
python evaluation/run.py
```

---

## 4. Verification Evidence & Benchmark Results

### Automated Test Coverage (46 / 46 Passing)
- **Fault Injection Suite (9 / 9):** Camera disconnect, corrupt blur frame, model panic, NaN score rejection, controller rejection, timeout unknown reconciliation, duplicate idempotency defense, interlock open blocking, invalid threshold rejection.
- **REST API Integration (6 / 6):** Liveness, readiness, session lifecycle, inspection execution, path-traversal prevention (HTTP 403), live telemetry.
- **End-to-End Pipeline (4 / 4):** Normal PASS flow, Defect REJECT flow, Borderline REVIEW flow, Corrupted frame rejection.
- **Subsystem Units (27 / 27):** Frame quality validation, SHA-256 hash, state machine transitions, simulator idempotency, hysteresis boundaries, SQLite persistence and CSV export.

### Measured Performance (AMD Ryzen 5 7430U, PyTorch CPU)
- **Defect Recall (Sensitivity):** `100.0%` (25 / 25 defects caught)
- **False Negative Rate:** `0.0%` (Zero defective parts passed)
- **Total Latency p50 (Median):** `65.28 ms`
- **Total Latency p95:** `92.02 ms` (Target: $\le 250 \text{ ms}$)
- **Sustained Throughput:** `680.34 inspections / minute`
- **Simulation Action Success Rate:** `100.0%`

---

## 5. Documentation Directory

- [`docs/architecture.md`](docs/architecture.md) — Detailed subsystem architecture and sequence diagrams.
- [`docs/threat_model.md`](docs/threat_model.md) — Threat matrix and verification against OWASP ASVS and NIST 800-82.
- [`docs/safety.md`](docs/safety.md) — Machinery safety principles, E-stop axioms, and interlock specifications.
- [`docs/experiments.md`](docs/experiments.md) — Full quantitative benchmark evaluation report with exact numbers.
- [`docs/limitations.md`](docs/limitations.md) — Explicit limitations, non-goals, and domain shift notes.
- [`docs/operations_runbook.md`](docs/operations_runbook.md) — Operator troubleshooting and recovery guide.
- [`docs/final_implementation_report.md`](docs/final_implementation_report.md) — Master 18-section handover engineering report.

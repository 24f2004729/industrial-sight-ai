# IndustrialSight AI — System Architecture

**Architecture Style:** Modular Monolith with Decoupled Service Boundaries  
**Version:** 1.0.0

---

## 1. Subsystem Decomposition

```
industrial-sight-ai/
  ├── capture/          # Optical acquisition, frame quality validation, hash generation
  ├── vision/           # PyTorch Autoencoder, Classical CV edge variance, checksum loading
  ├── decision/         # Independent dual-threshold hysteresis policy engine
  ├── control/          # Deterministic state machine, closed-loop simulator, ROS 2 adapter
  ├── verification/     # Sensor feedback reconciliation & timeout outcome verifier
  ├── persistence/      # SQLite ACID relational storage & audit trail export
  ├── observability/    # Structured JSON logging, telemetry & statistical latency tracking
  ├── app/              # FastAPI REST endpoints & Streamlit operator experience
  └── evaluation/       # Quantitative benchmark runner & held-out dataset metrics
```

---

## 2. End-to-End Data Flow

```mermaid
sequenceDiagram
    autonumber
    actor Operator
    participant UI as Streamlit / REST API
    participant SVC as InspectionService
    participant CAP as CaptureSource
    participant VIS as VisionEngine (PyTorch)
    participant POL as DecisionPolicy
    participant SM as StateMachine
    participant CTRL as ControllerSimulator
    participant VER as ActionVerifier
    participant DB as SQLite Repository

    Operator->>UI: Trigger Inspection (Image/Live Frame)
    UI->>SVC: inspect_file() / inspect_frame_buffer()
    SVC->>SM: Transition: READY -> CAPTURE
    SVC->>CAP: capture() + validate_frame_quality()
    CAP-->>SVC: Raw BGR Frame + Quality Metadata
    
    alt Frame Optical Quality Invalid
        SVC->>SM: Transition: CAPTURE -> REVIEW
        SVC->>DB: Persist Failure Record
        SVC-->>UI: Return REVIEW (FRAME_INVALID/BLURRY)
    else Frame Valid
        SVC->>SM: Transition: CAPTURE -> INFER
        SVC->>VIS: preprocess() + infer()
        VIS-->>SVC: PredictionOutput (Score, Heatmap, Latency)
        SVC->>SM: Transition: INFER -> DECIDE
        SVC->>POL: evaluate(frame, prediction)
        POL-->>SVC: Decision (PASS/REJECT/REVIEW) + ReasonCode
        
        alt Decision is PASS or REJECT
            SVC->>SM: Transition: DECIDE -> ACTUATE
            SVC->>CTRL: execute(command, idempotency_key)
            CTRL-->>SVC: ControlResponse (EXECUTED / IDEMPOTENT)
            SVC->>SM: Transition: ACTUATE -> VERIFY
            SVC->>VER: verify_action(cmd_id, response)
            VER-->>SVC: VerificationResult (CONFIRMED / FAILED / UNKNOWN)
            SVC->>SM: Transition: VERIFY -> COMPLETE
        else Decision is REVIEW
            SVC->>SM: Transition: DECIDE -> REVIEW (Hold/Divert)
        end
        
        SVC->>DB: Record Inspection Trace (Atomic Transaction)
        SVC->>SM: Transition: COMPLETE/REVIEW -> READY
        SVC-->>UI: Structured InspectionResult
    end
```

---

## 3. Technology Stack Justification
- **PyTorch 2.10:** Industry-standard deep learning framework. Autoencoder reconstruction enables unsupervised anomaly localization without needing thousands of labeled defect samples.
- **OpenCV 4.13:** High-speed computer vision for optical quality assessment (Laplacian blur score, luminance check) and classical baseline comparison.
- **FastAPI & Pydantic:** Strict type validation, OpenAPI schema documentation, and high-throughput async endpoint processing.
- **Streamlit:** Rapid, reactive, operator-centric local dashboard for visual proof-of-concept inspection.
- **SQLite:** Zero-configuration ACID-compliant local relational store with foreign key integrity. Easily migrates to PostgreSQL for multi-line distributed deployments.

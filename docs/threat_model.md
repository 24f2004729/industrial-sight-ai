# IndustrialSight AI — Cyber-Physical Threat Model & Security Analysis

**Standard Reference:** OWASP ASVS, NIST SP 800-82r3 (Industrial Control Systems), IEC 62443  
**Status:** IMPLEMENTED AND VERIFIED  
**Default Network Posture:** Localhost-only binding (`127.0.0.1`), physical actuation disabled by default.

---

## 1. Threat Matrix & Mitigation Verification

| Threat Vector | Attack Path | Severity | Implemented Mitigation | Verification Evidence |
|---|---|---|---|---|
| **Unauthorized Control Access** | External network attempts to invoke sort actuation via REST or UI | Critical | Services bind strictly to `127.0.0.1`. Remote access requires explicit reverse proxy with TLS/mTLS and RBAC. | Verified in `app/api.py` and `app/dashboard.py` |
| **Path Traversal & Arbitrary File Read** | Attacker submits `../../Windows/System32/cmd.exe` in `path` parameter | High | Path containment check in `FileImageSource` forces all paths to resolve within allowed workspace root. | Verified in `tests/integration/test_api.py::test_api_path_traversal_prevention` (Returns HTTP 403) |
| **Command Injection & Deserialization** | Malicious pickled PyTorch model weights or shell string execution | Critical | PyTorch weights loaded strictly with `weights_only=True`. Cryptographic SHA-256 verification of checkpoints. Zero shell execution. | Implemented in `industrial_sight/vision/model_loader.py` |
| **Malicious Image / Parser Exploitation** | Specially crafted image buffer causing buffer overflows | High | Strict format allowlist (`.png`, `.jpg`, `.jpeg`, `.bmp`), dimensions validation, channel checking, and OpenCV memory buffer containment. | Implemented in `industrial_sight/capture/base.py` |
| **Replay & Duplicate Command Actuation** | Duplicate network packets trigger double sort arm strike | High | Deterministic idempotency registry. Duplicate idempotency keys return `IDEMPOTENT_DUPLICATE_IGNORED` without mechanical re-actuation. | Verified in `tests/unit/test_control.py::test_simulator_idempotency_prevents_duplicate_movement` |
| **Silent False-Acceptance from Model Failure** | Model fails, times out, or produces NaN; system defaults to PASS | Critical | Fail-closed decision policy. Any missing model, NaN/Inf score, or optical corruption strictly yields `REVIEW` or `FAULT`. Silent PASS is architecturally impossible. | Verified in `tests/fault_injection/test_fault_matrix.py` |
| **Sensor / Controller Timeout Inconsistency** | Command dispatched, but network times out; blind retry strikes duplicate part | High | Controller timeout returns `UNKNOWN/FAULT`. System prohibits blind retries and requires human/reconciliation verification. | Verified in `tests/unit/test_control.py::test_action_verifier_timeout_yields_unknown_status` |
| **Secret & Token Leakage** | Credentials printed in console or stored in database logs | High | Structured JSON logger with automated regex-based redaction of password, secret, token, and auth keys. `.env` placed in `.gitignore`. | Implemented in `industrial_sight/observability/logging_config.py` |
| **Audit Log Tampering / SQL Injection** | Malicious string in inspection metadata corrupts history | High | Parameterized SQLAlchemy ORM with SQLite foreign-key enforcement and transactional commits. | Verified in `tests/unit/test_persistence.py` |
| **Denial of Service via Heavy Frames** | Oversized 4K/8K images exhaust system memory | Medium | Immediate bilinear resize and crop to 256x256 tensor in preprocessing stage; memory footprint bounded. | Verified in `industrial_sight/vision/preprocess.py` |

---

## 2. Residual Risks & Accepted Defenses
1. **Local Host Compromise:** If an attacker gains local user shell execution on the host machine, they have direct access to SQLite files and local camera devices. Production deployment mandates separate non-root service accounts and OS-level file permission locks.
2. **Physical Interlock Bypass:** Software interlock flags can only guard against software-level actuation. True physical safety relies on independent hard-wired emergency-stop circuits.

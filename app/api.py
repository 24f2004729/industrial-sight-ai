"""FastAPI REST interface adhering to IndustrialSight AI Section 8 contracts."""

import os
import uuid
from typing import Optional, Dict, Any, List
from fastapi import FastAPI, HTTPException, Request, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field

from industrial_sight.config import load_config
from industrial_sight.service import InspectionService
from industrial_sight.schemas import DecisionEnum, ActionVerificationStatus

# Initialize app and configuration
config = load_config()
app = FastAPI(
    title="IndustrialSight AI REST API",
    version="1.0.0",
    docs_url="/docs",
    redoc_url=None,  # Restricted in production
)

# Narrow CORS security policy: restricted to localhost
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:8501", "http://127.0.0.1:8501"],
    allow_credentials=True,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
)

# Global service instance
service = InspectionService(config=config)


# --- Error Handling Contract (Section 8.3) ---
def make_error_response(status_code: int, code: str, message: str, retryable: bool = False):
    return JSONResponse(
        status_code=status_code,
        content={
            "error": {
                "code": code,
                "message": message,
                "request_id": f"req-{uuid.uuid4().hex[:12]}",
                "retryable": retryable,
            }
        },
    )


# --- Request & Response Models ---
class SourcePayload(BaseModel):
    type: str = Field(default="file", pattern="^(file|webcam)$")
    path: Optional[str] = "samples/sample_normal.png"


class InspectionRequest(BaseModel):
    source: SourcePayload
    mode: str = "dry_run"
    session_id: Optional[str] = None
    idempotency_key: Optional[str] = None
    metadata: Optional[Dict[str, Any]] = None


class SessionStartRequest(BaseModel):
    mode: str = "dry_run"
    source: str = "file"


# --- API Routes ---
@app.get("/api/v1/health/live")
async def health_liveness():
    """Liveness probe: verifies process is active."""
    return {"status": "alive", "timestamp": str(uuid.uuid1())}


@app.get("/api/v1/health/ready")
async def health_readiness():
    """Readiness probe: validates model availability, storage, and controller."""
    is_controller_ready = service.controller.is_ready()
    model_meta = service.vision_engine.metadata
    
    # Check database connectivity
    db_ok = True
    try:
        service.repo.list_system_events(limit=1)
    except Exception:
        db_ok = False

    ready = is_controller_ready and db_ok
    status_code = status.HTTP_200_OK if ready else status.HTTP_503_SERVICE_UNAVAILABLE

    payload = {
        "status": "ready" if ready else "not_ready",
        "controller": {
            "name": service.controller.name,
            "ready": is_controller_ready,
        },
        "model": {
            "name": model_meta.name,
            "version": model_meta.version,
            "is_mock": model_meta.is_mock,
        },
        "storage": {
            "database_connected": db_ok,
        },
    }
    return JSONResponse(status_code=status_code, content=payload)


@app.post("/api/v1/sessions")
async def start_session(req: SessionStartRequest):
    """Start an authorized inspection session."""
    try:
        session_id = service.start_session(mode=req.mode, source=req.source)
        return {"session_id": session_id, "mode": req.mode, "status": "ACTIVE"}
    except Exception as e:
        return make_error_response(500, "SESSION_START_FAILED", str(e))


@app.post("/api/v1/sessions/{session_id}/stop")
async def stop_session(session_id: str):
    """Stop active session and enforce safe stop state."""
    try:
        service.end_session(session_id, status="STOPPED")
        return {"session_id": session_id, "status": "STOPPED"}
    except Exception as e:
        return make_error_response(500, "SESSION_STOP_FAILED", str(e))


@app.post("/api/v1/inspections")
async def create_inspection(req: InspectionRequest):
    """Inspect image file or frame buffer, return validated decision and control outcome."""
    if not req.session_id:
        req.session_id = service.start_session(mode=req.mode, source=req.source.type)

    if req.source.type == "file":
        if not req.source.path:
            return make_error_response(422, "MISSING_PATH", "Path required for file source")
        try:
            res = service.inspect_file(
                file_path=req.source.path,
                session_id=req.session_id,
                idempotency_key=req.idempotency_key,
            )
        except PermissionError as pe:
            return make_error_response(403, "PATH_ACCESS_DENIED", str(pe))
        except FileNotFoundError as fe:
            return make_error_response(404, "FILE_NOT_FOUND", str(fe))
        except Exception as e:
            return make_error_response(500, "INSPECTION_FAILED", str(e))

        return {
            "inspection_id": res.inspection_id,
            "session_id": res.session_id,
            "status": res.status,
            "prediction": {
                "label": res.prediction.label,
                "score": res.prediction.score,
                "model_version": res.model.version,
            },
            "decision": {
                "value": res.prediction.decision.value,
                "reason_code": res.prediction.reason_code.value,
            },
            "action": res.action,
            "verification": res.verification,
            "timing_ms": {
                "capture": res.timing_ms.capture,
                "inference": res.timing_ms.inference,
                "total": res.timing_ms.total,
            },
        }

    return make_error_response(400, "UNSUPPORTED_SOURCE", f"Source type '{req.source.type}' not supported via REST JSON")


@app.get("/api/v1/inspections/{inspection_id}")
async def get_inspection(inspection_id: str):
    record = service.repo.get_inspection(inspection_id)
    if not record:
        return make_error_response(404, "INSPECTION_NOT_FOUND", f"No inspection found with ID {inspection_id}")
    return record


@app.get("/api/v1/inspections")
async def list_inspections(session_id: Optional[str] = None, decision: Optional[str] = None, limit: int = 50, offset: int = 0):
    records = service.repo.list_inspections(session_id=session_id, decision_filter=decision, limit=limit, offset=offset)
    return {"count": len(records), "inspections": records}


@app.post("/api/v1/actions/{command_id}/verify")
async def verify_action(command_id: str):
    res = service.verifier.controller.verify(command_id)
    return {
        "action_id": res.action_id,
        "status": res.status.value,
        "evidence": res.evidence,
        "latency_ms": res.latency_ms,
        "verified_at": res.verified_at,
    }


@app.get("/api/v1/metrics")
async def get_metrics():
    """Retrieve live operational performance and resource telemetry."""
    return service.metrics.get_summary()

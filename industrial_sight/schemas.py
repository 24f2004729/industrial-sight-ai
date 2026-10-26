"""Domain models, validation schemas, and enum contracts."""

from enum import Enum
from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class OperatingMode(str, Enum):
    OFFLINE_EVAL = "offline_eval"
    CAMERA_PREVIEW = "camera_preview"
    DRY_RUN = "dry_run"
    SIMULATION = "simulation"
    HARDWARE_ASSISTED = "hardware_assisted"
    FAULT = "fault"


class DecisionEnum(str, Enum):
    PASS = "PASS"
    REJECT = "REJECT"
    REVIEW = "REVIEW"


class ActionVerificationStatus(str, Enum):
    CONFIRMED = "CONFIRMED"
    FAILED = "FAILED"
    UNKNOWN = "UNKNOWN"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class SystemState(str, Enum):
    IDLE = "IDLE"
    READY = "READY"
    CAPTURE = "CAPTURE"
    INFER = "INFER"
    DECIDE = "DECIDE"
    ACTUATE = "ACTUATE"
    VERIFY = "VERIFY"
    COMPLETE = "COMPLETE"
    REVIEW = "REVIEW"
    FAULT = "FAULT"


class ReasonCode(str, Enum):
    NORMAL_INSPECTION = "NORMAL_INSPECTION"
    FRAME_INVALID = "FRAME_INVALID"
    FRAME_STALE = "FRAME_STALE"
    FRAME_BLURRY = "FRAME_BLURRY"
    FRAME_OVEREXPOSED = "FRAME_OVEREXPOSED"
    FRAME_UNDEREXPOSED = "FRAME_UNDEREXPOSED"
    MODEL_UNAVAILABLE = "MODEL_UNAVAILABLE"
    MODEL_OUTPUT_INVALID = "MODEL_OUTPUT_INVALID"
    ANOMALY_ABOVE_THRESHOLD = "ANOMALY_ABOVE_THRESHOLD"
    SCORE_BELOW_ACCEPTANCE = "SCORE_BELOW_ACCEPTANCE"
    SCORE_IN_REVIEW_BAND = "SCORE_IN_REVIEW_BAND"
    CONTROLLER_NOT_READY = "CONTROLLER_NOT_READY"
    CONTROLLER_REJECTED = "CONTROLLER_REJECTED"
    CONTROLLER_TIMEOUT = "CONTROLLER_TIMEOUT"
    VERIFICATION_FAILED = "VERIFICATION_FAILED"
    PERSISTENCE_FAILED = "PERSISTENCE_FAILED"
    INTERLOCK_OPEN = "INTERLOCK_OPEN"
    MANUAL_STOP = "MANUAL_STOP"
    UNKNOWN_ERROR = "UNKNOWN_ERROR"


class FrameQuality(BaseModel):
    is_valid: bool = True
    blur_score: float = 0.0
    is_blurry: bool = False
    mean_brightness: float = 0.0
    is_overexposed: bool = False
    is_underexposed: bool = False
    reason_code: Optional[ReasonCode] = None
    details: Optional[str] = None


class CapturedFrame(BaseModel):
    frame_id: str
    source_id: str
    captured_at: str
    width: int
    height: int
    channels: int
    image_hash: str
    quality: FrameQuality
    # NumPy array held separately or via reference


class ModelMetadata(BaseModel):
    name: str
    version: str
    checksum: Optional[str] = None
    input_shape: List[int] = Field(default_factory=lambda: [1, 3, 256, 256])
    is_mock: bool = False


class PredictionOutput(BaseModel):
    label: str
    score: float
    threshold: float
    decision: DecisionEnum
    reason_code: ReasonCode
    confidence: Optional[float] = None
    heatmap: Optional[List[List[float]]] = None


class TimingBreakdown(BaseModel):
    capture: float = 0.0
    preprocess: float = 0.0
    inference: float = 0.0
    decision: float = 0.0
    action: float = 0.0
    verification: float = 0.0
    total_before_control: float = 0.0
    total: float = 0.0


class ControlCommand(BaseModel):
    command_id: str
    inspection_id: str
    idempotency_key: str
    action: str  # e.g., ROUTE_PASS, ROUTE_REJECT, HOLD_REVIEW
    timeout_s: float = 2.0
    timestamp: str


class ControlResponse(BaseModel):
    command_id: str
    accepted: bool
    status: str  # ACCEPTED, REJECTED, EXECUTED, TIMEOUT
    controller_ref: Optional[str] = None
    reason: Optional[str] = None


class VerificationResult(BaseModel):
    action_id: str
    status: ActionVerificationStatus
    evidence: str
    latency_ms: float
    verified_at: str


class InspectionResult(BaseModel):
    inspection_id: str
    session_id: str
    captured_at: str
    source_id: str
    image_hash: str
    quality: FrameQuality
    model: ModelMetadata
    prediction: PredictionOutput
    timing_ms: TimingBreakdown
    status: str = "complete"
    action: Optional[Dict[str, Any]] = None
    verification: Optional[Dict[str, Any]] = None

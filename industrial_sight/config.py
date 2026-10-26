"""Configuration management with strict Pydantic validation."""

from pathlib import Path
from typing import Optional, Literal
from pydantic import BaseModel, Field, model_validator
import yaml
import os


class AppSettings(BaseModel):
    name: str = "IndustrialSight AI"
    mode: Literal["dry_run", "simulation", "offline_eval", "camera_preview", "hardware_assisted", "fault"] = "dry_run"
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR", "CRITICAL"] = "INFO"
    host: str = "127.0.0.1"
    port: int = Field(default=8000, ge=1024, le=65535)


class CameraConfig(BaseModel):
    source: Literal["file", "webcam"] = "file"
    device_index: int = Field(default=0, ge=0)
    width: int = Field(default=640, gt=0)
    height: int = Field(default=480, gt=0)
    frame_timeout_ms: int = Field(default=1500, gt=0)
    stale_threshold_s: float = Field(default=2.0, gt=0.0)
    blur_threshold: float = Field(default=100.0, gt=0.0)
    min_brightness: float = Field(default=15.0, ge=0.0)
    max_brightness: float = Field(default=245.0, le=255.0)


class VisionConfig(BaseModel):
    model_type: Literal["anomaly_detector", "classical_cv"] = "anomaly_detector"
    model_path: str = "models/baseline_autoencoder.pt"
    model_version: str = "local-baseline-v1"
    input_width: int = Field(default=256, gt=0)
    input_height: int = Field(default=256, gt=0)
    device: Literal["cpu", "cuda"] = "cpu"


class DecisionConfig(BaseModel):
    accept_below: float = Field(default=0.35, ge=0.0, le=1.0)
    reject_above: float = Field(default=0.70, ge=0.0, le=1.0)
    intermediate_action: Literal["REVIEW", "REJECT", "PASS"] = "REVIEW"

    @model_validator(mode="after")
    def validate_thresholds(self):
        if self.accept_below > self.reject_above:
            raise ValueError(
                f"accept_below ({self.accept_below}) cannot be greater than reject_above ({self.reject_above})"
            )
        return self


class ControlConfig(BaseModel):
    adapter: Literal["simulator", "ros2"] = "simulator"
    physical_actuation_enabled: bool = False
    command_timeout_s: float = Field(default=2.0, gt=0.0)
    verification_timeout_s: float = Field(default=2.0, gt=0.0)
    max_safe_retries: int = Field(default=0, ge=0)


class StorageConfig(BaseModel):
    sqlite_path: str = "data/industrial_sight.db"
    retain_images: bool = False
    export_dir: str = "data/exports"


class SystemConfig(BaseModel):
    app: AppSettings = Field(default_factory=AppSettings)
    camera: CameraConfig = Field(default_factory=CameraConfig)
    vision: VisionConfig = Field(default_factory=VisionConfig)
    decision: DecisionConfig = Field(default_factory=DecisionConfig)
    control: ControlConfig = Field(default_factory=ControlConfig)
    storage: StorageConfig = Field(default_factory=StorageConfig)


def load_config(config_path: Optional[str] = None) -> SystemConfig:
    """Load and validate configuration from YAML file and environment variables."""
    cfg_data = {}
    
    target_path = Path(config_path) if config_path else Path("configs/app.yaml")
    if not target_path.exists():
        fallback_path = Path("configs/app.example.yaml")
        if fallback_path.exists():
            target_path = fallback_path

    if target_path.exists():
        with open(target_path, "r", encoding="utf-8") as f:
            cfg_data = yaml.safe_load(f) or {}

    # Environment variable overrides
    if "APP_MODE" in os.environ:
        cfg_data.setdefault("app", {})["mode"] = os.environ["APP_MODE"]
    if "LOG_LEVEL" in os.environ:
        cfg_data.setdefault("app", {})["log_level"] = os.environ["LOG_LEVEL"]
    if "SQLITE_PATH" in os.environ:
        cfg_data.setdefault("storage", {})["sqlite_path"] = os.environ["SQLITE_PATH"]
    if "PHYSICAL_ACTUATION_ENABLED" in os.environ:
        val = os.environ["PHYSICAL_ACTUATION_ENABLED"].lower() in ("true", "1", "yes")
        cfg_data.setdefault("control", {})["physical_actuation_enabled"] = val

    config = SystemConfig(**cfg_data)
    
    # Ensure directories exist
    db_path = Path(config.storage.sqlite_path)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    Path(config.storage.export_dir).mkdir(parents=True, exist_ok=True)

    return config

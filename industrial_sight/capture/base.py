"""Abstract capture adapter and computer vision frame validation."""

from abc import ABC, abstractmethod
import hashlib
import time
from datetime import datetime, timezone
from typing import Optional, Tuple
import cv2
import numpy as np

from industrial_sight.schemas import CapturedFrame, FrameQuality, ReasonCode


def validate_frame_quality(
    frame: np.ndarray,
    blur_threshold: float = 100.0,
    min_brightness: float = 15.0,
    max_brightness: float = 245.0
) -> FrameQuality:
    """Analyze frame for corruption, blur, and extreme exposure."""
    if frame is None or not isinstance(frame, np.ndarray) or frame.size == 0:
        return FrameQuality(
            is_valid=False,
            reason_code=ReasonCode.FRAME_INVALID,
            details="Frame is None or empty array"
        )

    if len(frame.shape) != 3 or frame.shape[2] != 3:
        return FrameQuality(
            is_valid=False,
            reason_code=ReasonCode.FRAME_INVALID,
            details=f"Unexpected shape {frame.shape}, expected 3 channels"
        )

    # Convert to grayscale for optical quality metrics
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)

    # Blur detection via Laplacian variance
    laplacian_var = float(cv2.Laplacian(gray, cv2.CV_64F).var())
    is_blurry = laplacian_var < blur_threshold

    # Exposure check via luminance histogram / mean
    mean_brightness = float(np.mean(gray))
    is_underexposed = mean_brightness < min_brightness
    is_overexposed = mean_brightness > max_brightness

    # Check extreme exposure first (over/underexposure prevents focus assessment)
    if is_underexposed:
        return FrameQuality(
            is_valid=False,
            blur_score=round(laplacian_var, 2),
            mean_brightness=round(mean_brightness, 2),
            is_blurry=is_blurry,
            is_underexposed=True,
            is_overexposed=False,
            reason_code=ReasonCode.FRAME_UNDEREXPOSED,
            details=f"Mean brightness {mean_brightness:.1f} < min {min_brightness:.1f}",
        )

    if is_overexposed:
        return FrameQuality(
            is_valid=False,
            blur_score=round(laplacian_var, 2),
            mean_brightness=round(mean_brightness, 2),
            is_blurry=is_blurry,
            is_underexposed=False,
            is_overexposed=True,
            reason_code=ReasonCode.FRAME_OVEREXPOSED,
            details=f"Mean brightness {mean_brightness:.1f} > max {max_brightness:.1f}",
        )

    if is_blurry:
        return FrameQuality(
            is_valid=False,
            blur_score=round(laplacian_var, 2),
            is_blurry=True,
            mean_brightness=round(mean_brightness, 2),
            is_underexposed=False,
            is_overexposed=False,
            reason_code=ReasonCode.FRAME_BLURRY,
            details=f"Laplacian variance {laplacian_var:.1f} < threshold {blur_threshold:.1f}",
        )

    return FrameQuality(
        is_valid=True,
        blur_score=round(laplacian_var, 2),
        is_blurry=False,
        mean_brightness=round(mean_brightness, 2),
        is_underexposed=False,
        is_overexposed=False,
        reason_code=None,
        details="Frame quality within acceptable parameters"
    )


def compute_image_hash(frame: np.ndarray) -> str:
    """Compute deterministic SHA-256 digest of raw frame buffer."""
    if frame is None or not isinstance(frame, np.ndarray):
        return "invalid-hash"
    return hashlib.sha256(frame.tobytes()).hexdigest()


class BaseCaptureSource(ABC):
    """Abstract interface for all image acquisition sources."""

    def __init__(self, source_id: str):
        self.source_id = source_id
        self._is_initialized = False

    @abstractmethod
    def initialize(self) -> bool:
        """Prepare hardware or allocate resources."""
        pass

    @abstractmethod
    def capture(self) -> Tuple[Optional[np.ndarray], CapturedFrame]:
        """Capture one frame, perform quality checks, and return data + metadata."""
        pass

    @abstractmethod
    def release(self) -> None:
        """Release underlying hardware resources."""
        pass

    @property
    def is_active(self) -> bool:
        return self._is_initialized

"""File-based image source with safe path containment and format validation."""

import os
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, Tuple
import cv2
import numpy as np

from industrial_sight.capture.base import BaseCaptureSource, validate_frame_quality, compute_image_hash
from industrial_sight.schemas import CapturedFrame, FrameQuality, ReasonCode

ALLOWED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".bmp"}


class FileImageSource(BaseCaptureSource):
    """Acquires frames from disk files with security checks."""

    def __init__(
        self,
        base_dir: Optional[str] = None,
        blur_threshold: float = 100.0,
        min_brightness: float = 15.0,
        max_brightness: float = 245.0,
    ):
        super().__init__(source_id="file-source")
        self.base_dir = Path(base_dir).resolve() if base_dir else Path.cwd().resolve()
        self.blur_threshold = blur_threshold
        self.min_brightness = min_brightness
        self.max_brightness = max_brightness
        self._current_file: Optional[Path] = None

    def initialize(self) -> bool:
        self._is_initialized = True
        return True

    def set_target_file(self, file_path: str) -> None:
        """Set the file path for subsequent capture with containment check."""
        candidate = Path(file_path).resolve()
        
        # Path traversal guard: must be within base_dir or relative to current workspace
        try:
            candidate.relative_to(self.base_dir)
        except ValueError:
            # Check if candidate exists within cwd
            cwd = Path.cwd().resolve()
            try:
                candidate.relative_to(cwd)
            except ValueError:
                raise PermissionError(f"Access denied: path '{file_path}' resolves outside allowed workspace root.")

        if candidate.suffix.lower() not in ALLOWED_EXTENSIONS:
            raise ValueError(f"Unsupported file format '{candidate.suffix}'. Allowed: {ALLOWED_EXTENSIONS}")

        self._current_file = candidate

    def capture(self) -> Tuple[Optional[np.ndarray], CapturedFrame]:
        """Load target image, validate quality, and return metadata."""
        timestamp = datetime.now(timezone.utc).isoformat()
        frame_id = f"frame-{uuid.uuid4().hex[:12]}"

        if not self._current_file or not self._current_file.exists():
            quality = FrameQuality(
                is_valid=False,
                reason_code=ReasonCode.FRAME_INVALID,
                details=f"Target file does not exist: {self._current_file}"
            )
            return None, CapturedFrame(
                frame_id=frame_id,
                source_id=self.source_id,
                captured_at=timestamp,
                width=0,
                height=0,
                channels=0,
                image_hash="",
                quality=quality
            )

        # Read image using OpenCV
        img = cv2.imread(str(self._current_file), cv2.IMREAD_COLOR)
        if img is None:
            quality = FrameQuality(
                is_valid=False,
                reason_code=ReasonCode.FRAME_INVALID,
                details=f"Failed to decode image from {self._current_file}"
            )
            return None, CapturedFrame(
                frame_id=frame_id,
                source_id=self.source_id,
                captured_at=timestamp,
                width=0,
                height=0,
                channels=0,
                image_hash="",
                quality=quality
            )

        h, w, c = img.shape
        img_hash = compute_image_hash(img)
        quality = validate_frame_quality(
            img,
            blur_threshold=self.blur_threshold,
            min_brightness=self.min_brightness,
            max_brightness=self.max_brightness
        )

        frame_meta = CapturedFrame(
            frame_id=frame_id,
            source_id=str(self._current_file.name),
            captured_at=timestamp,
            width=w,
            height=h,
            channels=c,
            image_hash=img_hash,
            quality=quality
        )
        return img, frame_meta

    def release(self) -> None:
        self._current_file = None
        self._is_initialized = False

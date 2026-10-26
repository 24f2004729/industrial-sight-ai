"""Live OpenCV camera capture adapter with stale-frame defense and disconnect handling."""

import time
import uuid
from datetime import datetime, timezone
from typing import Optional, Tuple
import cv2
import numpy as np

from industrial_sight.capture.base import (
    BaseCaptureSource,
    validate_frame_quality,
    compute_image_hash,
)
from industrial_sight.schemas import CapturedFrame, FrameQuality, ReasonCode


class WebcamCaptureSource(BaseCaptureSource):
    """Acquires live frames from USB/integrated webcam with stale-frame detection."""

    def __init__(
        self,
        device_index: int = 0,
        width: int = 640,
        height: int = 480,
        frame_timeout_ms: int = 1500,
        stale_threshold_s: float = 2.0,
        blur_threshold: float = 100.0,
        min_brightness: float = 15.0,
        max_brightness: float = 245.0,
    ):
        super().__init__(source_id=f"webcam-{device_index}")
        self.device_index = device_index
        self.target_width = width
        self.target_height = height
        self.frame_timeout_ms = frame_timeout_ms
        self.stale_threshold_s = stale_threshold_s
        self.blur_threshold = blur_threshold
        self.min_brightness = min_brightness
        self.max_brightness = max_brightness

        self._cap: Optional[cv2.VideoCapture] = None
        self._last_capture_time: float = 0.0

    def initialize(self) -> bool:
        """Open camera hardware and set resolution."""
        if self._cap is not None and self._cap.isOpened():
            return True

        self._cap = cv2.VideoCapture(self.device_index)
        if not self._cap.isOpened():
            self._is_initialized = False
            return False

        self._cap.set(cv2.CAP_PROP_FRAME_WIDTH, self.target_width)
        self._cap.set(cv2.CAP_PROP_FRAME_HEIGHT, self.target_height)
        self._is_initialized = True
        return True

    def capture(self) -> Tuple[Optional[np.ndarray], CapturedFrame]:
        timestamp_dt = datetime.now(timezone.utc)
        timestamp_str = timestamp_dt.isoformat()
        frame_id = f"frame-{uuid.uuid4().hex[:12]}"
        now_epoch = time.time()

        if not self._is_initialized or self._cap is None or not self._cap.isOpened():
            quality = FrameQuality(
                is_valid=False,
                reason_code=ReasonCode.FRAME_INVALID,
                details=f"Camera {self.device_index} is unavailable or disconnected",
            )
            return None, CapturedFrame(
                frame_id=frame_id,
                source_id=self.source_id,
                captured_at=timestamp_str,
                width=0,
                height=0,
                channels=0,
                image_hash="",
                quality=quality,
            )

        ret, frame = self._cap.read()
        if not ret or frame is None or frame.size == 0:
            quality = FrameQuality(
                is_valid=False,
                reason_code=ReasonCode.FRAME_INVALID,
                details=f"Camera {self.device_index} failed to deliver valid frame buffer",
            )
            return None, CapturedFrame(
                frame_id=frame_id,
                source_id=self.source_id,
                captured_at=timestamp_str,
                width=0,
                height=0,
                channels=0,
                image_hash="",
                quality=quality,
            )

        # Stale frame detection: check if capture timestamp lag is excessive
        if self._last_capture_time > 0:
            frame_lag = now_epoch - self._last_capture_time
            if frame_lag > self.stale_threshold_s:
                quality = FrameQuality(
                    is_valid=False,
                    reason_code=ReasonCode.FRAME_STALE,
                    details=f"Frame delay {frame_lag:.2f}s exceeded stale threshold {self.stale_threshold_s:.2f}s",
                )
                self._last_capture_time = now_epoch
                return frame, CapturedFrame(
                    frame_id=frame_id,
                    source_id=self.source_id,
                    captured_at=timestamp_str,
                    width=frame.shape[1],
                    height=frame.shape[0],
                    channels=frame.shape[2],
                    image_hash=compute_image_hash(frame),
                    quality=quality,
                )

        self._last_capture_time = now_epoch

        # Optical quality validation
        quality = validate_frame_quality(
            frame,
            blur_threshold=self.blur_threshold,
            min_brightness=self.min_brightness,
            max_brightness=self.max_brightness,
        )
        img_hash = compute_image_hash(frame)

        frame_meta = CapturedFrame(
            frame_id=frame_id,
            source_id=self.source_id,
            captured_at=timestamp_str,
            width=frame.shape[1],
            height=frame.shape[0],
            channels=frame.shape[2],
            image_hash=img_hash,
            quality=quality,
        )
        return frame, frame_meta

    def release(self) -> None:
        if self._cap is not None:
            self._cap.release()
            self._cap = None
        self._is_initialized = False

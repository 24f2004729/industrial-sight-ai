"""Image capture package."""

from industrial_sight.capture.base import (
    BaseCaptureSource,
    validate_frame_quality,
    compute_image_hash,
)
from industrial_sight.capture.file_source import FileImageSource
from industrial_sight.capture.webcam_source import WebcamCaptureSource

__all__ = [
    "BaseCaptureSource",
    "validate_frame_quality",
    "compute_image_hash",
    "FileImageSource",
    "WebcamCaptureSource",
]

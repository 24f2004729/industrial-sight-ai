"""Unit tests for optical frame validation and capture sources."""

import numpy as np
import pytest
import cv2

from industrial_sight.capture.base import validate_frame_quality, compute_image_hash
from industrial_sight.capture.file_source import FileImageSource
from industrial_sight.capture.webcam_source import WebcamCaptureSource
from industrial_sight.schemas import ReasonCode


def test_validate_frame_quality_valid():
    # Synthetic clean texture with edge variance and medium brightness
    img = np.full((480, 640, 3), 128, dtype=np.uint8)
    cv2.circle(img, (320, 240), 100, (200, 200, 200), -1)
    cv2.circle(img, (320, 240), 50, (50, 50, 50), -1)

    quality = validate_frame_quality(img, blur_threshold=50.0)
    assert quality.is_valid is True
    assert quality.is_blurry is False
    assert quality.is_underexposed is False
    assert quality.is_overexposed is False


def test_validate_frame_quality_blurry():
    # Blurry/flat image with low Laplacian variance
    flat_img = np.full((480, 640, 3), 128, dtype=np.uint8)
    quality = validate_frame_quality(flat_img, blur_threshold=50.0)
    assert quality.is_valid is False
    assert quality.is_blurry is True
    assert quality.reason_code == ReasonCode.FRAME_BLURRY


def test_validate_frame_quality_underexposed():
    dark_img = np.full((480, 640, 3), 5, dtype=np.uint8)
    quality = validate_frame_quality(dark_img, min_brightness=15.0)
    assert quality.is_valid is False
    assert quality.is_underexposed is True
    assert quality.reason_code == ReasonCode.FRAME_UNDEREXPOSED


def test_validate_frame_quality_overexposed():
    bright_img = np.full((480, 640, 3), 252, dtype=np.uint8)
    quality = validate_frame_quality(bright_img, max_brightness=245.0)
    assert quality.is_valid is False
    assert quality.is_overexposed is True
    assert quality.reason_code == ReasonCode.FRAME_OVEREXPOSED


def test_compute_image_hash_deterministic():
    img1 = np.zeros((100, 100, 3), dtype=np.uint8)
    img2 = np.zeros((100, 100, 3), dtype=np.uint8)
    img3 = np.ones((100, 100, 3), dtype=np.uint8)

    hash1 = compute_image_hash(img1)
    hash2 = compute_image_hash(img2)
    hash3 = compute_image_hash(img3)

    assert hash1 == hash2
    assert hash1 != hash3
    assert len(hash1) == 64  # SHA-256


def test_file_source_reads_sample():
    src = FileImageSource()
    src.initialize()
    src.set_target_file("samples/sample_normal.png")
    img, meta = src.capture()

    assert img is not None
    assert meta.quality.is_valid is True
    assert meta.width == 640
    assert meta.height == 480
    assert meta.channels == 3


def test_webcam_disconnect_handling():
    # Device 999 does not exist
    cam = WebcamCaptureSource(device_index=999)
    initialized = cam.initialize()
    assert initialized is False

    frame, meta = cam.capture()
    assert frame is None
    assert meta.quality.is_valid is False
    assert meta.quality.reason_code == ReasonCode.FRAME_INVALID

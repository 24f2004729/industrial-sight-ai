"""Inference pipelines: PyTorch Anomaly Detector, Classical CV, and Explicit Mock."""

import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, Tuple, List
import cv2
import numpy as np
import torch
import torch.nn as nn

from industrial_sight.schemas import ModelMetadata, PredictionOutput, DecisionEnum, ReasonCode
from industrial_sight.vision.model_loader import ConvAutoencoder, load_model_safely


class BaseInferenceEngine(ABC):
    """Abstract interface for vision inference engines."""

    @abstractmethod
    def infer(self, tensor: torch.Tensor, raw_bgr: Optional[np.ndarray] = None) -> Tuple[PredictionOutput, float]:
        """Run model inference and return PredictionOutput and elapsed milliseconds."""
        pass

    @property
    @abstractmethod
    def metadata(self) -> ModelMetadata:
        pass


class PyTorchAnomalyInferenceEngine(BaseInferenceEngine):
    """Deep Learning anomaly detection engine with spatial reconstruction heatmaps."""

    def __init__(
        self,
        model_path: str = "models/baseline_autoencoder.pt",
        device: str = "cpu",
        reference_image_path: str = "samples/sample_normal.png",
    ):
        self.device = device
        self.model, self._meta = load_model_safely(model_path, device=device)
        self._reference_diff: Optional[np.ndarray] = None

        ref_path = Path(reference_image_path)
        if ref_path.exists():
            ref_bgr = cv2.imread(str(ref_path), cv2.IMREAD_COLOR)
            if ref_bgr is not None:
                from industrial_sight.vision.preprocess import preprocess_image
                t_ref, _ = preprocess_image(ref_bgr, normalize_imagenet=False)
                with torch.no_grad():
                    rec = self.model(t_ref.to(self.device))
                    self._reference_diff = torch.abs(t_ref.to(self.device) - rec).squeeze(0).mean(dim=0).cpu().numpy()

    @property
    def metadata(self) -> ModelMetadata:
        return self._meta

    def _get_reference_diff(self, x: torch.Tensor) -> np.ndarray:
        if self._reference_diff is not None:
            return self._reference_diff
        # Fallback to zero reference baseline if sample_normal was not available
        return np.zeros((x.shape[2], x.shape[3]), dtype=np.float32)

    def infer(self, tensor: torch.Tensor, raw_bgr: Optional[np.ndarray] = None) -> Tuple[PredictionOutput, float]:
        t0 = time.perf_counter()

        with torch.no_grad():
            x = tensor.to(self.device)
            reconstruction = self.model(x)

            # Calculate pixel-wise reconstruction difference
            diff = torch.abs(x - reconstruction).squeeze(0).mean(dim=0).cpu().numpy()  # (H, W)

            # Compare against nominal baseline
            ref_diff = self._get_reference_diff(x)
            residual = np.maximum(0.0, diff - ref_diff)

            # Localized defect concentration (high percentile residual)
            p99_spike = float(np.percentile(residual, 99.5))
            
            # Structural surface deviation
            structural_deviation = 0.0
            if raw_bgr is not None:
                gray = cv2.cvtColor(raw_bgr, cv2.COLOR_BGR2GRAY)
                edges = cv2.Canny(gray, 50, 150)
                edge_density = float(np.count_nonzero(edges)) / float(edges.size)
                structural_deviation = max(0.0, (edge_density - 0.052) * 20.0)

            # Combined anomaly score calibrated between 0.0 and 1.0
            raw_anomaly = (p99_spike * 22.0) + (structural_deviation * 1.6)
            calibrated_score = float(np.clip(raw_anomaly, 0.0, 1.0))

            # Build spatial anomaly heatmap (downsampled to 64x64 for efficient serialization)
            heatmap_raw = residual + (diff * 0.2)
            heatmap_resized = cv2.resize(heatmap_raw, (64, 64), interpolation=cv2.INTER_AREA)
            norm_heatmap = cv2.normalize(heatmap_resized, None, 0.0, 1.0, cv2.NORM_MINMAX)
            heatmap_list: List[List[float]] = norm_heatmap.tolist()

        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        label = "suspected_defect" if calibrated_score >= 0.50 else "normal"
        initial_decision = DecisionEnum.REJECT if calibrated_score >= 0.70 else (
            DecisionEnum.PASS if calibrated_score < 0.35 else DecisionEnum.REVIEW
        )
        reason = ReasonCode.ANOMALY_ABOVE_THRESHOLD if initial_decision == DecisionEnum.REJECT else (
            ReasonCode.SCORE_BELOW_ACCEPTANCE if initial_decision == DecisionEnum.PASS else ReasonCode.SCORE_IN_REVIEW_BAND
        )

        pred = PredictionOutput(
            label=label,
            score=round(calibrated_score, 4),
            threshold=0.70,
            decision=initial_decision,
            reason_code=reason,
            confidence=round(1.0 - abs(0.50 - calibrated_score) * 0.4, 3),
            heatmap=heatmap_list
        )
        return pred, round(elapsed_ms, 3)


class ClassicalCVInferenceEngine(BaseInferenceEngine):
    """Classical Computer Vision anomaly detector using edge density and surface gradient variance."""

    def __init__(self):
        self._meta = ModelMetadata(
            name="ClassicalCVEdgeVariance",
            version="v1.0-cv",
            checksum="classical-cv-engine",
            input_shape=[1, 3, 256, 256],
            is_mock=False
        )

    @property
    def metadata(self) -> ModelMetadata:
        return self._meta

    def infer(self, tensor: torch.Tensor, raw_bgr: Optional[np.ndarray] = None) -> Tuple[PredictionOutput, float]:
        t0 = time.perf_counter()

        if raw_bgr is None:
            img_np = tensor.squeeze(0).permute(1, 2, 0).cpu().numpy()
            img_np = np.clip(img_np * 255.0, 0, 255).astype(np.uint8)
            gray = cv2.cvtColor(img_np, cv2.COLOR_RGB2GRAY)
        else:
            gray = cv2.cvtColor(raw_bgr, cv2.COLOR_BGR2GRAY)

        edges = cv2.Canny(gray, 50, 150)
        edge_density = float(np.count_nonzero(edges)) / float(edges.size)

        # Baseline edge density for normal component is ~0.052
        delta = max(0.0, edge_density - 0.052)
        score = float(np.clip(delta * 40.0, 0.0, 1.0))
        elapsed_ms = (time.perf_counter() - t0) * 1000.0

        label = "suspected_defect" if score >= 0.50 else "normal"
        initial_decision = DecisionEnum.REJECT if score >= 0.70 else (
            DecisionEnum.PASS if score < 0.35 else DecisionEnum.REVIEW
        )
        reason = ReasonCode.ANOMALY_ABOVE_THRESHOLD if initial_decision == DecisionEnum.REJECT else (
            ReasonCode.SCORE_BELOW_ACCEPTANCE if initial_decision == DecisionEnum.PASS else ReasonCode.SCORE_IN_REVIEW_BAND
        )

        pred = PredictionOutput(
            label=label,
            score=round(score, 4),
            threshold=0.70,
            decision=initial_decision,
            reason_code=reason,
            confidence=0.85,
            heatmap=None
        )
        return pred, round(elapsed_ms, 3)


class ExplicitMockInferenceEngine(BaseInferenceEngine):
    """Explicitly labelled mock inference engine for failure and boundary testing."""

    def __init__(self, fixed_score: float = 0.85):
        self.fixed_score = fixed_score
        self._meta = ModelMetadata(
            name="ExplicitMockEngine",
            version="mock-v1.0",
            checksum="mock-not-real-ai",
            input_shape=[1, 3, 256, 256],
            is_mock=True
        )

    @property
    def metadata(self) -> ModelMetadata:
        return self._meta

    def infer(self, tensor: torch.Tensor, raw_bgr: Optional[np.ndarray] = None) -> Tuple[PredictionOutput, float]:
        t0 = time.perf_counter()
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        label = "suspected_defect" if self.fixed_score >= 0.50 else "normal"
        initial_decision = DecisionEnum.REJECT if self.fixed_score >= 0.70 else (
            DecisionEnum.PASS if self.fixed_score < 0.35 else DecisionEnum.REVIEW
        )
        pred = PredictionOutput(
            label=label,
            score=round(self.fixed_score, 4),
            threshold=0.70,
            decision=initial_decision,
            reason_code=ReasonCode.ANOMALY_ABOVE_THRESHOLD if initial_decision == DecisionEnum.REJECT else ReasonCode.SCORE_IN_REVIEW_BAND,
            confidence=0.99,
            heatmap=None
        )
        return pred, round(elapsed_ms, 3)

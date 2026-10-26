"""Evaluation runner executing reproducible benchmark trials on held-out industrial datasets."""

import json
import os
import sys
import time
from pathlib import Path

# Add project root to path
PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

import cv2
import numpy as np
import psutil

from industrial_sight.config import load_config
from industrial_sight.service import InspectionService
from industrial_sight.schemas import DecisionEnum
from evaluation.metrics import compute_inspection_metrics, compute_latency_percentiles


def generate_evaluation_dataset(dataset_dir: Path, n_normal: int = 30, n_defect: int = 30):
    """Generate a held-out test dataset with ground-truth labels."""
    dataset_dir.mkdir(parents=True, exist_ok=True)
    normal_dir = dataset_dir / "normal"
    defect_dir = dataset_dir / "defect"
    normal_dir.mkdir(exist_ok=True)
    defect_dir.mkdir(exist_ok=True)

    np.random.seed(42)  # Deterministic reproducibility

    # Base bearing image
    base = np.full((480, 640, 3), 180, dtype=np.uint8)
    cv2.circle(base, (320, 240), 120, (140, 140, 140), -1)
    cv2.circle(base, (320, 240), 118, (210, 210, 210), 2)
    cv2.circle(base, (320, 240), 60, (90, 90, 90), -1)

    # Generate normal samples with subtle illumination variations
    for i in range(n_normal):
        sample = base.copy().astype(np.float32)
        shift = np.random.uniform(-8, 8)
        noise = np.random.normal(0, 5, (480, 640, 3))
        sample = np.clip(sample + shift + noise, 0, 255).astype(np.uint8)
        cv2.imwrite(str(normal_dir / f"normal_{i:03d}.png"), sample)

    # Generate defect samples with gouges, cracks, pitting, and contamination
    for i in range(n_defect):
        sample = base.copy()
        d_type = i % 3
        if d_type == 0:  # Scratch
            p1 = (np.random.randint(240, 320), np.random.randint(180, 260))
            p2 = (np.random.randint(320, 400), np.random.randint(240, 320))
            cv2.line(sample, p1, p2, (25, 25, 25), thickness=3)
        elif d_type == 1:  # Oxidation / Burn Spot
            center = (np.random.randint(260, 380), np.random.randint(180, 300))
            cv2.circle(sample, center, radius=np.random.randint(12, 22), color=(30, 45, 55), thickness=-1)
        else:  # Multi-crack fracture
            pts = np.array([
                [np.random.randint(250, 300), np.random.randint(200, 250)],
                [np.random.randint(300, 350), np.random.randint(250, 300)],
                [np.random.randint(350, 400), np.random.randint(270, 320)],
            ], np.int32)
            cv2.polylines(sample, [pts], isClosed=False, color=(20, 20, 20), thickness=3)

        cv2.imwrite(str(defect_dir / f"defect_{i:03d}.png"), sample)

    print(f"Prepared held-out evaluation dataset: {n_normal} normal and {n_defect} defect samples.")


def run_evaluation(config_path: str = "configs/evaluation.example.yaml") -> dict:
    cfg = load_config()
    dataset_dir = Path("data/evaluation_dataset")

    if not dataset_dir.exists() or len(list(dataset_dir.glob("*/*.png"))) == 0:
        generate_evaluation_dataset(dataset_dir, n_normal=25, n_defect=25)

    service = InspectionService(config=cfg)
    sess_id = service.start_session(mode="offline_eval", source="data/evaluation_dataset")

    normal_files = sorted(list((dataset_dir / "normal").glob("*.png")))
    defect_files = sorted(list((dataset_dir / "defect").glob("*.png")))

    y_true = []
    y_pred = []
    scores = []
    latencies = {
        "capture": [],
        "preprocess": [],
        "inference": [],
        "decision": [],
        "total": [],
    }

    t0 = time.time()
    print("Beginning evaluation benchmark...")

    # Process normals (ground truth = 0)
    for p in normal_files:
        res = service.inspect_file(str(p), session_id=sess_id)
        y_true.append(0)
        # Decision is 1 if REJECT or REVIEW, 0 if PASS
        y_pred.append(0 if res.prediction.decision == DecisionEnum.PASS else 1)
        scores.append(res.prediction.score)
        latencies["capture"].append(res.timing_ms.capture)
        latencies["preprocess"].append(res.timing_ms.preprocess)
        latencies["inference"].append(res.timing_ms.inference)
        latencies["decision"].append(res.timing_ms.decision)
        latencies["total"].append(res.timing_ms.total)

    # Process defects (ground truth = 1)
    for p in defect_files:
        res = service.inspect_file(str(p), session_id=sess_id)
        y_true.append(1)
        y_pred.append(0 if res.prediction.decision == DecisionEnum.PASS else 1)
        scores.append(res.prediction.score)
        latencies["capture"].append(res.timing_ms.capture)
        latencies["preprocess"].append(res.timing_ms.preprocess)
        latencies["inference"].append(res.timing_ms.inference)
        latencies["decision"].append(res.timing_ms.decision)
        latencies["total"].append(res.timing_ms.total)

    total_eval_time = time.time() - t0
    service.end_session(sess_id)

    metrics = compute_inspection_metrics(y_true, y_pred, scores)
    latency_stats = {k: compute_latency_percentiles(v) for k, v in latencies.items()}

    summary = service.metrics.get_summary()

    report = {
        "experiment_id": f"eval-run-{int(time.time())}",
        "timestamp": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "dataset": {
            "name": "Synthetic Machined Bearing Benchmark v1.0",
            "normal_samples": len(normal_files),
            "defect_samples": len(defect_files),
            "total_samples": len(normal_files) + len(defect_files),
        },
        "model": {
            "name": service.vision_engine.metadata.name,
            "version": service.vision_engine.metadata.version,
            "checksum": service.vision_engine.metadata.checksum,
            "is_mock": service.vision_engine.metadata.is_mock,
        },
        "thresholds": {
            "accept_below": cfg.decision.accept_below,
            "reject_above": cfg.decision.reject_above,
        },
        "ai_metrics": metrics,
        "latency_percentiles_ms": latency_stats,
        "throughput_inspections_per_min": round((len(y_true) / total_eval_time) * 60, 2),
        "simulation_action_success_rate": summary["rates"]["action_success_rate"],
        "hardware_environment": {
            "cpu_cores": psutil.cpu_count(logical=False),
            "cpu_threads": psutil.cpu_count(logical=True),
            "ram_total_gb": round(psutil.virtual_memory().total / (1024 ** 3), 2),
            "device": cfg.vision.device,
        },
    }

    # Save report
    out_path = Path("docs/experiments_eval_run.json")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(report, f, indent=2)

    # Persist in DB
    service.repo.record_evaluation_run(
        dataset_version="v1.0-synthetic-bearing",
        model_version=service.vision_engine.metadata.version,
        config_version="v1.0",
        metrics=report,
    )

    print(f"Evaluation complete! Precision: {metrics['precision']}, Recall: {metrics['recall_sensitivity']}, F1: {metrics['f1_score']}")
    print(f"p95 Total Latency: {latency_stats['total']['p95']} ms")
    print(f"Report written to {out_path.resolve()}")
    return report


if __name__ == "__main__":
    run_evaluation()

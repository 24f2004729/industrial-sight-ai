"""Statistical calculation of industrial visual inspection metrics."""

from typing import List, Dict, Any, Tuple
import numpy as np


def compute_inspection_metrics(
    y_true: List[int],  # 0 for normal, 1 for defect
    y_pred: List[int],  # 0 for pass, 1 for reject (or 1 for non-pass)
    scores: List[float],
) -> Dict[str, Any]:
    """Calculate Precision, Recall, False-Negative, False-Reject, F1, and Confusion Matrix."""
    y_true_arr = np.array(y_true)
    y_pred_arr = np.array(y_pred)

    tp = int(np.sum((y_true_arr == 1) & (y_pred_arr == 1)))
    fp = int(np.sum((y_true_arr == 0) & (y_pred_arr == 1)))
    tn = int(np.sum((y_true_arr == 0) & (y_pred_arr == 0)))
    fn = int(np.sum((y_true_arr == 1) & (y_pred_arr == 0)))

    total_samples = len(y_true)
    total_defects = tp + fn
    total_normals = tn + fp

    precision = tp / (tp + fp) if (tp + fp) > 0 else 0.0
    recall = tp / total_defects if total_defects > 0 else 0.0
    fn_rate = fn / total_defects if total_defects > 0 else 0.0
    fp_rate = fp / total_normals if total_normals > 0 else 0.0
    f1 = (2 * precision * recall) / (precision + recall) if (precision + recall) > 0 else 0.0

    return {
        "total_samples": total_samples,
        "normal_samples": total_normals,
        "defect_samples": total_defects,
        "confusion_matrix": {
            "true_negatives": tn,
            "false_positives": fp,
            "false_negatives": fn,
            "true_positives": tp,
        },
        "precision": round(precision, 4),
        "recall_sensitivity": round(recall, 4),
        "false_negative_rate": round(fn_rate, 4),
        "false_reject_rate": round(fp_rate, 4),
        "f1_score": round(f1, 4),
    }


def compute_latency_percentiles(latencies: List[float]) -> Dict[str, float]:
    if not latencies:
        return {"p50": 0.0, "p95": 0.0, "p99": 0.0, "mean": 0.0, "min": 0.0, "max": 0.0}
    arr = np.array(latencies)
    return {
        "p50": round(float(np.percentile(arr, 50)), 2),
        "p95": round(float(np.percentile(arr, 95)), 2),
        "p99": round(float(np.percentile(arr, 99)), 2),
        "mean": round(float(np.mean(arr)), 2),
        "min": round(float(np.min(arr)), 2),
        "max": round(float(np.max(arr)), 2),
    }

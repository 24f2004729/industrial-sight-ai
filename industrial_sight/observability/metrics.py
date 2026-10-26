"""In-memory metrics collector and statistical performance tracker."""

import time
import numpy as np
import psutil
from collections import deque
from typing import Dict, Any, List, Optional
from threading import Lock


class MetricsTracker:
    """Thread-safe operational and latency metrics recorder."""

    def __init__(self, max_history: int = 1000):
        self._lock = Lock()
        self.max_history = max_history
        self.start_time = time.time()

        # Latency histories (in milliseconds)
        self.capture_latencies = deque(maxlen=max_history)
        self.preprocess_latencies = deque(maxlen=max_history)
        self.inference_latencies = deque(maxlen=max_history)
        self.decision_latencies = deque(maxlen=max_history)
        self.control_latencies = deque(maxlen=max_history)
        self.verification_latencies = deque(maxlen=max_history)
        self.total_latencies = deque(maxlen=max_history)

        # Operational counters
        self.total_inspections = 0
        self.pass_count = 0
        self.reject_count = 0
        self.review_count = 0
        self.fault_count = 0

        # Control & Verification counters
        self.actions_attempted = 0
        self.actions_confirmed = 0
        self.actions_failed = 0
        self.actions_unknown = 0
        self.controller_timeouts = 0

    def record_inspection(
        self,
        decision: str,
        latencies: Dict[str, float],
        action_status: Optional[str] = None,
        verification_status: Optional[str] = None,
    ):
        with self._lock:
            self.total_inspections += 1
            if decision == "PASS":
                self.pass_count += 1
            elif decision == "REJECT":
                self.reject_count += 1
            elif decision == "REVIEW":
                self.review_count += 1
            else:
                self.fault_count += 1

            if "capture" in latencies:
                self.capture_latencies.append(latencies["capture"])
            if "preprocess" in latencies:
                self.preprocess_latencies.append(latencies["preprocess"])
            if "inference" in latencies:
                self.inference_latencies.append(latencies["inference"])
            if "decision" in latencies:
                self.decision_latencies.append(latencies["decision"])
            if "action" in latencies:
                self.control_latencies.append(latencies["action"])
            if "verification" in latencies:
                self.verification_latencies.append(latencies["verification"])
            if "total" in latencies:
                self.total_latencies.append(latencies["total"])

            if action_status:
                self.actions_attempted += 1
                if action_status == "TIMEOUT":
                    self.controller_timeouts += 1

            if verification_status:
                if verification_status == "CONFIRMED":
                    self.actions_confirmed += 1
                elif verification_status == "FAILED":
                    self.actions_failed += 1
                elif verification_status == "UNKNOWN":
                    self.actions_unknown += 1

    def _calc_stats(self, values: deque) -> Dict[str, float]:
        if not values:
            return {"count": 0, "mean": 0.0, "p50": 0.0, "p95": 0.0, "p99": 0.0}
        arr = np.array(values)
        return {
            "count": len(arr),
            "mean": float(np.mean(arr)),
            "p50": float(np.percentile(arr, 50)),
            "p95": float(np.percentile(arr, 95)),
            "p99": float(np.percentile(arr, 99)),
        }

    def get_summary(self) -> Dict[str, Any]:
        with self._lock:
            uptime = max(0.001, time.time() - self.start_time)
            throughput_per_sec = self.total_inspections / uptime

            # Resource utilization
            cpu_percent = psutil.cpu_percent(interval=None)
            mem_info = psutil.virtual_memory()

            review_rate = (self.review_count / self.total_inspections) if self.total_inspections > 0 else 0.0
            unknown_rate = (self.actions_unknown / self.actions_attempted) if self.actions_attempted > 0 else 0.0
            success_rate = (self.actions_confirmed / self.actions_attempted) if self.actions_attempted > 0 else 0.0

            return {
                "uptime_seconds": round(uptime, 2),
                "total_inspections": self.total_inspections,
                "throughput_per_minute": round(throughput_per_sec * 60, 2),
                "counts": {
                    "PASS": self.pass_count,
                    "REJECT": self.reject_count,
                    "REVIEW": self.review_count,
                    "FAULT": self.fault_count,
                },
                "rates": {
                    "review_rate": round(review_rate, 4),
                    "action_success_rate": round(success_rate, 4),
                    "unknown_action_rate": round(unknown_rate, 4),
                },
                "control": {
                    "actions_attempted": self.actions_attempted,
                    "actions_confirmed": self.actions_confirmed,
                    "actions_failed": self.actions_failed,
                    "actions_unknown": self.actions_unknown,
                    "controller_timeouts": self.controller_timeouts,
                },
                "latency_ms": {
                    "capture": self._calc_stats(self.capture_latencies),
                    "preprocess": self._calc_stats(self.preprocess_latencies),
                    "inference": self._calc_stats(self.inference_latencies),
                    "decision": self._calc_stats(self.decision_latencies),
                    "control": self._calc_stats(self.control_latencies),
                    "verification": self._calc_stats(self.verification_latencies),
                    "total_end_to_end": self._calc_stats(self.total_latencies),
                },
                "system_resources": {
                    "cpu_percent": cpu_percent,
                    "memory_used_gb": round((mem_info.total - mem_info.available) / (1024 ** 3), 2),
                    "memory_total_gb": round(mem_info.total / (1024 ** 3), 2),
                    "memory_percent": mem_info.percent,
                },
            }


# Global metrics singleton
GLOBAL_METRICS = MetricsTracker()

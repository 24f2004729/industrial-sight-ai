"""Structured JSON and console logging with security sanitization."""

import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

# Secret keywords to redact from log dumps
REDACT_KEYS = {"password", "secret", "token", "key", "auth", "credential", "api_key"}


class StructuredJsonFormatter(logging.Formatter):
    """Format logs as single-line JSON with standardized fields and secret redaction."""

    def format(self, record: logging.LogRecord) -> str:
        log_payload: Dict[str, Any] = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "level": record.levelname,
            "component": getattr(record, "component", record.name),
            "message": record.getMessage(),
        }

        # Include structured event code if present
        if hasattr(record, "event_code"):
            log_payload["event_code"] = record.event_code
        if hasattr(record, "inspection_id"):
            log_payload["inspection_id"] = record.inspection_id
        if hasattr(record, "session_id"):
            log_payload["session_id"] = record.session_id
        if hasattr(record, "reason_code"):
            log_payload["reason_code"] = record.reason_code
        if hasattr(record, "timing_ms"):
            log_payload["timing_ms"] = record.timing_ms
        if hasattr(record, "extra_fields") and isinstance(record.extra_fields, dict):
            for k, v in record.extra_fields.items():
                if any(secret in k.lower() for secret in REDACT_KEYS):
                    log_payload[k] = "[REDACTED]"
                else:
                    log_payload[k] = v

        if record.exc_info:
            log_payload["exception"] = self.formatException(record.exc_info)

        return json.dumps(log_payload)


def setup_logging(log_level: str = "INFO", structured_json: bool = False) -> logging.Logger:
    """Initialize root and application loggers."""
    logger = logging.getLogger("industrial_sight")
    logger.setLevel(getattr(logging, log_level.upper(), logging.INFO))

    # Remove existing handlers to prevent duplicates
    logger.handlers.clear()

    handler = logging.StreamHandler(sys.stdout)
    if structured_json:
        handler.setFormatter(StructuredJsonFormatter())
    else:
        standard_format = logging.Formatter(
            fmt="%(asctime)s [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%dT%H:%M:%S%z"
        )
        handler.setFormatter(standard_format)

    logger.addHandler(handler)
    logger.propagate = False
    return logger


def get_logger(component_name: str) -> logging.Logger:
    """Get a child logger with designated component name."""
    return logging.getLogger(f"industrial_sight.{component_name}")

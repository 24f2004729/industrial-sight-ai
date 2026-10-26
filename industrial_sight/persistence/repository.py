"""Transactional repository layer for audits, traceability, and metric export."""

import csv
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Optional, List, Dict, Any
from sqlalchemy.orm import Session

from industrial_sight.persistence.database import (
    InspectionSessionModel,
    InspectionModel,
    ModelRunModel,
    DecisionModel,
    ControlActionModel,
    VerificationModel,
    SystemEventModel,
    EvaluationRunModel,
)
from industrial_sight.schemas import InspectionResult, ReasonCode


class InspectionRepository:
    """Provides atomic transactional operations across all industrial audit tables."""

    def __init__(self, session_factory):
        self.session_factory = session_factory

    def start_session(self, mode: str, source: str, config_version: str = "v1.0") -> str:
        session_id = f"sess-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        with self.session_factory() as session:
            db_session = InspectionSessionModel(
                id=session_id,
                started_at=now,
                source=source,
                mode=mode,
                config_version=config_version,
                status="ACTIVE",
            )
            session.add(db_session)
            session.commit()
        return session_id

    def end_session(self, session_id: str, status: str = "COMPLETED") -> None:
        now = datetime.now(timezone.utc).isoformat()
        with self.session_factory() as session:
            db_session = session.query(InspectionSessionModel).filter_by(id=session_id).first()
            if db_session:
                db_session.ended_at = now
                db_session.status = status
                session.commit()

    def record_inspection(self, res: InspectionResult) -> None:
        """Atomically persist complete inspection trace (inspection, model run, decision, action, verification)."""
        now = datetime.now(timezone.utc).isoformat()
        with self.session_factory() as session:
            try:
                # 1. Inspection base record
                insp = InspectionModel(
                    id=res.inspection_id,
                    session_id=res.session_id,
                    captured_at=res.captured_at,
                    source_id=res.source_id,
                    image_hash=res.image_hash,
                    frame_quality="VALID" if res.quality.is_valid else "INVALID",
                    status=res.status,
                )
                session.add(insp)

                # 2. Model run record
                import math
                safe_score = float(res.prediction.score) if math.isfinite(res.prediction.score) else -1.0
                mrun = ModelRunModel(
                    id=f"mrun-{uuid.uuid4().hex[:12]}",
                    inspection_id=res.inspection_id,
                    model_name=res.model.name,
                    model_version=res.model.version,
                    score=safe_score,
                    label=res.prediction.label,
                    inference_ms=res.timing_ms.inference,
                    threshold=res.prediction.threshold,
                )
                session.add(mrun)

                # 3. Decision record
                dec = DecisionModel(
                    id=f"dec-{uuid.uuid4().hex[:12]}",
                    inspection_id=res.inspection_id,
                    decision=res.prediction.decision.value,
                    reason_code=res.prediction.reason_code.value,
                    policy_version="v1.0-hysteresis",
                    created_at=now,
                )
                session.add(dec)

                # 4. Control Action record (if executed)
                if res.action:
                    cmd_id = res.action.get("command_id", f"cmd-{uuid.uuid4().hex[:12]}")
                    idemp_key = res.action.get("idempotency_key", f"idemp-{cmd_id}")
                    # Idempotency safety: check if this action was already registered
                    existing_action = session.query(ControlActionModel).filter_by(idempotency_key=idemp_key).first()
                    if not existing_action:
                        action_model = ControlActionModel(
                            id=cmd_id,
                            inspection_id=res.inspection_id,
                            idempotency_key=idemp_key,
                            command=res.action.get("command", "ROUTE_DEFAULT"),
                            status=res.action.get("status", "EXECUTED"),
                            controller_ref=res.action.get("controller_ref"),
                            created_at=now,
                        )
                        session.add(action_model)

                        # 5. Verification record (if performed)
                        if res.verification:
                            v_model = VerificationModel(
                                id=f"ver-{uuid.uuid4().hex[:12]}",
                                action_id=cmd_id,
                                status=res.verification.get("status", "NOT_APPLICABLE"),
                                evidence=res.verification.get("evidence", ""),
                                latency_ms=res.timing_ms.verification,
                                verified_at=res.verification.get("verified_at", now),
                            )
                            session.add(v_model)

                session.commit()
            except Exception as e:
                session.rollback()
                raise RuntimeError(f"Database persistence failure for inspection {res.inspection_id}: {str(e)}")

    def get_inspection(self, inspection_id: str) -> Optional[Dict[str, Any]]:
        with self.session_factory() as session:
            insp = session.query(InspectionModel).filter_by(id=inspection_id).first()
            if not insp:
                return None
            return self._serialize_inspection(insp)

    def list_inspections(
        self,
        session_id: Optional[str] = None,
        decision_filter: Optional[str] = None,
        limit: int = 50,
        offset: int = 0,
    ) -> List[Dict[str, Any]]:
        with self.session_factory() as session:
            q = session.query(InspectionModel)
            if session_id:
                q = q.filter(InspectionModel.session_id == session_id)
            if decision_filter:
                q = q.join(DecisionModel).filter(DecisionModel.decision == decision_filter.upper())

            q = q.order_by(InspectionModel.captured_at.desc()).offset(offset).limit(limit)
            return [self._serialize_inspection(item) for item in q.all()]

    def record_system_event(
        self,
        level: str,
        component: str,
        event_code: str,
        message: str,
        correlation_id: Optional[str] = None,
    ) -> str:
        event_id = f"evt-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        with self.session_factory() as session:
            evt = SystemEventModel(
                id=event_id,
                timestamp=now,
                level=level,
                component=component,
                event_code=event_code,
                correlation_id=correlation_id,
                message=message,
            )
            session.add(evt)
            session.commit()
        return event_id

    def list_system_events(self, limit: int = 50) -> List[Dict[str, Any]]:
        with self.session_factory() as session:
            events = session.query(SystemEventModel).order_by(SystemEventModel.timestamp.desc()).limit(limit).all()
            return [
                {
                    "id": e.id,
                    "timestamp": e.timestamp,
                    "level": e.level,
                    "component": e.component,
                    "event_code": e.event_code,
                    "correlation_id": e.correlation_id,
                    "message": e.message,
                }
                for e in events
            ]

    def record_evaluation_run(
        self,
        dataset_version: str,
        model_version: str,
        config_version: str,
        metrics: Dict[str, Any],
    ) -> str:
        eval_id = f"eval-{uuid.uuid4().hex[:12]}"
        now = datetime.now(timezone.utc).isoformat()
        with self.session_factory() as session:
            run = EvaluationRunModel(
                id=eval_id,
                dataset_version=dataset_version,
                model_version=model_version,
                config_version=config_version,
                metrics_json=json.dumps(metrics),
                created_at=now,
            )
            session.add(run)
            session.commit()
        return eval_id

    def export_csv(self, file_path: str) -> None:
        """Export inspection records to CSV for offline industrial QA audit."""
        records = self.list_inspections(limit=10000)
        out = Path(file_path)
        out.parent.mkdir(parents=True, exist_ok=True)

        fieldnames = [
            "inspection_id",
            "session_id",
            "captured_at",
            "source_id",
            "frame_quality",
            "model_score",
            "decision",
            "reason_code",
            "action_status",
            "verification_status",
        ]

        with open(out, "w", newline="", encoding="utf-8") as f:
            writer = csv.DictWriter(f, fieldnames=fieldnames)
            writer.writeheader()
            for r in records:
                writer.writerow({
                    "inspection_id": r["id"],
                    "session_id": r["session_id"],
                    "captured_at": r["captured_at"],
                    "source_id": r["source_id"],
                    "frame_quality": r["frame_quality"],
                    "model_score": r["model"].get("score") if r.get("model") else "",
                    "decision": r["decision"].get("value") if r.get("decision") else "",
                    "reason_code": r["decision"].get("reason_code") if r.get("decision") else "",
                    "action_status": r["action"].get("status") if r.get("action") else "",
                    "verification_status": r["verification"].get("status") if r.get("verification") else "",
                })

    def _serialize_inspection(self, insp: InspectionModel) -> Dict[str, Any]:
        return {
            "id": insp.id,
            "session_id": insp.session_id,
            "captured_at": insp.captured_at,
            "source_id": insp.source_id,
            "image_hash": insp.image_hash,
            "frame_quality": insp.frame_quality,
            "status": insp.status,
            "model": {
                "name": insp.model_run.model_name,
                "version": insp.model_run.model_version,
                "score": insp.model_run.score,
                "label": insp.model_run.label,
                "inference_ms": insp.model_run.inference_ms,
            } if insp.model_run else None,
            "decision": {
                "value": insp.decision.decision,
                "reason_code": insp.decision.reason_code,
                "policy_version": insp.decision.policy_version,
            } if insp.decision else None,
            "action": {
                "command_id": insp.control_action.id,
                "command": insp.control_action.command,
                "status": insp.control_action.status,
                "controller_ref": insp.control_action.controller_ref,
            } if insp.control_action else None,
            "verification": {
                "status": insp.control_action.verification.status,
                "evidence": insp.control_action.verification.evidence,
                "latency_ms": insp.control_action.verification.latency_ms,
            } if insp.control_action and insp.control_action.verification else None,
        }

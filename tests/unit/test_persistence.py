"""Unit tests for the SQLite persistence and audit repository."""

import tempfile
from pathlib import Path
import pytest
from industrial_sight.persistence.database import create_db_engine, get_session_factory
from industrial_sight.persistence.repository import InspectionRepository
from industrial_sight.schemas import (
    InspectionResult,
    FrameQuality,
    ModelMetadata,
    PredictionOutput,
    TimingBreakdown,
    DecisionEnum,
    ReasonCode,
)


@pytest.fixture
def temp_repo():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "test_audit.db")
        engine = create_db_engine(db_path)
        factory = get_session_factory(engine)
        yield InspectionRepository(factory)
        engine.dispose()


def test_session_lifecycle(temp_repo):
    sess_id = temp_repo.start_session(mode="dry_run", source="test-file", config_version="v1.0")
    assert sess_id.startswith("sess-")
    temp_repo.end_session(sess_id, status="COMPLETED")


def test_record_and_retrieve_inspection(temp_repo):
    sess_id = temp_repo.start_session(mode="simulation", source="samples")

    record = InspectionResult(
        inspection_id="insp-test-001",
        session_id=sess_id,
        captured_at="2026-10-26T12:00:00Z",
        source_id="sample_defect.png",
        image_hash="hash-abc-123",
        quality=FrameQuality(is_valid=True),
        model=ModelMetadata(name="ConvAutoencoder", version="v1.0"),
        prediction=PredictionOutput(
            label="suspected_defect",
            score=0.92,
            threshold=0.70,
            decision=DecisionEnum.REJECT,
            reason_code=ReasonCode.ANOMALY_ABOVE_THRESHOLD,
        ),
        timing_ms=TimingBreakdown(capture=5.0, preprocess=3.0, inference=30.0, total=38.0),
        action={
            "command_id": "cmd-test-001",
            "command": "ROUTE_REJECT",
            "status": "EXECUTED",
            "controller_ref": "sim-chute-001",
            "idempotency_key": "idemp-001",
        },
        verification={
            "status": "CONFIRMED",
            "evidence": "Sensor verified diverter drop",
            "verified_at": "2026-10-26T12:00:01Z",
        },
    )

    temp_repo.record_inspection(record)
    fetched = temp_repo.get_inspection("insp-test-001")
    assert fetched is not None
    assert fetched["id"] == "insp-test-001"
    assert fetched["decision"]["value"] == "REJECT"
    assert fetched["decision"]["reason_code"] == "ANOMALY_ABOVE_THRESHOLD"
    assert fetched["action"]["status"] == "EXECUTED"
    assert fetched["verification"]["status"] == "CONFIRMED"


def test_list_inspections_with_filter(temp_repo):
    sess_id = temp_repo.start_session(mode="dry_run", source="samples")

    for i, dec in enumerate([DecisionEnum.PASS, DecisionEnum.REJECT, DecisionEnum.REVIEW]):
        rec = InspectionResult(
            inspection_id=f"insp-filter-{i}",
            session_id=sess_id,
            captured_at=f"2026-10-26T12:0{i}:00Z",
            source_id="item.png",
            image_hash="hash",
            quality=FrameQuality(is_valid=True),
            model=ModelMetadata(name="M", version="1"),
            prediction=PredictionOutput(
                label="test",
                score=0.1 if dec == DecisionEnum.PASS else (0.8 if dec == DecisionEnum.REJECT else 0.5),
                threshold=0.70,
                decision=dec,
                reason_code=ReasonCode.NORMAL_INSPECTION,
            ),
            timing_ms=TimingBreakdown(),
        )
        temp_repo.record_inspection(rec)

    rejects = temp_repo.list_inspections(decision_filter="REJECT")
    assert len(rejects) == 1
    assert rejects[0]["id"] == "insp-filter-1"


def test_system_event_recording(temp_repo):
    evt_id = temp_repo.record_system_event(
        level="WARNING",
        component="vision",
        event_code="MODEL_TIMEOUT",
        message="Inference took longer than 100ms",
        correlation_id="corr-999",
    )
    events = temp_repo.list_system_events(limit=10)
    assert len(events) >= 1
    assert events[0]["event_code"] == "MODEL_TIMEOUT"


def test_csv_export(temp_repo, tmp_path):
    sess_id = temp_repo.start_session(mode="dry_run", source="test")
    rec = InspectionResult(
        inspection_id="insp-export-01",
        session_id=sess_id,
        captured_at="2026-10-26T12:00:00Z",
        source_id="export.png",
        image_hash="hash-export",
        quality=FrameQuality(is_valid=True),
        model=ModelMetadata(name="M", version="1"),
        prediction=PredictionOutput(
            label="test",
            score=0.15,
            threshold=0.70,
            decision=DecisionEnum.PASS,
            reason_code=ReasonCode.SCORE_BELOW_ACCEPTANCE,
        ),
        timing_ms=TimingBreakdown(),
    )
    temp_repo.record_inspection(rec)

    csv_file = str(tmp_path / "export_test.csv")
    temp_repo.export_csv(csv_file)
    assert Path(csv_file).exists()
    content = Path(csv_file).read_text(encoding="utf-8")
    assert "insp-export-01" in content
    assert "SCORE_BELOW_ACCEPTANCE" in content

"""End-to-end integration tests for the full IndustrialSight AI pipeline."""

import tempfile
from pathlib import Path
import pytest

from industrial_sight.config import SystemConfig
from industrial_sight.service import InspectionService
from industrial_sight.persistence.database import create_db_engine, get_session_factory
from industrial_sight.persistence.repository import InspectionRepository
from industrial_sight.schemas import DecisionEnum, ActionVerificationStatus


@pytest.fixture
def test_service():
    with tempfile.TemporaryDirectory() as tmpdir:
        db_path = str(Path(tmpdir) / "e2e_test.db")
        engine = create_db_engine(db_path)
        repo = InspectionRepository(get_session_factory(engine))
        config = SystemConfig()
        service = InspectionService(config=config, repository=repo)
        yield service
        engine.dispose()


def test_e2e_normal_sample_inspection(test_service):
    sess_id = test_service.start_session(mode="simulation", source="samples")
    res = test_service.inspect_file("samples/sample_normal.png", session_id=sess_id)

    assert res.prediction.decision == DecisionEnum.PASS
    assert res.quality.is_valid is True
    assert res.action is not None
    assert res.action["command"] == "ROUTE_PASS"
    assert res.action["status"] == "EXECUTED"
    assert res.verification["status"] == ActionVerificationStatus.CONFIRMED.value
    assert res.timing_ms.total > 0.0

    # Verify persisted in database
    persisted = test_service.repo.get_inspection(res.inspection_id)
    assert persisted is not None
    assert persisted["decision"]["value"] == "PASS"
    test_service.end_session(sess_id)


def test_e2e_defect_sample_inspection(test_service):
    sess_id = test_service.start_session(mode="simulation", source="samples")
    res = test_service.inspect_file("samples/sample_defect.png", session_id=sess_id)

    assert res.prediction.decision == DecisionEnum.REJECT
    assert res.action["command"] == "ROUTE_REJECT"
    assert res.action["status"] == "EXECUTED"
    assert res.verification["status"] == ActionVerificationStatus.CONFIRMED.value
    test_service.end_session(sess_id)


def test_e2e_borderline_sample_inspection(test_service):
    sess_id = test_service.start_session(mode="simulation", source="samples")
    res = test_service.inspect_file("samples/sample_borderline.png", session_id=sess_id)

    assert res.prediction.decision == DecisionEnum.REVIEW
    assert res.action is None  # Uncertain items must never actuate sorting diverter
    test_service.end_session(sess_id)


def test_e2e_corrupted_sample_rejection(test_service):
    sess_id = test_service.start_session(mode="dry_run", source="samples")
    res = test_service.inspect_file("samples/sample_corrupted.png", session_id=sess_id)

    assert res.quality.is_valid is False
    assert res.prediction.decision == DecisionEnum.REVIEW
    assert res.action is None
    test_service.end_session(sess_id)

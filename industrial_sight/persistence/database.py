"""Database schema definitions and SQLite session management using SQLAlchemy."""

from datetime import datetime, timezone
from pathlib import Path
from typing import Optional
from sqlalchemy import (
    create_engine,
    Column,
    String,
    Float,
    Integer,
    ForeignKey,
    DateTime,
    Text,
    event,
    Index,
)
from sqlalchemy.orm import declarative_base, sessionmaker, relationship, Session

Base = declarative_base()


class InspectionSessionModel(Base):
    __tablename__ = "inspection_sessions"

    id = Column(String(64), primary_key=True)
    started_at = Column(String(64), nullable=False)
    ended_at = Column(String(64), nullable=True)
    source = Column(String(64), nullable=False)
    mode = Column(String(32), nullable=False)
    config_version = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)

    inspections = relationship("InspectionModel", back_populates="session", cascade="all, delete-orphan")


class InspectionModel(Base):
    __tablename__ = "inspections"

    id = Column(String(64), primary_key=True)
    session_id = Column(String(64), ForeignKey("inspection_sessions.id"), nullable=False, index=True)
    captured_at = Column(String(64), nullable=False, index=True)
    source_id = Column(String(128), nullable=False)
    image_hash = Column(String(64), nullable=True)
    frame_quality = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)

    session = relationship("InspectionSessionModel", back_populates="inspections")
    model_run = relationship("ModelRunModel", back_populates="inspection", uselist=False, cascade="all, delete-orphan")
    decision = relationship("DecisionModel", back_populates="inspection", uselist=False, cascade="all, delete-orphan")
    control_action = relationship("ControlActionModel", back_populates="inspection", uselist=False, cascade="all, delete-orphan")


class ModelRunModel(Base):
    __tablename__ = "model_runs"

    id = Column(String(64), primary_key=True)
    inspection_id = Column(String(64), ForeignKey("inspections.id"), nullable=False, unique=True)
    model_name = Column(String(64), nullable=False)
    model_version = Column(String(64), nullable=False)
    score = Column(Float, nullable=False)
    label = Column(String(64), nullable=False)
    inference_ms = Column(Float, nullable=False)
    threshold = Column(Float, nullable=False)

    inspection = relationship("InspectionModel", back_populates="model_run")


class DecisionModel(Base):
    __tablename__ = "decisions"

    id = Column(String(64), primary_key=True)
    inspection_id = Column(String(64), ForeignKey("inspections.id"), nullable=False, unique=True)
    decision = Column(String(16), nullable=False, index=True)  # PASS, REJECT, REVIEW
    reason_code = Column(String(64), nullable=False)
    policy_version = Column(String(64), nullable=False)
    created_at = Column(String(64), nullable=False)

    inspection = relationship("InspectionModel", back_populates="decision")


class ControlActionModel(Base):
    __tablename__ = "control_actions"

    id = Column(String(64), primary_key=True)
    inspection_id = Column(String(64), ForeignKey("inspections.id"), nullable=False, unique=True)
    idempotency_key = Column(String(128), nullable=False, unique=True, index=True)
    command = Column(String(64), nullable=False)
    status = Column(String(32), nullable=False)
    controller_ref = Column(String(128), nullable=True)
    created_at = Column(String(64), nullable=False)

    inspection = relationship("InspectionModel", back_populates="control_action")
    verification = relationship("VerificationModel", back_populates="control_action", uselist=False, cascade="all, delete-orphan")


class VerificationModel(Base):
    __tablename__ = "verification_results"

    id = Column(String(64), primary_key=True)
    action_id = Column(String(64), ForeignKey("control_actions.id"), nullable=False, unique=True)
    status = Column(String(32), nullable=False)  # CONFIRMED, FAILED, UNKNOWN
    evidence = Column(Text, nullable=False)
    latency_ms = Column(Float, nullable=False)
    verified_at = Column(String(64), nullable=False)

    control_action = relationship("ControlActionModel", back_populates="verification")


class SystemEventModel(Base):
    __tablename__ = "system_events"

    id = Column(String(64), primary_key=True)
    timestamp = Column(String(64), nullable=False, index=True)
    level = Column(String(16), nullable=False)
    component = Column(String(64), nullable=False)
    event_code = Column(String(64), nullable=False, index=True)
    correlation_id = Column(String(64), nullable=True)
    message = Column(Text, nullable=False)


class EvaluationRunModel(Base):
    __tablename__ = "evaluation_runs"

    id = Column(String(64), primary_key=True)
    dataset_version = Column(String(64), nullable=False)
    model_version = Column(String(64), nullable=False)
    config_version = Column(String(64), nullable=False)
    metrics_json = Column(Text, nullable=False)
    created_at = Column(String(64), nullable=False)


def create_db_engine(db_path: str = "data/industrial_sight.db"):
    """Create SQLAlchemy engine with SQLite foreign key enforcement."""
    path = Path(db_path)
    path.parent.mkdir(parents=True, exist_ok=True)
    engine = create_engine(f"sqlite:///{path.resolve()}", connect_args={"check_same_thread": False})

    # Enable SQLite foreign key constraints
    @event.listens_for(engine, "connect")
    def set_sqlite_pragma(dbapi_connection, connection_record):
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.close()

    Base.metadata.create_all(engine)
    return engine


def get_session_factory(engine):
    return sessionmaker(autocommit=False, autoflush=False, bind=engine)

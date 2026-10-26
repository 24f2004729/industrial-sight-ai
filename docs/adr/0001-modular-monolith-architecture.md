# ADR 0001: Modular Monolith Architecture

## Status
Accepted

## Context
IndustrialSight AI integrates image capture, deep learning inference, policy evaluation, actuator control, data persistence, and UI. Distributed microservices introduce network latency, RPC serialization overhead, and operational complexity unsuitable for an edge prototype.

## Decision
Adopt a Python-based Modular Monolith where components (`capture`, `vision`, `decision`, `control`, `verification`, `persistence`) communicate via typed in-memory contracts and Pydantic schemas. REST API and UI wrap the unified `InspectionService`.

## Consequences
- Fast sub-millisecond inter-module communication.
- Deterministic testing without external broker dependencies.
- Clear migration path to distributed edge services if conveyor lines require dedicated controller nodes.

"""Unit tests for production observability headers and lifespan startup warmup."""

from __future__ import annotations

from fastapi.testclient import TestClient

from api.ai_bridge import app


def test_health_includes_process_time_header_and_lifespan_warmup() -> None:
    with TestClient(app) as client:
        res = client.get("/api/v1/health")
        assert res.status_code == 200
        assert "X-Process-Time-Ms" in res.headers
        elapsed = float(res.headers["X-Process-Time-Ms"])
        assert elapsed >= 0.0

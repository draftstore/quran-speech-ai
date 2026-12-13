from fastapi.testclient import TestClient

from src.api_server import app


def test_dashboard_root_returns_html() -> None:
    client = TestClient(app)
    response = client.get("/")
    assert response.status_code == 200
    assert "text/html" in response.headers.get("content-type", "")
    assert "QuranAI Tajweed" in response.text

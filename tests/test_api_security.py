import time
from fastapi.testclient import TestClient

from src import api_server


def test_api_blocks_disguised_executable_as_mp3(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    api_server._SECURITY_EVENTS.clear()
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})
    client = TestClient(api_server.app)

    resp = client.post(
        "/v1/evaluate",
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("fake.mp3", b"MZ\x90\x00not_real_audio", "audio/mpeg")},
    )
    assert resp.status_code == 400
    assert "magic-byte" in resp.json()["detail"].lower()
    assert any(e["event"] == "PREFLIGHT_BLOCKED" for e in api_server._SECURITY_EVENTS)


def test_api_enforces_rate_limit(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    api_server._SECURITY_EVENTS.clear()
    monkeypatch.setattr(api_server, "RATE_LIMIT_PER_MIN", 2)
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})
    client = TestClient(api_server.app)

    for _ in range(2):
        r = client.post(
            "/v1/evaluate",
            data={"surah": "112", "ayah": "1"},
            files={"audio": ("fake.mp3", b"MZ\x90\x00", "audio/mpeg")},
        )
        assert r.status_code == 400

    blocked = client.post(
        "/v1/evaluate",
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("fake.mp3", b"MZ\x90\x00", "audio/mpeg")},
    )
    assert blocked.status_code == 429
    assert any(e["event"] == "RATE_LIMIT_EXCEEDED" for e in api_server._SECURITY_EVENTS)


def test_api_blocks_xff_spoofing_from_untrusted_client(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    monkeypatch.setattr(api_server, "RATE_LIMIT_PER_MIN", 2)
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})
    client = TestClient(api_server.app)

    for idx in range(2):
        r = client.post(
            "/v1/evaluate",
            headers={"X-Forwarded-For": f"198.51.100.{idx + 1}"},
            data={"surah": "112", "ayah": "1"},
            files={"audio": ("fake.mp3", b"MZ\x90\x00", "audio/mpeg")},
        )
        assert r.status_code == 400

    blocked = client.post(
        "/v1/evaluate",
        headers={"X-Forwarded-For": "198.51.100.99"},
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("fake.mp3", b"MZ\x90\x00", "audio/mpeg")},
    )
    assert blocked.status_code == 429


def test_api_enforces_concurrency_limit(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    api_server._SECURITY_EVENTS.clear()
    monkeypatch.setattr(api_server, "RATE_LIMIT_PER_MIN", 60)
    monkeypatch.setattr(api_server, "MAX_CONCURRENT_INFERENCES", 1)
    monkeypatch.setattr(api_server, "_ACTIVE_INFERENCES", 1)
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})
    client = TestClient(api_server.app)

    valid_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 64
    resp = client.post(
        "/v1/evaluate",
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("heavy.mp3", valid_mp3, "audio/mpeg")},
    )
    assert resp.status_code == 503
    assert any(e["event"] == "CONCURRENCY_SATURATED" for e in api_server._SECURITY_EVENTS)


def test_api_returns_400_for_polyglot_corrupt_audio(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    api_server._SECURITY_EVENTS.clear()
    monkeypatch.setattr(api_server, "RATE_LIMIT_PER_MIN", 60)
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})
    client = TestClient(api_server.app)

    polyglot = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\xff\x00NOT_VALID_AUDIO_FRAMES" * 32
    resp = client.post(
        "/v1/evaluate",
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("polyglot.mp3", polyglot, "audio/mpeg")},
    )
    assert resp.status_code == 400
    assert any(e["event"] == "CORRUPT_AUDIO_STREAM" for e in api_server._SECURITY_EVENTS)


def test_api_enforces_hard_inference_timeout(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    monkeypatch.setattr(api_server, "RATE_LIMIT_PER_MIN", 60)
    monkeypatch.setattr(api_server, "INFERENCE_TIMEOUT_SEC", 0.05)
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})

    def _slow_inference(*_args, **_kwargs):
        time.sleep(0.25)
        return {"overall_score": 100.0}

    monkeypatch.setattr(api_server, "_run_single_ayah_inference", _slow_inference)
    client = TestClient(api_server.app)

    valid_mp3 = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 64
    resp = client.post(
        "/v1/evaluate",
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("ok.mp3", valid_mp3, "audio/mpeg")},
    )
    assert resp.status_code == 504


def test_strip_sensitive_ml_fields_preserves_coaching_payload():
    payload = {
        "session_id": "abc",
        "overall_score": 96.5,
        "raw_logits": [[0.1, 0.2]],
        "results": [{"ayah": 1, "log_probs": [-0.5], "score": 96.5}],
    }
    clean = api_server._strip_sensitive_ml_fields(payload)
    assert clean["session_id"] == "abc"
    assert clean["overall_score"] == 96.5
    assert "raw_logits" not in clean
    assert "log_probs" not in clean["results"][0]
    assert clean["results"][0]["score"] == 96.5


def test_api_rejects_oversized_upload_before_decode(monkeypatch):
    api_server._RATE_BUCKETS.clear()
    api_server._SECURITY_EVENTS.clear()
    monkeypatch.setattr(api_server, "RATE_LIMIT_PER_MIN", 60)
    monkeypatch.setattr(api_server, "MAX_UPLOAD_BYTES", 1024)
    monkeypatch.setitem(api_server._STATE, "verses", {(112, 1): "???? ???? ??????? ??????"})
    client = TestClient(api_server.app)

    huge_payload = b"ID3\x03\x00\x00\x00\x00\x00\x00" + b"\x00" * 2048
    resp = client.post(
        "/v1/evaluate",
        data={"surah": "112", "ayah": "1"},
        files={"audio": ("huge.mp3", huge_payload, "audio/mpeg")},
    )
    assert resp.status_code == 413
    assert any(e["event"] == "UPLOAD_TOO_LARGE" for e in api_server._SECURITY_EVENTS)

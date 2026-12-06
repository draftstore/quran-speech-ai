import io
import numpy as np
import soundfile as sf
from fastapi.testclient import TestClient

from api.ai_bridge import BridgeScheduler, app, runtime


def _make_wav_bytes(duration_sec: float = 3.0, sr: int = 16000) -> bytes:
    t = np.linspace(0, duration_sec, int(sr * duration_sec), endpoint=False, dtype=np.float32)
    wave = 0.2 * np.sin(2 * np.pi * 220.0 * t).astype(np.float32)
    buf = io.BytesIO()
    sf.write(buf, wave, sr, format="WAV")
    return buf.getvalue()


class _StubGate:
    def analyze_turn(self, trimmed_audio, current_rule, all_rules):
        return {
            "route": "QURAN_RECITATION",
            "transcript": current_rule["uthmani"],
            "text": current_rule["uthmani"],
            "confidence": 0.99,
            "is_valid": True,
        }


class _StubCoach:
    def respond(self, user_text_bn, session_context):
        return {"reply_bn": f"Received: {user_text_bn}", "action": "CONTINUE"}


client = TestClient(app)


def test_health_endpoint():
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["builtin_surah_1_ayahs"] == 7
    assert "scheduler" in body


def test_system_info_endpoint(monkeypatch):
    monkeypatch.setenv("QURANAI_VERSION", "1.2.0")
    monkeypatch.setenv("QURANAI_ENV", "staging")
    res = client.get("/api/v1/system/info")
    assert res.status_code == 200
    body = res.json()
    assert body["version"] == "1.2.0"
    assert body["release_tag"] == "v1.2.0"
    assert body["environment"] == "staging"
    assert "models" in body
    assert "scheduler" in body


def test_scheduler_run_once():
    sched = BridgeScheduler(interval_sec=5.0)
    sched.run_once()
    assert sched.tick_count == 1
    assert sched.last_status == "healthy"
    assert sched.last_tick_at is not None


def test_get_surah_1_ayahs():
    res = client.get("/api/v1/surah/1/ayahs")
    assert res.status_code == 200
    assert res.json()["total_ayahs"] == 7


def test_evaluate_surah_1_ayah_1_with_stub_gate(monkeypatch):
    monkeypatch.setattr(runtime, "_gate", _StubGate())
    wav_bytes = _make_wav_bytes(duration_sec=3.0)
    res = client.post(
        "/api/v1/evaluate",
        data={"surah_id": "1", "ayah_id": "1", "attempt_num": "1"},
        files={"audio": ("recitation.wav", wav_bytes, "audio/wav")},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["surah_id"] == 1
    assert body["ayah_id"] == 1
    assert body["audio_duration_sec"] >= 2.9
    assert isinstance(body["score_pct"], float)


def test_evaluate_unbundled_surah_2_requires_uthmani():
    wav_bytes = _make_wav_bytes(duration_sec=2.0)
    res = client.post(
        "/api/v1/evaluate",
        data={"surah_id": "2", "ayah_id": "1"},
        files={"audio": ("baqarah.wav", wav_bytes, "audio/wav")},
    )
    assert res.status_code == 422


def test_evaluate_dynamic_surah_112_with_uthmani(monkeypatch):
    monkeypatch.setattr(runtime, "_gate", _StubGate())
    wav_bytes = _make_wav_bytes(duration_sec=2.5)
    res = client.post(
        "/api/v1/evaluate",
        data={
            "surah_id": "112",
            "ayah_id": "1",
            "uthmani": "???? ???? ??????? ??????",
        },
        files={"audio": ("ikhlas.wav", wav_bytes, "audio/wav")},
    )
    assert res.status_code == 200
    assert res.json()["surah_id"] == 112


def test_api_key_protection(monkeypatch):
    monkeypatch.setenv("QURANAI_API_KEY", "secret-laravel-key")
    res_unauth = client.get("/api/v1/surah/1/ayahs")
    assert res_unauth.status_code == 401
    res_ok = client.get("/api/v1/surah/1/ayahs", headers={"X-API-Key": "secret-laravel-key"})
    assert res_ok.status_code == 200


def test_coach_chat_endpoint(monkeypatch):
    monkeypatch.setattr(runtime, "_coach", _StubCoach())
    res = client.post(
        "/api/v1/coach/chat",
        json={"user_text_bn": "??? ???? ???? ???", "session_context": {"ayah": 1}},
    )
    assert res.status_code == 200
    assert res.json()["action"] == "CONTINUE"

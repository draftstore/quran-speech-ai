import asyncio
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse, HTMLResponse, StreamingResponse
from pydantic import BaseModel

ROOT = Path(__file__).resolve().parent.parent
RECORDINGS_DIR = ROOT / "recordings"
DATA_DIR = ROOT / "data"
TELEMETRY_LOG = RECORDINGS_DIR / "sessions_log.jsonl"
CURATION_LOG = RECORDINGS_DIR / "gold_curation.jsonl"
PROGRESS_FILE = DATA_DIR / "user_progress.json"
DASHBOARD_HTML = Path(__file__).resolve().parent / "dashboard.html"

RECORDINGS_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(title="QuranAI Live Control Tower", version="1.1.0")


class CuratePayload(BaseModel):
    audio_path: str
    student_name: str = "unknown"
    ayah: int = 1
    predicted_text: str = ""
    score_pct: float = 0.0
    label: str = "gold"  # gold | reject


def _normalize_record(raw: Dict[str, Any]) -> Dict[str, Any]:
    if "route" not in raw:
        raw["route"] = (
            "BENGALI_CONVERSATION" if "user_text_bn" in raw else "ARABIC_RECITATION"
        )
    raw.setdefault("student_name", "demo_student")
    raw.setdefault("guardrail_flag", "OK")
    return raw


def _read_recent_logs(limit: int = 200) -> List[Dict[str, Any]]:
    if not TELEMETRY_LOG.exists():
        return []
    records: List[Dict[str, Any]] = []
    with open(TELEMETRY_LOG, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            line = line.strip()
            if not line:
                continue
            try:
                records.append(_normalize_record(json.loads(line)))
            except json.JSONDecodeError:
                continue
    return records[-limit:][::-1]


def _read_student_profiles() -> List[Dict[str, Any]]:
    """data/user_progress.json থেকে সব শিক্ষার্থীর (Siam, Panna ইত্যাদি) প্রোফাইল ও স্কোর পড়ে।"""
    if not PROGRESS_FILE.exists():
        return []
    try:
        raw = json.loads(PROGRESS_FILE.read_text(encoding="utf-8"))
    except Exception:
        return []

    students: List[Dict[str, Any]] = []
    if not isinstance(raw, dict):
        return students

    for user_id, udata in raw.items():
        if not isinstance(udata, dict):
            continue
        # user_progress.json-এ সরাসরি আয়াত ডিক্ট বা {"ayahs": {...}} যেকোনো ফরম্যাট সাপোর্ট করবে
        ayah_map = (
            udata.get("ayahs", udata) if isinstance(udata.get("ayahs"), dict) else udata
        )
        ayah_rows = []
        mastered = 0
        total_attempts = 0
        scores = []

        for k, info in ayah_map.items():
            if not isinstance(info, dict):
                continue
            best = float(info.get("best_score", 0.0))
            attempts = int(info.get("attempts", 0))
            status = str(info.get("status", "in_progress"))
            if status == "mastered":
                mastered += 1
            total_attempts += attempts
            scores.append(best)
            ayah_rows.append(
                {
                    "ayah": str(k),
                    "best_score": round(best, 1),
                    "attempts": attempts,
                    "status": status,
                }
            )

        ayah_rows.sort(key=lambda x: int(x["ayah"]) if x["ayah"].isdigit() else 999)
        avg_best = round(sum(scores) / len(scores), 1) if scores else 0.0

        students.append(
            {
                "student_name": user_id,
                "mastered_count": mastered,
                "tracked_ayahs": len(ayah_rows),
                "total_attempts": total_attempts,
                "avg_best_score": avg_best,
                "ayahs": ayah_rows,
            }
        )

    students.sort(
        key=lambda s: (s["mastered_count"], s["avg_best_score"]), reverse=True
    )
    return students


@app.get("/", response_class=HTMLResponse)
async def serve_dashboard():
    if not DASHBOARD_HTML.exists():
        return HTMLResponse("<h2>api/dashboard.html পাওয়া যায়নি।</h2>", status_code=404)
    return HTMLResponse(DASHBOARD_HTML.read_text(encoding="utf-8"))


@app.get("/api/logs")
async def get_logs(limit: int = 200):
    return {"logs": _read_recent_logs(limit=limit)}


@app.get("/api/students")
async def get_students():
    return {"students": _read_student_profiles()}


@app.get("/api/live-stream")
async def live_stream():
    async def event_generator():
        last_pos = TELEMETRY_LOG.stat().st_size if TELEMETRY_LOG.exists() else 0
        idle_ticks = 0

        while True:
            if TELEMETRY_LOG.exists():
                current_size = TELEMETRY_LOG.stat().st_size
                if current_size < last_pos:
                    last_pos = 0

                if current_size > last_pos:
                    with open(
                        TELEMETRY_LOG, "r", encoding="utf-8", errors="replace"
                    ) as f:
                        f.seek(last_pos)
                        new_lines = f.readlines()
                        last_pos = f.tell()

                    for line in new_lines:
                        line = line.strip()
                        if not line:
                            continue
                        try:
                            obj = _normalize_record(json.loads(line))
                            yield f"data: {json.dumps(obj, ensure_ascii=False)}\n\n"
                        except json.JSONDecodeError:
                            continue
                    idle_ticks = 0
                else:
                    idle_ticks += 1
            else:
                idle_ticks += 1

            if idle_ticks >= 30:
                yield ": keepalive\n\n"
                idle_ticks = 0

            await asyncio.sleep(0.4)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@app.get("/api/audio/{filename}")
async def get_audio_file(filename: str):
    safe_name = Path(filename).name
    target = (RECORDINGS_DIR / safe_name).resolve()
    if not str(target).startswith(str(RECORDINGS_DIR.resolve())) or not target.exists():
        raise HTTPException(status_code=404, detail="অডিও ফাইল পাওয়া যায়নি।")
    return FileResponse(target, media_type="audio/wav", filename=safe_name)


@app.post("/api/curate")
async def curate_sample(payload: CuratePayload):
    entry = {
        "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        **payload.model_dump(),
    }
    with open(CURATION_LOG, "a", encoding="utf-8") as f:
        f.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return {"status": "saved", "label": payload.label}

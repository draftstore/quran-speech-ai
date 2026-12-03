import json
from datetime import datetime, timezone
from pathlib import Path

PROGRESS_FILE = Path("data/user_progress.json")


class UserProgressTracker:
    """ইউজারের প্রতিটা আয়াতের প্রগ্রেস ও ইমপ্রুভমেন্ট (%) ট্র্যাক করে।"""

    def __init__(self, user_id: str = "demo_user"):
        self.user_id = user_id
        self.data = self._load()
        if user_id not in self.data:
            self.data[user_id] = {"surah_fatiha": {}}

    def _load(self) -> dict:
        if PROGRESS_FILE.exists():
            with open(PROGRESS_FILE, "r", encoding="utf-8") as f:
                return json.load(f)
        return {}

    def _save(self):
        PROGRESS_FILE.parent.mkdir(parents=True, exist_ok=True)
        with open(PROGRESS_FILE, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)

    def record_attempt(self, ayah: int, score_pct: float, passed: bool) -> dict:
        key = str(ayah)
        surah_data = self.data[self.user_id]["surah_fatiha"]

        if key not in surah_data:
            surah_data[key] = {
                "attempts": 0,
                "last_score": None,
                "best_score": 0.0,
                "status": "in_progress",
                "updated_at": None,
            }

        entry = surah_data[key]
        prev_score = entry["last_score"]
        improvement = (
            round(score_pct - prev_score, 1) if prev_score is not None else 0.0
        )

        entry["attempts"] += 1
        entry["last_score"] = round(score_pct, 1)
        entry["best_score"] = round(max(entry["best_score"], score_pct), 1)
        if passed:
            entry["status"] = "mastered"
        entry["updated_at"] = datetime.now(timezone.utc).isoformat()

        self._save()

        return {
            "attempts": entry["attempts"],
            "prev_score": prev_score,
            "current_score": round(score_pct, 1),
            "best_score": entry["best_score"],
            "improvement": improvement,
        }

    def mark_satisfied(self, ayah: int):
        key = str(ayah)
        surah_data = self.data[self.user_id]["surah_fatiha"]
        if key in surah_data:
            surah_data[key]["status"] = "satisfied_moved_on"
            surah_data[key]["updated_at"] = datetime.now(timezone.utc).isoformat()
            self._save()

    def get_summary(self) -> list:
        surah_data = self.data[self.user_id]["surah_fatiha"]
        return sorted(
            [(int(k), v) for k, v in surah_data.items()],
            key=lambda x: x[0],
        )

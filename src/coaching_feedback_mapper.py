from __future__ import annotations

from typing import Any

RED_THRESHOLD = -6.0
YELLOW_THRESHOLD = -2.5

# Zero-jargon Bangla coaching tips + 2D Mouth X-Ray articulatory zones
MAKHRAJ_COACH_MAP: dict[str, dict[str, str]] = {
    "ص → س": {
        "bangla_tip": "শব্দটা আরেকটু মোটা ও ভরাট করে বলুন (পাতলা 'স' নয়)",
        "xray_zone": "heavy_blade_palate",
        "target_hint": "জিহ্বার পেছনের দিক একটু উঁচু করুন",
    },
    "ق → ك": {
        "bangla_tip": "গলার একটু ভেতর থেকে ভারী 'ক্ব' বলুন, হালকা 'ক' নয়",
        "xray_zone": "uvula_tongue_root",
        "target_hint": "জিহ্বার গোড়া পেছনের তালুতে লাগান",
    },
    "ع → ء": {
        "bangla_tip": "গলার মাঝখান হালকা চেপে 'আ' উচ্চারণ করুন",
        "xray_zone": "mid_throat_pharynx",
        "target_hint": "গলার মাঝখান সামান্য সংকুচিত করুন",
    },
    "ض → د": {
        "bangla_tip": "জিহ্বার পাশ উপরের দাঁতের গোড়ায় লাগিয়ে ভারী 'দ' বলুন",
        "xray_zone": "side_tongue_molars",
        "target_hint": "জিহ্বার কিনারা উপরের মাড়িতে স্পর্শ করুন",
    },
    "ط → ت": {
        "bangla_tip": "জিহ্বা ভারী করে মোটা 'ত্ব' বলুন, হালকা 'ত' নয়",
        "xray_zone": "heavy_tip_alveolar",
        "target_hint": "জিহ্বার আগা দাঁতের গোড়ায় শক্ত করে লাগান",
    },
    "ظ → ز": {
        "bangla_tip": "জিহ্বার আগা সামনের দাঁতের মাঝে এনে মোটা করে বলুন",
        "xray_zone": "interdental_heavy",
        "target_hint": "জিহ্বার আগা উপরের দাঁতের প্রান্তে রাখুন",
    },
}

DEFAULT_COACH_ENTRY = {
    "bangla_tip": "শব্দটি আরেকটু স্পষ্ট ও ধীরগতিতে উচ্চারণ করুন",
    "xray_zone": "general_oral",
    "target_hint": "ক্বারীর উচ্চারণ শুনে একইভাবে বলুন",
}


def lpr_to_severity(lpr_margin: float) -> str:
    """Map raw LPR margin to traffic-light severity."""
    if lpr_margin <= RED_THRESHOLD:
        return "red"
    if lpr_margin <= YELLOW_THRESHOLD:
        return "yellow"
    return "green"


def lpr_to_tuner_needle(lpr_margin: float) -> float:
    """
    Convert LPR margin into a 0.0–1.0 Guitar Tuner needle value.
    1.0 = perfect lock (green), 0.0 = severe Makhraj miss (<= -10.0).
    """
    if lpr_margin >= 0.0:
        return 1.0
    clamped = max(lpr_margin, -10.0)
    return round(1.0 + (clamped / 10.0), 3)


def map_makhraj_to_coaching(
    gop_result: dict[str, Any],
    max_tips: int = 2,
) -> dict[str, Any]:
    """
    Transform raw evaluate_makhraj_gop() output into user-friendly,
    zero-jargon Bangla coaching feedback with Guitar Tuner & Mouth X-Ray payloads.
    """
    raw_findings = list(gop_result.get("findings", []))
    checked = int(gop_result.get("checked_phonemes", 0))

    # Sort worst LPR margin first
    sorted_findings = sorted(raw_findings, key=lambda x: float(x.get("lpr_margin", 0.0)))

    red_count = 0
    yellow_count = 0
    mapped_items: list[dict[str, Any]] = []

    for item in sorted_findings:
        lpr = float(item.get("lpr_margin", 0.0))
        severity = lpr_to_severity(lpr)
        if severity == "green":
            continue
        if severity == "red":
            red_count += 1
        else:
            yellow_count += 1

        pair = str(item.get("arabic_pair", "")).strip()
        coach = MAKHRAJ_COACH_MAP.get(pair, DEFAULT_COACH_ENTRY)

        mapped_items.append(
            {
                "word_uthmani": str(item.get("word_uthmani", "")),
                "severity": severity,
                "badge": "🔴" if severity == "red" else "🟡",
                "bangla_tip": coach["bangla_tip"],
                "tuner_needle": lpr_to_tuner_needle(lpr),
                "tuner_locked": False,
                "xray": {
                    "zone": coach["xray_zone"],
                    "target_hint": coach["target_hint"],
                    "alignment_pct": int(round(lpr_to_tuner_needle(lpr) * 100)),
                },
                "debug_pair": pair,
                "debug_lpr": round(lpr, 3),
            }
        )

    # Only RED errors deduct from the user's score (prevents false-alarm frustration)
    score_pct = round((1.0 - red_count / checked) * 100.0, 2) if checked > 0 else 100.0
    if red_count == 0 and yellow_count == 0:
        overall_status = "green"
        summary_bangla = "মাশাআল্লাহ! একদম শুদ্ধ হয়েছে — পরের আয়াতে যান।"
    elif red_count == 0:
        overall_status = "yellow"
        summary_bangla = "প্রায় শুদ্ধ হয়েছে! নিচের ছোট্ট টিপসটা দেখলে আরও সুন্দর হবে।"
    else:
        overall_status = "red"
        summary_bangla = "এই ১–২টি শব্দ একটু ঠিক করে আরেকবার পড়ুন।"

    return {
        "overall_status": overall_status,
        "score_pct": max(0.0, score_pct),
        "summary_bangla": summary_bangla,
        "red_errors": red_count,
        "yellow_tips": yellow_count,
        "top_coaching_items": mapped_items[:max_tips],
    }

from __future__ import annotations

import csv
from pathlib import Path
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill


def _load_csv(path: Path) -> list[dict[str, str]]:
    if not path.exists():
        return []
    with path.open("r", encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _style_header(ws, row_idx: int, num_cols: int) -> None:
    fill = PatternFill("solid", fgColor="1F4E78")
    font = Font(bold=True, color="FFFFFF", size=11)
    for col in range(1, num_cols + 1):
        cell = ws.cell(row=row_idx, column=col)
        cell.fill = fill
        cell.font = font
        cell.alignment = Alignment(horizontal="center", vertical="center")


def _autofit(ws) -> None:
    for col in ws.columns:
        max_len = max((len(str(c.value or "")) for c in col), default=10)
        ws.column_dimensions[col[0].column_letter].width = min(max_len + 4, 48)


def build_dashboard(root: Path | None = None) -> Path:
    root = (root or Path(".")).resolve()
    t1_tracker = _load_csv(root / "data" / "tier1_bengali_hujurs" / "surah_tracker.csv")
    t2_eval = _load_csv(root / "data" / "tier2_learners" / "eval_results.csv")
    t2_labels = _load_csv(root / "data" / "tier2_learners" / "ustad_labels.csv")

    label_map = {r["sample_id"]: r for r in t2_labels}

    # Compute Tier-1 KPIs
    t1_tested = sum(int(r.get("tested", 0) or 0) for r in t1_tracker)
    t1_passed = sum(int(r.get("passed", 0) or 0) for r in t1_tracker)
    t1_pass_rate = round((t1_passed / t1_tested) * 100.0, 2) if t1_tested else 0.0

    # Compute Tier-2 Confusion Matrix & F1
    tp = fp = tn = fn = pending = 0
    for r in t2_eval:
        gt = label_map.get(r["sample_id"], {}).get("ustad_label", "PENDING").strip().upper()
        pred = r.get("model_pred", "RIGHT").strip().upper()
        if gt not in ("RIGHT", "WRONG"):
            pending += 1
        elif gt == "WRONG" and pred == "WRONG":
            tp += 1
        elif gt == "RIGHT" and pred == "WRONG":
            fp += 1
        elif gt == "RIGHT" and pred == "RIGHT":
            tn += 1
        elif gt == "WRONG" and pred == "RIGHT":
            fn += 1

    precision = round((tp / (tp + fp)) * 100.0, 2) if (tp + fp) else 0.0
    recall = round((tp / (tp + fn)) * 100.0, 2) if (tp + fn) else 0.0
    f1 = round((2 * precision * recall) / (precision + recall), 2) if (precision + recall) else 0.0

    wb = Workbook()

    # Sheet 1: Executive Summary
    ws1 = wb.active
    ws1.title = "01_Executive_Summary"
    ws1.append(["QuranAI Speech Evaluation ? Executive Dashboard", "", ""])
    ws1["A1"].font = Font(bold=True, size=14, color="1F4E78")
    ws1.append([])
    ws1.append(["Metric Category", "KPI", "Value"])
    _style_header(ws1, 3, 3)

    kpis = [
        (
            "Tier-1 (Reciters)",
            "Surahs Validated",
            len([r for r in t1_tracker if int(r.get("tested", 0) or 0) > 0]),
        ),
        ("Tier-1 (Reciters)", "Total Recitations Tested", t1_tested),
        ("Tier-1 (Reciters)", "Overall Pass Rate (%)", f"{t1_pass_rate:.2f}%"),
        ("Tier-2 (Learners)", "Total Learner Samples", len(t2_eval)),
        ("Tier-2 (Learners)", "Ustad Labeled / Pending", f"{tp + fp + tn + fn} / {pending}"),
        ("Tier-2 (Learners)", "TP (Caught Error) | FN (Missed)", f"{tp} | {fn}"),
        ("Tier-2 (Learners)", "TN (Correct OK) | FP (False Alarm)", f"{tn} | {fp}"),
        ("Tier-2 (Learners)", "Precision (%)", f"{precision:.2f}%"),
        ("Tier-2 (Learners)", "Recall (%)", f"{recall:.2f}%"),
        ("Tier-2 (Learners)", "F1-Score (%)", f"{f1:.2f}%"),
    ]
    for row in kpis:
        ws1.append(list(row))
    _autofit(ws1)

    # Sheet 2: Tier-1 Surah Coverage
    ws2 = wb.create_sheet("02_Tier1_Surah_Coverage")
    if t1_tracker:
        headers = list(t1_tracker[0].keys())
        ws2.append(headers)
        _style_header(ws2, 1, len(headers))
        for r in t1_tracker:
            ws2.append([r.get(h, "") for h in headers])
    else:
        ws2.append(["No Tier-1 tracker data yet."])
    _autofit(ws2)

    # Sheet 3: Tier-2 Learner Logs
    ws3 = wb.create_sheet("03_Tier2_Learner_Logs")
    t2_headers = [
        "sample_id",
        "surah",
        "ayah_range",
        "score_pct",
        "red_errors",
        "yellow_tips",
        "checked_phonemes",
        "model_pred",
        "ustad_label",
        "error_type",
        "target_letter",
        "report_json",
        "top_flags",
    ]
    ws3.append(t2_headers)
    _style_header(ws3, 1, len(t2_headers))
    for r in t2_eval:
        lbl = label_map.get(r["sample_id"], {})
        ws3.append(
            [
                r.get("sample_id", ""),
                r.get("surah", ""),
                r.get("ayah_range", ""),
                r.get("score_pct", ""),
                r.get("red_errors", ""),
                r.get("yellow_tips", ""),
                r.get("checked_phonemes", ""),
                r.get("model_pred", ""),
                lbl.get("ustad_label", "PENDING"),
                lbl.get("error_type", ""),
                lbl.get("target_letter", ""),
                f"data/tier2_learners/reports/{r.get('sample_id', '')}.json",
                r.get("top_flags", ""),
            ]
        )
    _autofit(ws3)

    out_dir = root / "reports"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "QuranAI_Eval_Dashboard.xlsx"
    wb.save(out_path)
    print(f"  -> Excel Dashboard updated -> {out_path}", flush=True)
    return out_path


if __name__ == "__main__":
    build_dashboard()

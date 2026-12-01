import pandas as pd
from pathlib import Path

REPORT_DIR = Path(r"D:\QuranAI\reports")
INPUT = REPORT_DIR / "audio_integrity_report.csv"
OUTPUT = REPORT_DIR / "audio_error_analysis.txt"

df = pd.read_csv(INPUT, low_memory=False)

df["dataset"] = (
    df["file_path"]
    .str.replace(r"^E:\\Dataset\\", "", regex=True)
    .str.split(r"\\|::", regex=True)
    .str[0]
)

df["extension"] = df["file_path"].str.extract(r"(\.[a-zA-Z0-9]+)$")[0].str.lower()

warnings = df[df["status"] == "WARNING"].copy()
errors = df[df["status"] == "DECODE_ERROR"]

frames = (
    warnings["details"]
    .str.extract(r"Expected (\d+) frames; decoded (\d+)")
    .astype(float)
)

warnings["frame_difference"] = frames[1] - frames[0]

warnings["difference_percent"] = (
    warnings["frame_difference"].abs() / frames[0].replace(0, float("nan"))
) * 100

sections = [
    ("TOTAL RECORDS", str(len(df))),
    ("OVERALL STATUS", df["status"].value_counts().to_string()),
    ("DATASET-WISE RESULTS", pd.crosstab(df["dataset"], df["status"]).to_string()),
    ("EXTENSION-WISE RESULTS", pd.crosstab(df["extension"], df["status"]).to_string()),
    ("DECODE ERROR REASONS", errors["details"].value_counts().head(30).to_string()),
    (
        "ERRORS BY DATASET AND EXTENSION",
        errors.groupby(["dataset", "extension"]).size().to_string(),
    ),
    ("WARNING FRAME DIFFERENCES", warnings["frame_difference"].describe().to_string()),
    (
        "WARNING DIFFERENCE PERCENTAGE",
        warnings["difference_percent"].describe().to_string(),
    ),
    (
        "WARNING DETAILS BY DATASET",
        warnings.groupby("dataset")["difference_percent"]
        .agg(["count", "median", "max"])
        .to_string(),
    ),
    (
        "SAMPLE WARNING FILES",
        warnings[["file_path", "details"]].head(10).to_string(index=False),
    ),
    (
        "SAMPLE ERROR FILES",
        errors[["file_path", "details"]].head(10).to_string(index=False),
    ),
]

report = "\n\n".join(
    "=" * 70 + "\n" + title + "\n" + "=" * 70 + "\n" + content
    for title, content in sections
)

OUTPUT.write_text(report, encoding="utf-8")

print(report)
print(f"\nReport Saved: {OUTPUT}")
print("AUDIO ERROR ANALYSIS COMPLETED")

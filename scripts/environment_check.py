import sys
import shutil
from pathlib import Path
from importlib.metadata import version

PROJECT_ROOT = Path(__file__).resolve().parents[1]
DATASET_ROOT = Path(r"E:\Dataset")

print("=" * 60)
print("QURAN AI - ENVIRONMENT CHECK")
print("=" * 60)

# 1. Python Environment
print("\n[1] PYTHON ENVIRONMENT")
print("Python Version:", sys.version.split()[0])
print("Python Path:", sys.executable)

expected_python = PROJECT_ROOT / "venv" / "Scripts" / "python.exe"

python_ok = (
    sys.version_info[:2] == (3, 13)
    and sys.prefix != sys.base_prefix
    and Path(sys.executable).resolve() == expected_python.resolve()
)

print("Python Environment:", "PASS" if python_ok else "FAIL")

# 2. Required Libraries
print("\n[2] REQUIRED LIBRARIES")

libraries = ["numpy", "pandas", "scipy", "soundfile", "pyarrow", "tqdm"]

libraries_ok = True

for library in libraries:
    try:
        __import__(library)
        print(f"[PASS] {library}: {version(library)}")
    except Exception as error:
        libraries_ok = False
        print(f"[FAIL] {library}: {error}")

# 3. Project Directories
print("\n[3] PROJECT DIRECTORIES")

folders = [
    "venv",
    "scripts",
    "reports",
    "processed",
    "models",
    "logs",
    "configs",
    "tests",
    "notebooks",
    "src",
    "docs",
]

folders_ok = True

for folder in folders:
    exists = (PROJECT_ROOT / folder).is_dir()
    folders_ok = folders_ok and exists
    status = "PASS" if exists else "FAIL"
    print(f"[{status}] {folder}")

# 4. Dataset Accessibility
print("\n[4] DATASET ACCESSIBILITY")

try:
    dataset_ok = DATASET_ROOT.is_dir() and any(DATASET_ROOT.iterdir())
except OSError:
    dataset_ok = False

print("Dataset Path:", DATASET_ROOT)
print("Dataset Access:", "PASS" if dataset_ok else "FAIL")

# 5. Storage Information
print("\n[5] STORAGE INFORMATION")

for drive in ["C:\\", "D:\\", "E:\\"]:
    try:
        total, used, free = shutil.disk_usage(drive)
        print(f"{drive} Free Storage: {free / (1024**3):.2f} GB")
    except OSError as error:
        print(f"[WARNING] {drive}: {error}")

# Final Result
print("\n" + "=" * 60)

if all([python_ok, libraries_ok, folders_ok, dataset_ok]):
    print("ENVIRONMENT CHECK: PASSED")
else:
    print("ENVIRONMENT CHECK: FAILED")

print("=" * 60)

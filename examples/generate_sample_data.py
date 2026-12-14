"""Generate the two dirty sample CSVs in examples/data/ (deterministic)."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sheet_doctor.cli import write_sample_data  # noqa: E402

if __name__ == "__main__":
    target = ROOT / "examples" / "data"
    for path in write_sample_data(target):
        print(f"Wrote {path}")

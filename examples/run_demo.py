"""Offline demo: write dirty samples, consolidate them, print the QA audit.

    python examples/run_demo.py
Outputs examples/clean_output.xlsx with Clean_Data + QA_Audit_Summary sheets.
"""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from sheet_doctor.cli import run_demo, write_sample_data  # noqa: E402

if __name__ == "__main__":
    data_dir = ROOT / "examples" / "data"
    write_sample_data(data_dir)
    run_demo(data_dir=data_dir, output_excel=ROOT / "examples" / "clean_output.xlsx")

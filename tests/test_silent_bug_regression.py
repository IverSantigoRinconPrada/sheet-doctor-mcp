"""Regression: write_excel_report measured every column width from column A
(iter_rows without min_col=idx), so widths never reflected own content."""

import pandas as pd
from openpyxl import load_workbook

from sheet_doctor.cleaner import write_excel_report


def test_column_widths_reflect_own_column_content(tmp_path):
    df = pd.DataFrame({
        "a": ["x"],
        "long_column": ["y" * 40],
    })
    out = write_excel_report(df, {"rows_in": 1, "rows_out": 1}, tmp_path / "out.xlsx")
    wb = load_workbook(out)
    ws = wb["Clean_Data"]
    width_a = ws.column_dimensions["A"].width
    width_b = ws.column_dimensions["B"].width
    assert width_a is not None and width_b is not None
    assert width_b > width_a

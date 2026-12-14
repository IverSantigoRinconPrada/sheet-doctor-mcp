"""Consolidation/merges, FastMCP tools (incl. fallback) and the CLI."""

import json

import pandas as pd
from openpyxl import load_workbook

from sheet_doctor.cleaner import clean_dataframe
from sheet_doctor.cli import main, run_demo
from sheet_doctor.consolidator import consolidate_folder, join_dataframes
from sheet_doctor.mcp_server import TOOLS, clean_records_tool, validate_file_tool


def test_consolidate_folder_cross_file_dedup(dirty_folder):
    out = dirty_folder / "consolidated.xlsx"
    report = consolidate_folder(dirty_folder, out, key_columns=["id"])
    assert report["files_processed"] == 2
    assert report["rows_in"] == 10          # 6 + 4 across both CSVs
    assert report["rows_out"] == 8          # id=1 dupe (A) + id=5 dupe (cross-file)
    assert report["duplicates_removed"] == 2
    assert report["invalid_emails"] == 3    # pedro, ana, jorge
    assert out.exists()

    wb = load_workbook(out)
    assert wb.sheetnames == ["Clean_Data", "QA_Audit_Summary"]
    ws = wb["Clean_Data"]
    assert ws.freeze_panes == "A2"
    assert ws.max_row == 9                  # header + 8 cleaned rows
    qa = wb["QA_Audit_Summary"]
    assert qa.max_row >= 3                  # consolidated + per-file rows


def test_consolidate_mixed_csv_and_xlsx(tmp_path, dirty_df):
    dirty_df.to_csv(tmp_path / "a.csv", index=False)
    pd.DataFrame([{"ID": 9, "Nombre": "zoe lima", "Correo": "zoe@example.com",
                   "Fecha Registro": "2024-03-01", "Pais": "Brasil"}]) \
        .to_excel(tmp_path / "b.xlsx", index=False)
    report = consolidate_folder(tmp_path, tmp_path / "out.xlsx", key_columns=["id"])
    assert report["files_processed"] == 2
    assert report["rows_out"] == 6          # 5 unique from A + zoe


def test_join_dataframes_relational():
    customers = pd.DataFrame([{"id": 1, "name": "Ana"}, {"id": 2, "name": "Luis"}])
    orders = pd.DataFrame([{"id": 1, "order": "O-100"}, {"id": 3, "order": "O-300"}])
    merged = join_dataframes(customers, orders, "id", how="outer")
    assert len(merged) == 3
    ana = merged[merged["id"] == 1].iloc[0]
    assert ana["order"] == "O-100"


def test_mcp_tools_registry_and_clean_records():
    assert set(TOOLS) == {"clean_file", "consolidate_folder", "validate_file", "clean_records"}
    result = clean_records_tool([
        {"id": " 1 ", "nombre": "  ana   paz ", "correo": " ANA@Example.com ", "fecha": "31/01/2024"},
        {"id": "1", "nombre": "Ana Paz", "correo": "ana@example.com", "fecha": "2024-01-31"},
        {"id": "2", "nombre": "luis", "correo": "broken@@x.com", "fecha": "2024-02-01"},
    ], key_columns=["id"])
    assert result["report"]["rows_out"] == 2
    assert result["report"]["invalid_emails"] == 1
    assert result["records"][0]["nombre"] == "Ana Paz"
    assert result["records"][0]["fecha"] == "2024-01-31"


def test_mcp_validate_file_tool(tmp_path, dirty_df):
    src = tmp_path / "dirty.csv"
    dirty_df.to_csv(src, index=False)
    result = validate_file_tool(str(src))
    assert result["profile"]["rows"] == 6
    assert "column_results" in result["validation"]


def test_clean_dataframe_numeric_coercion():
    df = pd.DataFrame([{"id": "1", "amount": "$1,200", "qty": " 45 "},
                       {"id": "2", "amount": "$300", "qty": "7"}])
    cleaned, _ = clean_dataframe(df, key_columns=["id"])
    assert float(cleaned.iloc[0]["amount"]) == 1200.0
    assert float(cleaned.iloc[0]["qty"]) == 45.0


def test_cli_clean_consolidate_validate_demo(tmp_path, dirty_df, capsys):
    src = tmp_path / "dirty.csv"
    dirty_df.to_csv(src, index=False)
    out_csv = tmp_path / "clean.csv"
    assert main(["clean", str(src), "-o", str(out_csv), "--key", "id"]) == 0
    printed = json.loads(capsys.readouterr().out.split("Clean file written")[0])
    assert printed["rows_out"] == 5 and printed["invalid_emails"] == 2

    assert main(["validate", str(src)]) == 0
    validation = json.loads(capsys.readouterr().out)
    assert validation["rows"] == 6

    folder = tmp_path / "data"
    folder.mkdir()
    dirty_df.to_csv(folder / "a.csv", index=False)
    out_xlsx = tmp_path / "consolidated.xlsx"
    assert main(["consolidate", str(folder), "-o", str(out_xlsx), "--key", "id"]) == 0
    assert out_xlsx.exists()

    report = run_demo(data_dir=tmp_path / "demo_data", output_excel=tmp_path / "demo.xlsx")
    assert report["rows_in"] == 10
    assert report["rows_out"] == 8
    assert (tmp_path / "demo.xlsx").exists()

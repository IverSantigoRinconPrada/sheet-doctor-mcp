"""Audit edge cases (2026 QA/security pass): encoding, delimiters, empty
files, corrupt dates, strict e-mail / UTF-8 byte lengths, join errors and
the live FastMCP tool registry."""

import asyncio

import pandas as pd
import pytest

from sheet_doctor.cleaner import clean_dataframe, clean_file, normalize_date_series, parse_date_value, read_table
from sheet_doctor.consolidator import consolidate_folder, join_dataframes
from sheet_doctor.validator import byte_length, is_valid_email, text_length_violations, validate_emails


# ---------------------------------------------------------------------------
# 1) Robust CSV reading: encoding cascade + delimiter detection
# ---------------------------------------------------------------------------

def test_read_table_latin1_semicolon_csv(tmp_path):
    path = tmp_path / "latin1.csv"
    # "José Ñoño;Dirección" — latin-1 bytes are invalid UTF-8, ";" delimiter.
    path.write_bytes("Nombre;Dirección\nJosé Ñoño;Calle Niño 5\nMaría José;Av. Siempre Viva\n".encode("latin-1"))
    df = read_table(path)
    assert list(df.columns) == ["Nombre", "Dirección"]
    assert df.iloc[0]["Nombre"] == "José Ñoño"
    assert df.iloc[0]["Dirección"] == "Calle Niño 5"
    assert df.iloc[1]["Nombre"] == "María José"


def test_read_table_utf8_bom_csv(tmp_path):
    path = tmp_path / "bom.csv"
    path.write_bytes(b"\xef\xbb\xbfid,name\n1,Ana\n2,Luis\n")
    df = read_table(path)
    assert list(df.columns) == ["id", "name"]  # no BOM glued to first column
    assert df.iloc[0].tolist() == ["1", "Ana"]
    assert df.iloc[1].tolist() == ["2", "Luis"]


def test_read_table_tab_delimited_csv(tmp_path):
    path = tmp_path / "tab.tsv.csv"
    path.write_bytes("id\tname\tcity\n1\tAna\tBogotá\n".encode("utf-8"))
    df = read_table(path)
    assert list(df.columns) == ["id", "name", "city"]
    assert df.iloc[0].tolist() == ["1", "Ana", "Bogotá"]


def test_read_table_pipe_delimited_csv(tmp_path):
    path = tmp_path / "pipe.csv"
    path.write_text("id|name\n1|Ana\n", encoding="utf-8")
    df = read_table(path)
    assert list(df.columns) == ["id", "name"]
    assert df.iloc[0].tolist() == ["1", "Ana"]


def test_read_table_comma_csv_still_works(tmp_path):
    path = tmp_path / "comma.csv"
    path.write_text("id,name\n1,Ana\n", encoding="utf-8")
    df = read_table(path)
    assert list(df.columns) == ["id", "name"]
    assert df.iloc[0].tolist() == ["1", "Ana"]


# ---------------------------------------------------------------------------
# 2) Empty / header-only files must not crash clean_file / consolidate
# ---------------------------------------------------------------------------

def test_read_table_empty_file_returns_empty_dataframe(tmp_path):
    path = tmp_path / "empty.csv"
    path.write_bytes(b"")
    df = read_table(path)
    assert isinstance(df, pd.DataFrame)
    assert df.empty
    assert len(df) == 0


def test_read_table_header_only_returns_empty_with_columns(tmp_path):
    path = tmp_path / "header_only.csv"
    path.write_text("id;name;email;date\n", encoding="utf-8")
    df = read_table(path)
    assert len(df) == 0
    assert list(df.columns) == ["id", "name", "email", "date"]


def test_read_table_whitespace_only_returns_empty_dataframe(tmp_path):
    path = tmp_path / "blank.csv"
    path.write_bytes(b"\n\n")
    df = read_table(path)
    assert isinstance(df, pd.DataFrame)
    assert df.empty


def test_clean_file_empty_csv_does_not_crash(tmp_path):
    src = tmp_path / "empty.csv"
    src.write_bytes(b"")
    out, report = clean_file(src, tmp_path / "empty_clean.csv")
    assert out.exists()
    assert report["rows_in"] == 0
    assert report["rows_out"] == 0


def test_clean_file_header_only_csv_does_not_crash(tmp_path):
    src = tmp_path / "header_only.csv"
    src.write_text("id,name,email,fecha\n", encoding="utf-8")
    out, report = clean_file(src, tmp_path / "header_clean.csv")
    assert out.exists()
    assert report["rows_in"] == 0
    assert report["rows_out"] == 0
    assert report["invalid_dates"] == 0


def test_consolidate_folder_with_empty_and_header_only_files(tmp_path):
    folder = tmp_path / "data"
    folder.mkdir()
    (folder / "empty.csv").write_bytes(b"")
    (folder / "header_only.csv").write_text("id,name\n", encoding="utf-8")
    (folder / "real.csv").write_text("id,name\n1,Ana\n2,Luis\n", encoding="utf-8")
    out = tmp_path / "consolidated.xlsx"
    report = consolidate_folder(folder, out, key_columns=["id"])
    assert out.exists()
    assert report["files_processed"] == 3
    assert report["rows_in"] == 2
    assert report["rows_out"] == 2
    per_file = {row["file"]: row["rows"] for row in report["per_file"]}
    assert per_file == {"empty.csv": 0, "header_only.csv": 0, "real.csv": 2}


# ---------------------------------------------------------------------------
# 3) Corrupt / null dates -> "" and invalid_dates counted
# ---------------------------------------------------------------------------

def test_parse_date_value_corrupt_and_none():
    assert parse_date_value("31/13/2026") is None  # month 13 does not exist
    assert parse_date_value("2026-02-30") is None  # Feb 30 does not exist
    assert parse_date_value(None) is None
    assert parse_date_value("") is None


def test_normalize_date_series_corrupt_dates_blanked_and_counted():
    series, counts = normalize_date_series(
        pd.Series(["31/13/2026", "2026-02-30", "2026-01-15"])
    )
    assert list(series) == ["", "", "2026-01-15"]
    assert counts["invalid_dates"] == 2
    assert counts["dates_normalized"] == 0


def test_none_date_becomes_empty_and_is_not_counted_invalid():
    # Existing contract: null/empty dates are blanked silently; only
    # non-empty unparsable values increment invalid_dates.
    series, counts = normalize_date_series(pd.Series([None, "31/13/2026", "2026-02-30", ""]))
    assert list(series) == ["", "", "", ""]
    assert counts["invalid_dates"] == 2


def test_clean_dataframe_corrupt_dates_blanked_and_counted():
    df = pd.DataFrame([
        {"id": "1", "fecha": "31/13/2026"},
        {"id": "2", "fecha": None},
        {"id": "3", "fecha": "2026-02-30"},
        {"id": "4", "fecha": "15/01/2026"},
    ])
    cleaned, report = clean_dataframe(df, key_columns=["id"])
    assert list(cleaned["fecha"]) == ["", "", "", "2026-01-15"]
    assert report["invalid_dates"] == 2
    assert report["dates_normalized"] == 1


# ---------------------------------------------------------------------------
# 4) Strict e-mail validation + UTF-8 byte-length truncation
# ---------------------------------------------------------------------------

@pytest.mark.parametrize("value", [
    "a@b.co",
    "user+tag@sub.example-domain.com",
    "JOSE@EXAMPLE.COM",
    "first.last+tag@example.co.uk",
])
def test_email_strict_valid_addresses(value):
    assert is_valid_email(value) is True


@pytest.mark.parametrize("value", [
    "a@b.c",                        # TLD shorter than 2 chars
    "a@example",                    # no dot/TLD
    "pedro@@example.com",           # double @
    "a b@example.com",              # embedded space
    "@example.com",                 # missing local part
    "a@.com",                       # missing domain name
    "a@example.",                   # trailing dot, empty TLD
    "jorge.mendez at example.com",  # " at " in words
    "",
    None,
    "nan",
])
def test_email_strict_invalid_addresses(value):
    assert is_valid_email(value) is False


def test_validate_emails_strict_counts():
    s = pd.Series(["ok@example.co", "a@b.c", "bad@@x.com", "", None])
    result = validate_emails(s)
    assert result["valid"] == 1
    assert result["invalid_emails"] == 2


def test_multibyte_byte_length_differs_from_char_length():
    value = "José Ñoño"
    assert len(value) == 9
    assert byte_length(value) == 12  # é, Ñ, ñ are 2 UTF-8 bytes each
    assert byte_length(value) == len(value.encode("utf-8"))
    assert byte_length("😀") == 4  # 1 char, 4 UTF-8 bytes
    assert byte_length(None) == 0


def test_text_length_violations_count_bytes_not_chars():
    s = pd.Series(["é" * 6, "short"])  # 6 chars / 12 bytes vs 5 chars / 5 bytes
    assert text_length_violations(s, max_chars=10)["char_violations"] == 0
    assert text_length_violations(s, max_bytes=10)["byte_violations"] == 1
    assert text_length_violations(s, max_chars=10, max_bytes=20)["total_violations"] == 0


@pytest.mark.parametrize("value,max_bytes,expected", [
    ("é" * 10, 10, "é" * 5),   # 10 chars/20 bytes -> 5 chars/10 bytes
    ("😀" * 3, 5, "😀"),        # 3 chars/12 bytes -> 1 emoji (4 bytes), never split mid-char
    ("José Ñoño", 9, "José Ño"),  # 9 chars/12 bytes -> 7 chars/9 bytes
])
def test_multibyte_truncation_measured_in_utf8_bytes(value, max_bytes, expected):
    df = pd.DataFrame([{"id": "1", "notes": value}])
    cleaned, report = clean_dataframe(df, max_text_length=None, max_text_bytes=max_bytes)
    result = cleaned.iloc[0]["notes"]
    assert result == expected
    assert len(result.encode("utf-8")) <= max_bytes
    assert report["values_truncated"] >= 1


def test_clean_dataframe_invalid_emails_blanked_and_counted():
    df = pd.DataFrame([
        {"id": "1", "correo": "a@b.c"},
        {"id": "2", "correo": "OK@Example.COM"},
        {"id": "3", "correo": "bad@@x.com"},
    ])
    cleaned, report = clean_dataframe(df, key_columns=["id"])
    assert list(cleaned["correo"]) == ["", "ok@example.com", ""]
    assert report["invalid_emails"] == 2


# ---------------------------------------------------------------------------
# 5) join_dataframes missing key lists available columns
# ---------------------------------------------------------------------------

def test_join_dataframes_missing_key_lists_available_columns():
    left = pd.DataFrame([{"id": 1, "name": "Ana"}])
    right = pd.DataFrame([{"customer_id": 1, "amount": 10}])
    with pytest.raises(KeyError) as excinfo:
        join_dataframes(left, right, "id")
    message = str(excinfo.value)
    assert "id" in message
    assert "name" in message        # left columns listed
    assert "customer_id" in message  # right columns listed
    assert "amount" in message

    with pytest.raises(KeyError) as excinfo2:
        join_dataframes(left, right, "missing_key")
    message2 = str(excinfo2.value)
    assert "missing_key" in message2
    assert "id" in message2
    assert "customer_id" in message2


def test_join_dataframes_missing_key_in_left_lists_both_sides():
    left = pd.DataFrame([{"code": "A1"}])
    right = pd.DataFrame([{"id": 1, "order": "O-100"}])
    with pytest.raises(KeyError) as excinfo:
        join_dataframes(left, right, "id")
    message = str(excinfo.value)
    assert "code" in message
    assert "order" in message


# ---------------------------------------------------------------------------
# 6) MCP reality check against the live FastMCP registry (if installed)
# ---------------------------------------------------------------------------

def _tool_input_schema(tool) -> dict:
    schema = getattr(tool, "parameters", None)
    if isinstance(schema, dict) and schema:
        return schema
    schema = getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None)
    if isinstance(schema, dict) and schema:
        return schema
    to_mcp_tool = getattr(tool, "to_mcp_tool", None)
    if callable(to_mcp_tool):
        mcp_tool = to_mcp_tool()
        schema = getattr(mcp_tool, "inputSchema", None) or getattr(mcp_tool, "input_schema", None)
        if isinstance(schema, dict):
            return schema
    return {}


def test_mcp_reality_check_list_tools():
    pytest.importorskip("fastmcp")
    from sheet_doctor.mcp_server import mcp

    tools = asyncio.run(mcp.list_tools())
    assert {tool.name for tool in tools} == {
        "clean_file", "consolidate_folder", "validate_file", "clean_records",
    }

    expected_properties = {
        "clean_file": {"input_path"},
        "consolidate_folder": {"input_folder", "output_excel"},
        "validate_file": {"input_path"},
        "clean_records": {"records"},
    }
    for tool in tools:
        schema = _tool_input_schema(tool)
        assert schema, f"{tool.name} has no input schema"
        assert "properties" in schema, f"{tool.name} input schema has no properties"
        assert schema["properties"], f"{tool.name} input schema properties are empty"
        assert expected_properties[tool.name] <= set(schema["properties"])

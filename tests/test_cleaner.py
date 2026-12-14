"""Deterministic cleaning: whitespace, casing, ISO dates, e-mails, dupes, lengths."""

from sheet_doctor.cleaner import clean_dataframe, clean_file, normalize_date_series, parse_date_value


def test_column_names_and_whitespace(dirty_df):
    cleaned, _ = clean_dataframe(dirty_df, key_columns=["id"])
    assert list(cleaned.columns) == ["id", "nombre", "correo", "fecha_registro", "pais"]
    first = cleaned.iloc[0]
    assert first["id"] == 1
    assert first["pais"] == "Colombia"


def test_name_title_case(dirty_df):
    cleaned, _ = clean_dataframe(dirty_df, key_columns=["id"])
    names = list(cleaned["nombre"])
    assert "Juan Perez" in names
    assert "Maria Gomez" in names
    assert "Ana Maria Torres" in names


def test_mixed_dates_become_iso(dirty_df):
    cleaned, report = clean_dataframe(dirty_df, key_columns=["id"])
    dates = list(cleaned["fecha_registro"])
    assert "2024-01-31" in dates      # 31/01/2024  (%d/%m/%Y)
    assert "2024-02-01" in dates      # already ISO
    assert "2024-02-15" in dates      # 02/15/2024  (%m/%d/%Y) and 15-02-2024
    assert "2024-02-20" in dates      # February 20, 2024
    # Normalized: every row except the already-ISO one(s), counted pre-dedup.
    assert report["dates_normalized"] >= 4
    assert report["invalid_dates"] == 0


def test_parse_date_value_cascade():
    assert str(parse_date_value("31/01/2024")) == "2024-01-31"
    assert str(parse_date_value("01/31/2024")) == "2024-01-31"
    assert str(parse_date_value("2024/02/21")) == "2024-02-21"
    assert str(parse_date_value("21.02.2024")) == "2024-02-21"
    assert str(parse_date_value("February 20, 2024")) == "2024-02-20"
    assert parse_date_value("not a date") is None
    assert parse_date_value("") is None
    series, counts = normalize_date_series(__import__("pandas").Series(["2024-01-01", "garbage"]))
    assert list(series) == ["2024-01-01", ""]
    assert counts == {"dates_normalized": 0, "invalid_dates": 1}


def test_email_validation_and_blanking(dirty_df):
    cleaned, report = clean_dataframe(dirty_df, key_columns=["id"])
    # pedro@@example.com and ana@example are broken -> counted + blanked.
    assert report["invalid_emails"] == 2
    assert "" in list(cleaned["correo"])
    assert "juan.perez@example.com" in list(cleaned["correo"])  # lower-cased/trimmed
    assert report["emails_normalized"] >= 1


def test_dedup_by_key_and_report(dirty_df):
    cleaned, report = clean_dataframe(dirty_df, key_columns=["id"])
    assert report["rows_in"] == 6
    assert report["rows_out"] == 5
    assert report["duplicates_removed"] == 1
    assert list(cleaned["id"]) == [1, 2, 3, 4, 5]


def test_dedup_exact_rows_without_key(dirty_df):
    cleaned, report = clean_dataframe(dirty_df)
    # Without a key, rows 1 and 4 become identical after cleaning.
    assert report["duplicates_removed"] >= 1
    assert report["rows_out"] == report["rows_in"] - report["duplicates_removed"]


def test_text_length_truncation_chars_and_bytes():
    import pandas as pd

    df = pd.DataFrame([{"name": "Ana", "notes": "x" * 300}])
    cleaned, report = clean_dataframe(df, max_text_length=10)
    assert len(cleaned.iloc[0]["notes"]) == 10
    assert report["values_truncated"] >= 1

    # 'é' is 2 UTF-8 bytes: 10 chars = 20 bytes -> byte cap 10 keeps 5 chars.
    df2 = pd.DataFrame([{"name": "Ana", "notes": "é" * 10}])
    cleaned2, report2 = clean_dataframe(df2, max_text_length=None, max_text_bytes=10)
    assert len(cleaned2.iloc[0]["notes"].encode("utf-8")) <= 10
    assert report2["values_truncated"] >= 1


def test_clean_file_csv_roundtrip(tmp_path, dirty_df):
    src = tmp_path / "dirty.csv"
    dst = tmp_path / "clean.csv"
    dirty_df.to_csv(src, index=False)
    out, report = clean_file(src, dst, key_columns=["id"])
    assert out.exists()
    assert report["rows_out"] == 5
    assert report["invalid_emails"] == 2
    import pandas as pd
    reread = pd.read_csv(dst, dtype=str, keep_default_na=False)
    assert list(reread["fecha_registro"])[0] == "2024-01-31"

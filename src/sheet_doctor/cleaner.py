"""Deterministic, token-free cleaning of dirty Excel/CSV data with pandas.

Everything is rule-based and auditable: same input -> same output, every run.
No LLM ever reads the rows; the JSON report quantifies exactly what changed.
"""

from __future__ import annotations

import io
import re
import unicodedata
from datetime import date, datetime
from pathlib import Path

import pandas as pd

from .validator import is_valid_email

DATE_FORMATS = [
    "%Y-%m-%d", "%Y/%m/%d", "%Y.%m.%d",
    "%d/%m/%Y", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%y", "%d-%m-%y",
    "%m/%d/%Y", "%m-%d-%Y", "%m/%d/%y",
    "%Y-%m-%d %H:%M:%S", "%Y-%m-%d %H:%M", "%d/%m/%Y %H:%M:%S", "%d/%m/%Y %H:%M",
    "%B %d, %Y", "%b %d, %Y", "%d %B %Y", "%d %b %Y", "%B %d %Y",
]

DATE_HINTS = ("date", "fecha", "created_at", "updated_at", "_at")
EMAIL_HINTS = ("email", "e-mail", "correo", "mail")
NAME_HINTS = ("name", "nombre", "customer", "client", "cliente")


def normalize_column_name(value: object) -> str:
    text = unicodedata.normalize("NFKD", str(value))
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    text = re.sub(r"[^0-9A-Za-z]+", "_", text.strip().lower())
    return re.sub(r"_+", "_", text).strip("_")


def clean_column_names(df: pd.DataFrame) -> pd.DataFrame:
    out = df.copy()
    seen: dict[str, int] = {}
    names: list[str] = []
    for col in out.columns:
        name = normalize_column_name(col) or "column"
        if name in seen:  # e.g. " ID " and "ID" in different files -> id, id_2
            seen[name] += 1
            name = f"{name}_{seen[name]}"
        else:
            seen[name] = 1
        names.append(name)
    out.columns = names
    return out


def _is_text_dtype(series: pd.Series) -> bool:
    """True for object/str/string dtypes (pandas 3.x infers ``str``, not object)."""
    return bool(pd.api.types.is_string_dtype(series) or series.dtype == object)


def collapse_whitespace(value: object) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    return re.sub(r"\s+", " ", str(value)).strip()


def normalize_name(value: object) -> str:
    """Whitespace-collapsed, title-cased display name."""
    return collapse_whitespace(value).title()


def parse_date_value(value: object) -> date | None:
    """Parse one dirty date value with a deterministic format cascade."""
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, datetime):
        return value.date()
    if isinstance(value, date):
        return value
    text = collapse_whitespace(value)
    if not text:
        return None
    # ISO datetime with 'T' separator
    try:
        return datetime.fromisoformat(text).date()
    except ValueError:
        pass
    for fmt in DATE_FORMATS:
        try:
            return datetime.strptime(text, fmt).date()
        except ValueError:
            continue
    parsed = pd.to_datetime(text, errors="coerce")
    return parsed.date() if pd.notna(parsed) else None


def normalize_date_series(series: pd.Series) -> tuple[pd.Series, dict]:
    """Normalize a series to ISO ``YYYY-MM-DD`` strings; return audit counts."""
    counts = {"dates_normalized": 0, "invalid_dates": 0}
    output: list[str] = []
    for value in series.tolist():
        is_empty = value is None or (isinstance(value, float) and pd.isna(value)) or str(value).strip() == ""
        if is_empty:
            output.append("")
            continue
        parsed = parse_date_value(value)
        if parsed is None:
            counts["invalid_dates"] += 1
            output.append("")
            continue
        iso = parsed.isoformat()
        if str(value).strip() != iso:
            counts["dates_normalized"] += 1
        output.append(iso)
    return pd.Series(output, index=series.index, name=series.name), counts


def _detect_columns(df: pd.DataFrame, hints, explicit=None) -> list[str]:
    if explicit:
        return [normalize_column_name(c) for c in explicit if normalize_column_name(c) in df.columns]
    return [c for c in df.columns if any(h in str(c) for h in hints)]


def _truncate_text(value: str, max_chars: int | None, max_bytes: int | None) -> str:
    if max_chars is not None and len(value) > max_chars:
        value = value[:max_chars]
    if max_bytes is not None and len(value.encode("utf-8")) > max_bytes:
        value = value.encode("utf-8")[:max_bytes].decode("utf-8", errors="ignore")
    return value


def _maybe_numeric(series: pd.Series) -> pd.Series:
    """Convert a mostly-numeric dirty string column ($1,200 / 45%) to numbers."""
    texts = series.astype(str).str.strip()
    non_empty = texts[texts != ""]
    if non_empty.empty:
        return series
    cleaned = (
        non_empty.str.replace(r"[$€£%,\s]", "", regex=True)
        .str.replace(r"^\(\s*(.+)\)$", r"-\1", regex=True)
    )
    numeric = pd.to_numeric(cleaned, errors="coerce")
    if numeric.notna().mean() < 0.9:
        return series
    return pd.to_numeric(texts.str.replace(r"[$€£%,\s]", "", regex=True), errors="coerce")


def clean_dataframe(
    df: pd.DataFrame,
    key_columns: list[str] | None = None,
    date_columns: list[str] | None = None,
    email_columns: list[str] | None = None,
    title_case_columns: list[str] | None = None,
    max_text_length: int | None = 255,
    max_text_bytes: int | None = None,
) -> tuple[pd.DataFrame, dict]:
    """Clean a dirty DataFrame deterministically; return (clean_df, report).

    Report keys include ``rows_in``, ``rows_out``, ``duplicates_removed``,
    ``invalid_emails``, ``dates_normalized`` (plus extra audit counters).
    Invalid e-mails are blanked; unparsable dates are blanked.
    """
    report = {
        "rows_in": int(len(df)),
        "rows_out": 0,
        "duplicates_removed": 0,
        "invalid_emails": 0,
        "dates_normalized": 0,
        "invalid_dates": 0,
        "emails_normalized": 0,
        "values_truncated": 0,
        "columns_in": int(df.shape[1]),
    }
    out = clean_column_names(df)

    date_cols = _detect_columns(out, DATE_HINTS, date_columns)
    # Datetime-typed columns (from XLSX) always count as date columns.
    for col in out.columns:
        if pd.api.types.is_datetime64_any_dtype(out[col]) and col not in date_cols:
            date_cols.append(col)
    email_cols = _detect_columns(out, EMAIL_HINTS, email_columns)
    if title_case_columns is None:
        title_cols = [c for c in out.columns if any(h == c or c.startswith(h) for h in NAME_HINTS)]
    else:
        title_cols = _detect_columns(out, NAME_HINTS, title_case_columns)

    # 1) Whitespace normalization on all text cells.
    for col in out.columns:
        if col in date_cols:
            continue
        if _is_text_dtype(out[col]):
            out[col] = out[col].map(lambda v: collapse_whitespace(v) if not isinstance(v, (int, float)) or pd.isna(v) else v)

    # 2) Title-case name-like columns.
    for col in title_cols:
        if col in out.columns and _is_text_dtype(out[col]):
            out[col] = out[col].map(normalize_name)

    # 3) Dates -> ISO YYYY-MM-DD.
    for col in date_cols:
        normalized, counts = normalize_date_series(out[col])
        out[col] = normalized
        report["dates_normalized"] += counts["dates_normalized"]
        report["invalid_dates"] += counts["invalid_dates"]

    # 4) E-mails -> lowercase, space-free; invalid ones blanked and counted.
    for col in email_cols:
        fixed: list[str] = []
        for value in out[col].tolist():
            text = re.sub(r"\s+", "", collapse_whitespace(value)).lower()
            if not text:
                fixed.append("")
            elif is_valid_email(text):
                if text != str(value).strip():
                    report["emails_normalized"] += 1
                fixed.append(text)
            else:
                report["invalid_emails"] += 1
                fixed.append("")
        out[col] = fixed

    # 5) Strict text-length constraints (chars and/or UTF-8 bytes).
    if max_text_length is not None or max_text_bytes is not None:
        for col in out.columns:
            if not _is_text_dtype(out[col]):
                continue
            def _fix(v):
                if not isinstance(v, str):
                    return v
                new = _truncate_text(v, max_text_length, max_text_bytes)
                if new != v:
                    report["values_truncated"] += 1
                return new
            out[col] = out[col].map(_fix)

    # 6) Numeric coercion for mostly-numeric dirty columns.
    for col in out.columns:
        if col in date_cols or col in email_cols or not _is_text_dtype(out[col]):
            continue
        out[col] = _maybe_numeric(out[col])

    # 7) Deterministic de-duplication (by key columns when given).
    if key_columns:
        subset = [normalize_column_name(c) for c in key_columns if normalize_column_name(c) in out.columns]
    else:
        subset = None
    before = len(out)
    out = out.drop_duplicates(subset=subset, keep="first").reset_index(drop=True)
    report["duplicates_removed"] = int(before - len(out))
    report["rows_out"] = int(len(out))
    return out, report


CSV_DELIMITER_CANDIDATES = (",", ";", "\t", "|")


def _decode_csv_bytes(raw: bytes) -> str:
    """Decode CSV bytes as utf-8-sig (BOM-tolerant), falling back to latin-1."""
    try:
        return raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        return raw.decode("latin-1")


def _detect_delimiter(text: str) -> str:
    """Pick the most frequent candidate delimiter in the first non-empty line."""
    for line in text.splitlines():
        if line.strip():
            return max(CSV_DELIMITER_CANDIDATES, key=lambda d: line.count(d))
    return ","


def read_table(path: str | Path) -> pd.DataFrame:
    """Read one .csv/.xlsx file preserving raw values for the cleaner.

    CSVs are decoded utf-8-sig first (handling BOM), then latin-1 on
    ``UnicodeDecodeError``, and the delimiter is detected from the first
    line among comma/semicolon/tab/pipe. Empty or header-only files
    return an empty DataFrame instead of raising ``EmptyDataError``.
    """
    path = Path(path)
    suffix = path.suffix.lower()
    if suffix == ".csv":
        raw = path.read_bytes()
        if not raw.strip():
            return pd.DataFrame()
        text = _decode_csv_bytes(raw)
        if not text.strip():
            return pd.DataFrame()
        try:
            return pd.read_csv(
                io.StringIO(text),
                dtype=str,
                keep_default_na=False,
                sep=_detect_delimiter(text),
            )
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    if suffix in {".xlsx", ".xls"}:
        try:
            return pd.read_excel(path, engine="openpyxl")
        except pd.errors.EmptyDataError:
            return pd.DataFrame()
    raise ValueError(f"Unsupported file type: {path.suffix} (expected .csv/.xlsx)")


def build_qa_dataframe(reports) -> pd.DataFrame:
    """Flatten one/many audit reports into a tidy QA summary DataFrame."""
    if isinstance(reports, dict):
        reports = [reports]
    rows = []
    for idx, report in enumerate(reports):
        row = {"report": idx}
        for key, value in (report or {}).items():
            if isinstance(value, (int, float, str, bool)) or value is None:
                row[key] = value
        rows.append(row)
    return pd.DataFrame(rows) if rows else pd.DataFrame(columns=["report"])


def write_excel_report(df: pd.DataFrame, reports, output_path: str | Path) -> Path:
    """Write Clean_Data + QA_Audit_Summary sheets with light formatting."""
    from openpyxl.styles import Alignment, Font, PatternFill
    from openpyxl.utils import get_column_letter

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    qa = build_qa_dataframe(reports)
    with pd.ExcelWriter(output_path, engine="openpyxl") as writer:
        df.to_excel(writer, sheet_name="Clean_Data", index=False)
        qa.to_excel(writer, sheet_name="QA_Audit_Summary", index=False)

    from openpyxl import load_workbook
    wb = load_workbook(output_path)
    fill = PatternFill(start_color="1F4E78", end_color="1F4E78", fill_type="solid")
    font = Font(bold=True, color="FFFFFF")
    for ws in wb.worksheets:
        ws.freeze_panes = "A2"
        if ws.max_column > 0 and ws.max_row > 1:
            ws.auto_filter.ref = ws.dimensions
        for cell in ws[1]:
            cell.fill = fill
            cell.font = font
            cell.alignment = Alignment(horizontal="center", wrap_text=True)
        for idx in range(1, ws.max_column + 1):
            letter = get_column_letter(idx)
            width = 12
            for row in ws.iter_rows(min_row=1, min_col=idx, max_col=idx, max_row=min(ws.max_row, 100)):
                val = row[0].value
                if val is not None:
                    width = max(width, min(50, len(str(val)) + 2))
            ws.column_dimensions[letter].width = width
    wb.save(output_path)
    return output_path


def clean_file(
    input_path: str | Path,
    output_path: str | Path | None = None,
    key_columns: list[str] | None = None,
    **clean_kwargs,
) -> tuple[Path, dict]:
    """Clean one CSV/XLSX file; return (output_path, audit_report)."""
    input_path = Path(input_path)
    df = read_table(input_path)
    cleaned, report = clean_dataframe(df, key_columns=key_columns, **clean_kwargs)
    report["input_file"] = str(input_path)
    if output_path is None:
        output_path = input_path.with_name(f"{input_path.stem}_clean{input_path.suffix}")
    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    if output_path.suffix.lower() in {".xlsx", ".xls"}:
        write_excel_report(cleaned, report, output_path)
    else:
        cleaned.to_csv(output_path, index=False)
    report["output_file"] = str(output_path)
    return output_path, report

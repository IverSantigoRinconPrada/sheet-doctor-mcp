"""Multi-file consolidation: unify folder contents, relational joins, Excel export."""

from __future__ import annotations

from pathlib import Path

import pandas as pd

from .cleaner import clean_dataframe, normalize_column_name, read_table, write_excel_report

TABLE_SUFFIXES = {".csv", ".xlsx", ".xls"}


def find_table_files(folder: str | Path) -> list[Path]:
    """All .csv/.xlsx files directly inside a folder, sorted deterministically."""
    folder = Path(folder)
    if not folder.is_dir():
        raise NotADirectoryError(f"Folder not found: {folder}")
    return sorted(
        (p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in TABLE_SUFFIXES),
        key=lambda p: p.name.lower(),
    )


def load_tables(folder: str | Path) -> dict[str, pd.DataFrame]:
    """Load every table in a folder as {filename: DataFrame}."""
    return {p.name: read_table(p) for p in find_table_files(folder)}


def join_dataframes(
    left: pd.DataFrame,
    right: pd.DataFrame,
    key_column: str,
    how: str = "outer",
) -> pd.DataFrame:
    """Relational merge/join of two tables on a normalized key column."""
    key = normalize_column_name(key_column)
    left = left.copy()
    right = right.copy()
    left.columns = [normalize_column_name(c) for c in left.columns]
    right.columns = [normalize_column_name(c) for c in right.columns]
    if key not in left.columns or key not in right.columns:
        raise KeyError(
            f"Key column '{key}' must exist in both tables; "
            f"left columns: {list(left.columns)}, right columns: {list(right.columns)}"
        )
    return pd.merge(left, right, on=key, how=how, sort=False, suffixes=("", "_right"))


def consolidate_folder(
    input_folder: str | Path,
    output_excel: str | Path,
    key_columns: list[str] | None = None,
    **clean_kwargs,
) -> dict:
    """Clean + deduplicate + unify every CSV/XLSX in a folder into one Excel file.

    Returns the audit report dict (also embedded in the workbook's
    ``QA_Audit_Summary`` sheet). A ``source_file`` column keeps provenance.
    Cross-file duplicates are removed by ``key_columns`` when given.
    """
    files = find_table_files(input_folder)
    if not files:
        raise FileNotFoundError(f"No .csv/.xlsx files found in {input_folder}")

    per_file: list[dict] = []
    frames: list[pd.DataFrame] = []
    for path in files:
        raw = read_table(path)
        per_file.append({"file": path.name, "rows": int(len(raw))})
        frame = raw.copy()
        # Normalize per-file first so " ID " (file A) and "ID" (file B) become
        # the same column before concatenation instead of duplicate columns.
        frame.columns = [normalize_column_name(c) for c in frame.columns]
        frame["source_file"] = path.name
        frames.append(frame)

    combined = pd.concat(frames, ignore_index=True, sort=False)
    cleaned, report = clean_dataframe(combined, key_columns=key_columns, **clean_kwargs)
    report.update({
        "files_processed": len(files),
        "per_file": per_file,
        "output_file": str(output_excel),
        "input_folder": str(input_folder),
    })
    write_excel_report(cleaned, _qa_rows(report, per_file), output_excel)
    return report


def _qa_rows(report: dict, per_file: list[dict]) -> list[dict]:
    """One summary row + one row per input file, for QA_Audit_Summary."""
    summary = {k: v for k, v in report.items() if k != "per_file"}
    rows = [{"scope": "consolidated", **summary}]
    rows.extend({"scope": "file", "file": f["file"], "rows_in": f["rows"]} for f in per_file)
    return rows

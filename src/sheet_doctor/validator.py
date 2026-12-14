"""Deterministic validation helpers: e-mail format, text lengths, rules."""

from __future__ import annotations

import re

import pandas as pd

EMAIL_REGEX = re.compile(r"^[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}$")


def is_valid_email(value: object) -> bool:
    if value is None:
        return False
    text = str(value).strip()
    if not text or text.lower() in {"nan", "none", "null"}:
        return False
    return bool(EMAIL_REGEX.match(text))


def email_mask(series: pd.Series) -> pd.Series:
    """Boolean mask: True where a non-empty value is a valid e-mail."""
    return series.map(lambda v: bool(is_valid_email(v)) if str(v).strip() else False)


def validate_emails(series: pd.Series) -> dict:
    non_empty = series.map(lambda v: str(v).strip() not in {"", "nan", "None", "null"})
    valid = series.map(is_valid_email)
    invalid_count = int((non_empty & ~valid).sum())
    return {
        "non_empty": int(non_empty.sum()),
        "valid": int((non_empty & valid).sum()),
        "invalid": invalid_count,
        "invalid_emails": invalid_count,
    }


def char_length(value: object) -> int:
    return 0 if value is None else len(str(value))


def byte_length(value: object, encoding: str = "utf-8") -> int:
    """UTF-8 byte length (e.g. 'é' counts as 2 bytes, not 1 character)."""
    return 0 if value is None else len(str(value).encode(encoding))


def text_length_violations(
    series: pd.Series,
    max_chars: int | None = None,
    max_bytes: int | None = None,
) -> dict:
    """Count values exceeding char-length and/or byte-length constraints."""
    result = {"char_violations": 0, "byte_violations": 0, "total_violations": 0}
    if max_chars is not None:
        result["char_violations"] = int(series.map(lambda v: char_length(v) > max_chars).sum())
    if max_bytes is not None:
        result["byte_violations"] = int(series.map(lambda v: byte_length(v) > max_bytes).sum())
    result["total_violations"] = int(
        series.map(
            lambda v: (max_chars is not None and char_length(v) > max_chars)
            or (max_bytes is not None and byte_length(v) > max_bytes)
        ).sum()
    )
    return result


def profile_dataframe(df: pd.DataFrame) -> dict:
    """Lightweight deterministic profile: types, nulls and unique counts."""
    columns = {}
    for col in df.columns:
        s = df[col]
        columns[str(col)] = {
            "dtype": str(s.dtype),
            "nulls": int(s.isna().sum() + (s.astype(str) == "").sum()) if len(s) else 0,
            "unique": int(s.nunique(dropna=True)),
            "non_empty": int((s.astype(str).str.strip() != "").sum()) if len(s) else 0,
        }
    return {"rows": int(len(df)), "columns": int(df.shape[1]), "column_profiles": columns}


def validate_dataframe(df: pd.DataFrame, rules: dict | None = None) -> dict:
    """Validate a DataFrame against per-column rules.

    Rule keys per column: ``required`` (bool), ``email`` (bool),
    ``max_chars`` (int), ``max_bytes`` (int), ``pattern`` (regex str),
    ``allowed_values`` (list).
    """
    rules = rules or {}
    columns: dict[str, dict] = {}
    passed = True
    for col in df.columns:
        s = df[col]
        col_rules = rules.get(str(col), {})
        non_empty = s.astype(str).str.strip() != ""
        entry: dict = {
            "nulls": int((~non_empty).sum()),
            "required_violations": int((~non_empty).sum()) if col_rules.get("required") else 0,
        }
        if col_rules.get("email"):
            entry.update(validate_emails(s))
        if "max_chars" in col_rules or "max_bytes" in col_rules:
            entry.update(text_length_violations(
                s, max_chars=col_rules.get("max_chars"), max_bytes=col_rules.get("max_bytes")))
        if "pattern" in col_rules:
            pattern = re.compile(str(col_rules["pattern"]))
            entry["pattern_mismatches"] = int(
                (non_empty & ~s.astype(str).map(lambda v: bool(pattern.match(v)))).sum())
        if "allowed_values" in col_rules:
            allowed = {str(v) for v in col_rules["allowed_values"]}
            entry["disallowed_values"] = int(
                (non_empty & ~s.astype(str).isin(allowed)).sum())
        violations = sum(
            int(entry.get(k, 0)) for k in (
                "required_violations", "invalid_emails", "total_violations",
                "pattern_mismatches", "disallowed_values")
        )
        entry["violations"] = violations
        if violations:
            passed = False
        columns[str(col)] = entry
    return {"rows": int(len(df)), "columns": int(df.shape[1]), "passed": passed, "column_results": columns}

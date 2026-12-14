"""Validator: e-mail regex, char/byte lengths, rule-based QA reports."""

import pandas as pd

from sheet_doctor.validator import (
    byte_length,
    is_valid_email,
    text_length_violations,
    validate_dataframe,
    validate_emails,
)


def test_email_regex():
    assert is_valid_email("juan.perez+tag@example.co.uk")
    assert is_valid_email("a@b.io")
    assert not is_valid_email("pedro@@example.com")
    assert not is_valid_email("ana@example")
    assert not is_valid_email("jorge.mendez at example.com")
    assert not is_valid_email("no-at-sign.com")
    assert not is_valid_email("")
    assert not is_valid_email(None)


def test_validate_emails_counts():
    s = pd.Series(["ok@example.com", "bad@@x.com", "", "also@ok.org"])
    result = validate_emails(s)
    assert result["non_empty"] == 3
    assert result["valid"] == 2
    assert result["invalid_emails"] == 1


def test_byte_vs_char_length():
    assert byte_length("é") == 2        # 1 char, 2 UTF-8 bytes
    assert byte_length("abc") == 3
    s = pd.Series(["é" * 6, "short"])   # 6 chars / 12 bytes
    assert text_length_violations(s, max_chars=5)["char_violations"] == 1
    assert text_length_violations(s, max_bytes=10)["byte_violations"] == 1
    assert text_length_violations(s, max_chars=10, max_bytes=20)["total_violations"] == 0


def test_validate_dataframe_rules():
    df = pd.DataFrame([
        {"email": "ok@example.com", "code": "ABC-1", "status": "active"},
        {"email": "broken@@example.com", "code": "way-too-long-code-value", "status": "unknown"},
        {"email": "", "code": "XYZ-9", "status": "active"},
    ])
    report = validate_dataframe(df, rules={
        "email": {"required": True, "email": True},
        "code": {"max_chars": 10, "pattern": r"^[A-Z]+-\d+$"},
        "status": {"allowed_values": ["active", "inactive"]},
    })
    assert report["passed"] is False
    assert report["column_results"]["email"]["invalid_emails"] == 1
    assert report["column_results"]["email"]["required_violations"] == 1
    assert report["column_results"]["code"]["char_violations"] == 1
    assert report["column_results"]["status"]["disallowed_values"] == 1


def test_validate_dataframe_passing():
    df = pd.DataFrame([{"email": "ok@example.com", "status": "active"}])
    report = validate_dataframe(df, rules={"email": {"email": True, "required": True}})
    assert report["passed"] is True

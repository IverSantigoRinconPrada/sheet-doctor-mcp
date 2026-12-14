---
name: sheet-doctor
description: Deterministically clean, validate, deduplicate and consolidate dirty Excel/CSV files with Python (pandas) — without spending LLM tokens reading rows. Use for spreadsheet QA automation, messy-data cleanup, multi-file consolidation, ISO date normalization, e-mail validation and auditable QA reports.
---

# Sheet Doctor — Agent Skill

Deterministic spreadsheet cleaning as a CLI, a FastMCP server, and importable
Python functions. **Never read spreadsheet rows into the LLM context.** Call a
tool, get back the audit counters, and report those numbers.

## When to use

- A folder contains messy `.csv`/`.xlsx` files (extra spaces, mixed date
  formats, broken e-mails, duplicate records) that must become one clean,
  trustworthy dataset.
- You need an auditable QA report (`rows_in`, `rows_out`, `duplicates_removed`,
  `invalid_emails`, `dates_normalized`) instead of eyeballing rows.
- An agent workflow needs spreadsheet QA without burning tokens row by row.

## Tools (FastMCP server: `sheet-doctor-mcp`)

| Tool | Purpose | Returns |
|---|---|---|
| `clean_file` | Clean one CSV/XLSX (whitespace, casing, ISO dates, e-mail validation, de-dup by key) | audit report dict |
| `consolidate_folder` | Unify a whole folder of CSV/XLSX into one formatted Excel workbook (`Clean_Data` + `QA_Audit_Summary`) | audit report dict |
| `validate_file` | Token-free profile + validation (nulls, invalid e-mails, overlong text) | profile + validation dict |
| `clean_records` | Clean in-memory `list[dict]` records without file I/O | cleaned records + report |

## Workflow

1. `validate_file` the inputs first — decide key columns from the profile.
2. `consolidate_folder` (or `clean_file`) with `key_columns` for de-duplication.
3. Read only the returned counters; quote them in your summary.
4. Deliver the cleaned `.xlsx` (or `.csv`) path and the QA numbers.

## Deterministic rules (fixed, no LLM judgement)

- Column names: snake_case, accent- and space-free.
- Text: whitespace collapsed; name-like columns title-cased.
- Dates: deterministic format cascade → ISO `YYYY-MM-DD`
  (`31/01/2026`, `01/31/2026`, `2026/02/21`, `February 20, 2026`, … all parse).
- E-mails: lower-cased, space-free; invalid ones are blanked and counted.
- Text length: truncated at `--max-length` chars (default 255), optional UTF-8
  byte cap via `max_text_bytes`.
- Duplicates: removed by key columns (or exact rows) keeping the first.
- Every run returns the JSON audit report; nothing is cleaned silently.

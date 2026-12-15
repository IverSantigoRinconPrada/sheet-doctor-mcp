# sheet-doctor-mcp

<!-- mcp-name: io.github.IverSantigoRinconPrada/sheet-doctor-mcp -->

> Deterministic multi-file Excel/CSV cleaner, validator and consolidator — CLI + FastMCP server + Agent Skill for token-free spreadsheet QA automation.

Dirty spreadsheets are everywhere: mixed date formats, broken e-mails, stray
spaces, duplicate rows, the same customer in three files. `sheet-doctor-mcp`
cleans all of that with **deterministic pandas rules** — no LLM reads a single
row — and returns an auditable JSON report of exactly what changed.

![Python](https://img.shields.io/badge/python-3.10%2B-blue) ![License](https://img.shields.io/badge/license-MIT-green) ![MCP](https://img.shields.io/badge/MCP-FastMCP-orange) [![CI](https://github.com/IverSantigoRinconPrada/sheet-doctor-mcp/actions/workflows/ci.yml/badge.svg)](https://github.com/IverSantigoRinconPrada/sheet-doctor-mcp/actions/workflows/ci.yml)

## What it does

| Capability | Detail |
|---|---|
| Deterministic cleaning | Snake-case columns, collapsed whitespace, title-cased names, numeric coercion (`$1,200` → `1200`) |
| ISO date normalization | Format cascade (`31/01/2026`, `01/31/2026`, `2026/02/21`, `February 20, 2026`, …) → `YYYY-MM-DD` |
| E-mail validation | Regex validation; valid addresses lower-cased, invalid ones blanked and counted |
| Strict text lengths | Char-length and UTF-8 **byte-length** constraints with truncation counters |
| De-duplication | By key columns or exact rows, first occurrence wins |
| Multi-file consolidation | Unify a folder of `.csv`/`.xlsx`, relational merges by key, one formatted workbook out |
| Auditable QA report | Every run returns `rows_in`, `rows_out`, `duplicates_removed`, `invalid_emails`, `dates_normalized`, … |
| FastMCP server + Agent Skill | 4 tools for MCP agents, plus a ready `SKILL.md` for Claude Code / Codex-style harnesses |

## Quick start

```bash
python -m venv .venv
# Windows: .venv\Scripts\activate   |   macOS/Linux: source .venv/bin/activate
pip install -r requirements.txt
pip install -e .
```

### Offline demo (no network needed)

```bash
python examples/generate_sample_data.py   # writes 2 dirty CSVs to examples/data/
python examples/run_demo.py               # consolidates + cleans them
# -> examples/clean_output.xlsx  (Clean_Data + QA_Audit_Summary)
```

### CLI

```bash
# Clean one file (audit JSON printed to stdout)
sheet-doctor clean dirty.xlsx -o dirty_clean.xlsx --key id,email

# Consolidate a whole folder into one clean workbook
sheet-doctor consolidate ./raw_exports -o clean_output.xlsx --key id

# Token-free QA validation report
sheet-doctor validate dirty.csv        # JSON: nulls, invalid e-mails, overlong text

# Offline demo with the bundled dirty samples
sheet-doctor demo
```

### Connect as a FastMCP server

```bash
sheet-doctor-mcp                        # stdio MCP server named "sheet-doctor"
# equivalent: python -m sheet_doctor.mcp_server  |  sheet-doctor serve-mcp
```

Claude Desktop / generic MCP client config:

```json
{
  "mcpServers": {
    "sheet-doctor": {
      "command": "sheet-doctor-mcp"
    }
  }
}
```

With [Claude Code](https://docs.claude.com/en/docs/claude-code/mcp):

```bash
claude mcp add sheet-doctor -- sheet-doctor-mcp
```

Tools exposed to agents (clear docstrings, plain-dict returns):

| Tool | Purpose |
|---|---|
| `clean_file` | Clean one CSV/XLSX deterministically → audit report |
| `consolidate_folder` | Folder of CSV/XLSX → one formatted Excel workbook |
| `validate_file` | Profile + validation without reading rows into the LLM |
| `clean_records` | Clean in-memory `list[dict]` records (no file I/O) |

> `fastmcp` is a declared dependency. If it is unavailable in a minimal
> environment, `mcp_server.py` falls back to a small registry exposing the
> same importable functions, and `main()` explains how to install it.

## Before / After QA metrics (bundled demo)

Running `python examples/run_demo.py` on the two dirty sample CSVs
(6 + 4 rows, mixed dates, broken e-mails, cross-file duplicate) produces:

| Metric | Before (dirty) | After (clean) |
|---|---:|---:|
| Rows | 10 | **8** |
| Duplicates removed | 2 (1 in-file, 1 cross-file) | 0 |
| Invalid e-mails | 3 (`pedro@@…`, `ana@…`, `jorge… at …`) | 0 (blanked & counted) |
| Dates in ISO `YYYY-MM-DD` | 2 / 10 | **10 / 10** (8 normalized, 0 invalid) |
| Name casing consistent | No (`jUAN   perez`, `MARIA GOMEZ`) | Yes (`Juan Perez`, `Maria Gomez`) |
| Files → deliverable | 2 scattered CSVs | 1 workbook: `Clean_Data` + `QA_Audit_Summary` |

Audit report emitted by the demo:

```json
{
  "rows_in": 10, "rows_out": 8, "duplicates_removed": 2,
  "invalid_emails": 3, "dates_normalized": 8, "invalid_dates": 0,
  "emails_normalized": 2, "values_truncated": 0, "files_processed": 2
}
```

## Project structure

```
sheet-doctor-mcp/
├── src/sheet_doctor/
│   ├── cleaner.py       # dedup, ISO dates, casing, lengths, Excel export
│   ├── validator.py     # e-mail regex, char/byte lengths, rule-based QA
│   ├── consolidator.py  # folder unification + relational joins
│   ├── mcp_server.py    # FastMCP tools (+ fallback registry)
│   └── cli.py           # clean / consolidate / validate / demo / serve-mcp
├── SKILL.md             # Agent Skill instructions (Claude Code / Codex / DeepSeek-compatible)
├── tests/               # offline pytest suite (dirty fixtures, dupes, merges)
├── examples/
│   ├── generate_sample_data.py
│   ├── run_demo.py
│   └── data/            # generated dirty sample CSVs
├── pyproject.toml / requirements.txt
└── README.md
```

## Development

```bash
pip install -e ".[dev]"
python -m pytest -q      # full offline suite (61 tests, no network)
```

Architecture note: cleaning is fully deterministic and rule-based. The same
input always produces the same output and the same audit counters — agents
consume the *report*, never the raw rows.

## Author & license

© 2026 **Iver Santiago Rincon Prada** — [MIT License](LICENSE).

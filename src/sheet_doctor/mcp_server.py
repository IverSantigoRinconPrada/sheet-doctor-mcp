"""FastMCP server exposing sheet-doctor tools to any MCP agent.

Uses ``fastmcp`` when installed. If it is not available (e.g. in a minimal
test environment) a tiny fallback registry is used instead: the same plain
functions stay importable/callable and ``main()`` tells you to install
``fastmcp`` (it is declared in ``requirements.txt`` / ``pyproject.toml``).
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd

try:  # Real FastMCP server (preferred).
    from fastmcp import FastMCP

    HAS_FASTMCP = True
except ImportError:  # pragma: no cover - exercised only without fastmcp
    FastMCP = None  # type: ignore[assignment]
    HAS_FASTMCP = False


class _FallbackMCP:
    """Minimal stand-in with the same `.tool()`/`.run()` surface we use."""

    def __init__(self, name: str):
        self.name = name
        self.tools: dict[str, object] = {}

    def tool(self, name: str | None = None):
        def decorator(fn):
            self.tools[name or fn.__name__] = fn
            return fn
        return decorator

    def run(self, *args, **kwargs):  # pragma: no cover
        raise RuntimeError(
            "fastmcp is not installed. Install it with: pip install fastmcp "
            "(or: pip install -r requirements.txt). The plain tool functions "
            "in this module remain importable without the server."
        )


# ---------------------------------------------------------------------------
# Tool implementations (plain functions: directly testable, reused by the CLI)
# ---------------------------------------------------------------------------

def clean_file_tool(
    input_path: str,
    output_path: str | None = None,
    key_columns: list[str] | None = None,
) -> dict:
    """Clean one dirty CSV/XLSX file deterministically (whitespace, casing,
    ISO dates, e-mail validation, de-duplication) and return the audit report
    with rows_in/rows_out/duplicates_removed/invalid_emails/dates_normalized."""
    from .cleaner import clean_file

    _, report = clean_file(input_path, output_path, key_columns=key_columns)
    return report


def consolidate_folder_tool(
    input_folder: str,
    output_excel: str,
    key_columns: list[str] | None = None,
) -> dict:
    """Consolidate every CSV/XLSX in a folder into one clean, formatted Excel
    workbook (Clean_Data + QA_Audit_Summary) and return the audit report."""
    from .consolidator import consolidate_folder

    return consolidate_folder(input_folder, output_excel, key_columns=key_columns)


def validate_file_tool(input_path: str) -> dict:
    """Profile + validate one CSV/XLSX file: nulls, invalid e-mails, text-length
    violations per column. Token-free QA summary for agents."""
    from .cleaner import read_table
    from .validator import profile_dataframe, validate_dataframe

    df = read_table(Path(input_path))
    return {
        "file": str(input_path),
        "profile": profile_dataframe(df),
        "validation": validate_dataframe(df),
    }


def clean_records_tool(records: list[dict], key_columns: list[str] | None = None) -> dict:
    """Clean in-memory records (list of dicts) without touching the file system.
    Returns {records: [...cleaned...], report: {...audit counters...}}."""
    from .cleaner import clean_dataframe

    df = pd.DataFrame(records)
    cleaned, report = clean_dataframe(df, key_columns=key_columns)
    return {"records": cleaned.to_dict(orient="records"), "report": report}


def _register(server, fn, name: str) -> None:
    try:
        decorator = server.tool(name=name)
    except TypeError:  # older fastmcp without explicit tool names
        decorator = server.tool()
    decorator(fn)


def _build_server():
    server = FastMCP("sheet-doctor") if HAS_FASTMCP else _FallbackMCP("sheet-doctor")
    _register(server, clean_file_tool, "clean_file")
    _register(server, consolidate_folder_tool, "consolidate_folder")
    _register(server, validate_file_tool, "validate_file")
    _register(server, clean_records_tool, "clean_records")
    return server


mcp = _build_server()

#: Agent-friendly registry name -> function (works with or without fastmcp).
TOOLS = {
    "clean_file": clean_file_tool,
    "consolidate_folder": consolidate_folder_tool,
    "validate_file": validate_file_tool,
    "clean_records": clean_records_tool,
}


def main() -> None:
    """Run the sheet-doctor MCP server (stdio transport by default)."""
    mcp.run()


if __name__ == "__main__":
    main()

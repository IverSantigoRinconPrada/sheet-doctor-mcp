"""CLI for sheet-doctor-mcp: clean / consolidate / validate / demo / serve-mcp."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import pandas as pd

from .cleaner import clean_file, read_table
from .consolidator import consolidate_folder
from .validator import validate_dataframe


def build_dirty_samples() -> dict[str, pd.DataFrame]:
    """Two realistic dirty customer CSVs (mixed dates, broken e-mails, dupes)."""
    customers_a = pd.DataFrame([
        {"ID": " 1 ", "Nombre": "  jUAN   perez ", "Correo": " Juan.Perez@Example.COM ", "Fecha Registro": "31/01/2024", "Pais": " Colombia "},
        {"ID": "2", "Nombre": "MARIA GOMEZ", "Correo": "maria.gomez@example.com", "Fecha Registro": "2024-02-01", "Pais": "Mexico"},
        {"ID": "3", "Nombre": "pedro ruiz", "Correo": "pedro@@example.com", "Fecha Registro": "02/15/2024", "Pais": "Peru"},
        {"ID": "1", "Nombre": "juan perez", "Correo": "juan.perez@example.com", "Fecha Registro": "31/01/2024", "Pais": "Colombia"},
        {"ID": "4", "Nombre": " ana   maria torres", "Correo": "ana@example", "Fecha Registro": "15-02-2024", "Pais": "Colombia"},
        {"ID": "5", "Nombre": "LUIS TORRES", "Correo": "luis.torres@example.com", "Fecha Registro": "February 20, 2024", "Pais": "Chile"},
    ])
    customers_b = pd.DataFrame([
        {"ID": "5", "Nombre": "Luis Torres", "Correo": "luis.torres@example.com", "Fecha Registro": "2024-02-20", "Pais": "Chile"},
        {"ID": "6", "Nombre": "sofia   diaz", "Correo": " SOFIA.DIAZ@EXAMPLE.COM", "Fecha Registro": "20/02/2024", "Pais": "Argentina"},
        {"ID": "7", "Nombre": "jorge mendez", "Correo": "jorge.mendez at example.com", "Fecha Registro": "2024/02/21", "Pais": "Colombia"},
        {"ID": "8", "Nombre": "carmen vega", "Correo": "carmen.vega@example.com", "Fecha Registro": "21.02.2024", "Pais": "Espana"},
    ])
    return {"dirty_customers_a.csv": customers_a, "dirty_customers_b.csv": customers_b}


def write_sample_data(data_dir: str | Path) -> list[Path]:
    """Write the bundled dirty sample CSVs into ``data_dir``; return paths."""
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    written = []
    for name, df in build_dirty_samples().items():
        path = data_dir / name
        df.to_csv(path, index=False)
        written.append(path)
    return written


def run_demo(
    data_dir: str | Path = "examples/data",
    output_excel: str | Path = "examples/clean_output.xlsx",
) -> dict:
    """Generate (if needed) the dirty samples and consolidate them cleanly."""
    data_dir = Path(data_dir)
    if not any(data_dir.glob("*.csv")):
        write_sample_data(data_dir)
    report = consolidate_folder(data_dir, output_excel, key_columns=["id"])
    print(json.dumps(report, indent=2, default=str))
    print(f"Clean workbook written to {output_excel}")
    return report


def _parse_list(value: str | None) -> list[str] | None:
    if not value:
        return None
    return [v.strip() for v in value.split(",") if v.strip()]


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sheet-doctor",
        description="Deterministic Excel/CSV cleaning, validation and consolidation (CLI + FastMCP + Agent Skill).",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p_clean = sub.add_parser("clean", help="Clean one CSV/XLSX file")
    p_clean.add_argument("input")
    p_clean.add_argument("-o", "--output", default=None)
    p_clean.add_argument("--key", default=None, help="Comma-separated de-dup key columns, e.g. id,email")
    p_clean.add_argument("--max-length", type=int, default=255, help="Max chars per text cell (0 = unlimited)")

    p_cons = sub.add_parser("consolidate", help="Consolidate a folder of CSV/XLSX into one Excel workbook")
    p_cons.add_argument("folder")
    p_cons.add_argument("-o", "--output", default="clean_output.xlsx")
    p_cons.add_argument("--key", default=None, help="Comma-separated de-dup key columns")

    p_val = sub.add_parser("validate", help="Print a JSON QA validation report for one file")
    p_val.add_argument("input")

    p_demo = sub.add_parser("demo", help="Run the offline demo with dirty sample CSVs")
    p_demo.add_argument("--data-dir", default="examples/data")
    p_demo.add_argument("--output", default="examples/clean_output.xlsx")

    sub.add_parser("serve-mcp", help="Run the FastMCP server (stdio)")
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)

    if args.command == "clean":
        max_len = None if args.max_length == 0 else args.max_length
        out, report = clean_file(
            args.input, args.output,
            key_columns=_parse_list(args.key),
            max_text_length=max_len,
        )
        print(json.dumps(report, indent=2, default=str))
        print(f"Clean file written to {out}")
        return 0

    if args.command == "consolidate":
        report = consolidate_folder(args.folder, args.output, key_columns=_parse_list(args.key))
        print(json.dumps(report, indent=2, default=str))
        print(f"Consolidated workbook written to {args.output}")
        return 0

    if args.command == "validate":
        df = read_table(Path(args.input))
        print(json.dumps(validate_dataframe(df), indent=2, default=str))
        return 0

    if args.command == "demo":
        run_demo(data_dir=args.data_dir, output_excel=args.output)
        return 0

    if args.command == "serve-mcp":
        from .mcp_server import main as mcp_main

        mcp_main()
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())

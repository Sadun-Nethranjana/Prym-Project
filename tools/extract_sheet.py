"""Extract one sheet from an xlsx workbook into a standalone .csv or .xlsx.

The H&E Master Plan Detail sheets put their headers on row 3 (rows 1-2 hold a
pivot-table title + blank); pass --header-row 3 for those. For layouts with
headers on row 1, omit the flag.

Output format is picked from --out's extension:
    --out foo.csv   — pandas read_excel + to_csv (values only)
    --out foo.xlsx  — openpyxl load + delete-other-sheets + save, which
                      preserves Detail10's formatting, formulas, and widths

Examples:
    # CSV
    python tools/extract_sheet.py \
        --xlsx "H&E Master Plan Final-.xlsx" \
        --sheet Detail10 --header-row 3 \
        --out backend/data/detail10.csv

    # xlsx (standalone, single-sheet workbook)
    python tools/extract_sheet.py \
        --xlsx "H&E Master Plan Final-.xlsx" \
        --sheet Detail10 \
        --out backend/data/detail10.xlsx
"""

from __future__ import annotations

import argparse
import sys
import warnings
from pathlib import Path


def _extract_csv(src: Path, sheet: str, header_row: int, dst: Path) -> int:
    import pandas as pd

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        df = pd.read_excel(src, sheet_name=sheet, header=header_row - 1, dtype=str)

    df = df.dropna(how="all")

    dst.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(dst, index=False)

    print(f"wrote {len(df)} rows x {len(df.columns)} cols -> {dst}")
    print(f"columns: {list(df.columns)}")
    return 0


def _extract_xlsx(src: Path, sheet: str, dst: Path) -> int:
    from openpyxl import load_workbook

    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        wb = load_workbook(src)

    if sheet not in wb.sheetnames:
        print(
            f"error: sheet {sheet!r} not found in {src}. "
            f"Available: {wb.sheetnames}",
            file=sys.stderr,
        )
        return 2

    # Delete every other sheet — keeps the target's cells/styles/formulas intact.
    for name in list(wb.sheetnames):
        if name != sheet:
            del wb[name]

    # Detail10 is marked hidden in the master workbook; openpyxl can't save a
    # workbook whose sole remaining sheet is hidden, so force it visible.
    kept = wb[sheet]
    kept.sheet_state = "visible"

    dst.parent.mkdir(parents=True, exist_ok=True)
    wb.save(dst)

    print(f"wrote sheet {sheet!r} ({kept.max_row} rows x {kept.max_column} cols) -> {dst}")
    return 0


def main() -> int:
    p = argparse.ArgumentParser(description="Extract one sheet of an xlsx into a CSV or standalone xlsx.")
    p.add_argument("--xlsx", required=True, type=Path, help="Path to the source .xlsx")
    p.add_argument("--sheet", required=True, help="Sheet name, e.g. 'Detail10'")
    p.add_argument(
        "--header-row",
        type=int,
        default=1,
        help="1-based header row (CSV mode only). Use 3 for H&E Detail sheets.",
    )
    p.add_argument("--out", required=True, type=Path, help="Destination .csv or .xlsx")
    args = p.parse_args()

    if not args.xlsx.exists():
        print(f"error: {args.xlsx} not found", file=sys.stderr)
        return 2

    ext = args.out.suffix.lower()
    if ext == ".csv":
        return _extract_csv(args.xlsx, args.sheet, args.header_row, args.out)
    if ext in {".xlsx", ".xlsm"}:
        return _extract_xlsx(args.xlsx, args.sheet, args.out)

    print(f"error: unsupported output extension {ext!r}. Use .csv or .xlsx.", file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())

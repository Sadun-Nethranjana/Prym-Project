"""Order store backed by either a .csv or an .xlsx file.

CSV path: pandas read + whole-file rewrite.
XLSX path: pandas reads for lookup; every defect-count update goes through
openpyxl at the cell level, so conditional formatting, row colors, column
widths, and formulas on every other cell survive untouched — important for
the production-planning sheet where colors carry workflow meaning.

Column headers and header-row position come from the Config, so the same
code targets the seeded CSV and the real "Master Plan " sheet (header on
row 5, "Qty with tollerence" misspelled) with only config changes.

All writes are serialized through an asyncio.Lock.
"""

from __future__ import annotations

import asyncio
import logging
import math
import time
from collections.abc import Callable
from datetime import date
from pathlib import Path
from typing import TypeVar

import pandas as pd
from openpyxl import load_workbook

from .config import Config
from .messages import RowFields

log = logging.getLogger(__name__)


# Del Date column — used only by the admin panel's date filter.
# Retarget here if the source sheet renames this column.
DEL_DATE_COL = "Del Date MM/DD/YY"


# Retry schedules for PermissionError on the data file. On Windows, Excel
# takes an exclusive write lock on .xlsx files and OneDrive locks files
# during sync or Files-On-Demand hydration; both surface as [Errno 13].
#
# Two schedules so startup and runtime can have different budgets:
#   SHORT — runtime writes during a session. Must not block the kiosk
#     operator, so we give up quickly and rely on the in-memory state
#     (the next successful write reconciles).
#   LONG — startup reads. OneDrive sync / placeholder hydration can hold
#     a file for tens of seconds, and the app can't serve until load
#     succeeds, so we wait far longer. Persistent locks (Excel left open)
#     still surface as a clear error after the budget is spent.
_LOCK_RETRY_DELAYS_SHORT = (0.2, 0.5, 1.0, 2.0)            # ~3.7s
_LOCK_RETRY_DELAYS_LONG = (0.5, 1.0, 2.0, 3.0, 5.0, 5.0, 5.0, 5.0)  # ~26.5s

T = TypeVar("T")


def _locked_file_hint(path: Path) -> str:
    return (
        f"could not access {path} — file is locked. "
        f"Likely causes: (1) Excel has the file open (close it; check "
        f"Task Manager for stray EXCEL.EXE); (2) OneDrive is mid-sync "
        f"or the file is a cloud-only placeholder (right-click → "
        f"'Always keep on this device'); (3) consider moving the "
        f"project out of OneDrive (see WINDOWS.md § 7)."
    )


def _retry_on_lock(fn: Callable[[], T], *, label: str, fatal: bool, path: Path) -> T | None:
    """Retry fn() on PermissionError. Startup paths set fatal=True and
    re-raise with an actionable message; runtime paths set fatal=False
    so a transient lock doesn't crash the kiosk mid-session.

    The schedule follows fatal: startup gets the long budget (must
    succeed, can wait), runtime gets the short one (must not block)."""
    delays = _LOCK_RETRY_DELAYS_LONG if fatal else _LOCK_RETRY_DELAYS_SHORT
    last_err: PermissionError | None = None
    for delay in (0.0, *delays):
        if delay:
            time.sleep(delay)
        try:
            return fn()
        except PermissionError as e:
            last_err = e
            log.warning("%s: file locked (%s); retrying in %.1fs", label, e, delay)
    assert last_err is not None  # loop body always sets it before exit
    if fatal:
        raise PermissionError(f"{label}: {_locked_file_hint(path)}") from last_err
    log.error(
        "%s: %s — in-memory count retained; next successful write will reconcile",
        label, _locked_file_hint(path),
    )
    return None


def _f(x) -> float:
    """Cast to float; blank / NaN cells in pivot outputs become 0.0 so they're
    JSON-safe downstream (json.dumps of NaN emits non-standard 'NaN' that
    JavaScript can't parse)."""
    try:
        v = float(x)
    except (TypeError, ValueError):
        return 0.0
    return 0.0 if math.isnan(v) else v


class CsvStore:
    def __init__(self, config: Config):
        self.config = config
        self.path: Path = config.data_path
        self._df: pd.DataFrame | None = None
        self._lock = asyncio.Lock()
        self._is_xlsx = self.path.suffix.lower() in {".xlsx", ".xlsm"}
        # 1-based column index of Defect count; cached after load() for xlsx.
        self._xlsx_defect_col: int | None = None

    # ---------- column shortcuts ---------------------------------------

    def _col(self, field_name: str) -> str:
        return self.config.column(field_name)

    # ---------- public API ---------------------------------------------

    def load(self) -> None:
        if not self.path.exists():
            raise FileNotFoundError(f"data file not found: {self.path}")

        df = self._read()

        field_cols = [
            self._col(k)
            for k in (
                "sales_order",
                "line_item",
                "product",
                "shade_number",
                "shade_name",
                "hook_code",
                "eye_code",
                "quantity",
                "qty_with_tolerance",
            )
        ]
        missing = [c for c in field_cols if c not in df.columns]
        if missing:
            raise ValueError(
                f"{self.path} (sheet={self.config.xlsx_sheet!r}, header_row="
                f"{self.config.header_row}) is missing required columns: {missing}. "
                f"Available columns: {list(df.columns)}"
            )

        defect_col = self._col("defect_count")
        if defect_col not in df.columns:
            log.info("adding '%s' column to %s", defect_col, self.path)
            df[defect_col] = 0
            self._write_defect_column_if_missing()
            df = self._read()

        self._df = df

        if self._is_xlsx:
            self._xlsx_defect_col = self._find_defect_col_1based()

        log.info("loaded %d rows from %s", len(df), self.path)

    def lookup(self, sales_order: str, line_item: str) -> tuple[int, RowFields] | None:
        if self._df is None:
            raise RuntimeError("CsvStore.load() must be called before lookup()")

        so = self._col("sales_order")
        li = self._col("line_item")
        mask = (self._df[so].astype(str) == str(sales_order)) & (
            self._df[li].astype(str) == str(line_item)
        )
        matches = self._df[mask]
        if matches.empty:
            return None

        row_index = int(matches.index[0])
        row = matches.iloc[0]
        fields = RowFields(
            product=str(row[self._col("product")]),
            shade_number=str(row[self._col("shade_number")]),
            shade_name=str(row[self._col("shade_name")]),
            hook_code=str(row[self._col("hook_code")]),
            eye_code=str(row[self._col("eye_code")]),
            quantity=_f(row[self._col("quantity")]),
            qty_with_tolerance=_f(row[self._col("qty_with_tolerance")]),
        )
        return row_index, fields

    # ---------- admin panel ---------------------------------------------

    def get_columns(self) -> list[str]:
        """All columns in sheet-native order, for the admin table header."""
        if self._df is None:
            raise RuntimeError("CsvStore.load() must be called before get_columns()")
        return [str(c) for c in self._df.columns]

    def get_rows(self, start_date: date | None, end_date: date | None) -> tuple[list[dict[str, str]], int]:
        """Return (filtered_rows, total_rows).

        Filter by Del Date range (inclusive) if provided and the column exists.
        Unparseable date cells stay out of a range-filtered result (pd.to_datetime
        with errors='coerce' turns them into NaT, which compares False).
        Every cell is stringified so the payload is JSON-safe.
        """
        if self._df is None:
            raise RuntimeError("CsvStore.load() must be called before get_rows()")

        df = self._df
        total = len(df)

        if (start_date or end_date) and DEL_DATE_COL in df.columns:
            parsed = pd.to_datetime(df[DEL_DATE_COL], errors="coerce")
            mask = pd.Series(True, index=df.index)
            if start_date is not None:
                mask &= parsed >= pd.Timestamp(start_date)
            if end_date is not None:
                mask &= parsed <= pd.Timestamp(end_date)
            df = df[mask]

        # Defensive per-cell stringify: astype(str) / fillna('') combos leave
        # float NaN and NaT behind on mixed-dtype columns, which then fail the
        # `list[dict[str, str]]` Pydantic validation. 328 * 34 cells is trivial.
        def _cell(v) -> str:
            if v is None:
                return ""
            if isinstance(v, float) and math.isnan(v):
                return ""
            s = str(v)
            return "" if s in ("nan", "NaT", "NaN") else s

        rows = [
            {str(k): _cell(v) for k, v in rec.items()}
            for rec in df.to_dict("records")
        ]
        return rows, total

    async def update_defect_count(self, row_index: int, count: int) -> None:
        async with self._lock:
            if self._df is None:
                raise RuntimeError("CsvStore.load() must be called before update_defect_count()")

            defect_col = self._col("defect_count")
            self._df.at[row_index, defect_col] = count

            if self._is_xlsx:
                await asyncio.to_thread(self._write_xlsx_cell, row_index, count)
            else:
                await asyncio.to_thread(self._write_csv)

    def _write_csv(self) -> None:
        # Whole-file rewrite. Same fail-soft contract as _write_xlsx_cell:
        # log + retain in-memory state if a transient lock prevents disk write.
        assert self._df is not None
        _retry_on_lock(
            lambda: self._df.to_csv(self.path, index=False),
            label=f"rewrite {self.path.name}", fatal=False, path=self.path,
        )

    # ---------- internals ----------------------------------------------

    def _read(self) -> pd.DataFrame:
        so = self._col("sales_order")
        li = self._col("line_item")
        dtype = {so: str, li: str}

        # pandas uses 0-based header row.
        header_pd = self.config.header_row - 1

        if self._is_xlsx:
            sheet = self.config.xlsx_sheet if self.config.xlsx_sheet is not None else 0
            df = _retry_on_lock(
                lambda: pd.read_excel(self.path, sheet_name=sheet, header=header_pd, dtype=dtype),
                label=f"read {self.path.name}", fatal=True, path=self.path,
            )
        else:
            df = _retry_on_lock(
                lambda: pd.read_csv(self.path, header=header_pd, dtype=dtype),
                label=f"read {self.path.name}", fatal=True, path=self.path,
            )
        assert df is not None  # fatal=True guarantees non-None or raise
        return df

    def _sheet(self, wb):
        return wb[self.config.xlsx_sheet] if self.config.xlsx_sheet else wb.active

    def _write_defect_column_if_missing(self) -> None:
        defect_col = self._col("defect_count")
        header_row = self.config.header_row

        def _do_xlsx() -> None:
            wb = load_workbook(self.path)
            ws = self._sheet(wb)
            col_idx = ws.max_column + 1
            ws.cell(row=header_row, column=col_idx, value=defect_col)
            for r in range(header_row + 1, ws.max_row + 1):
                ws.cell(row=r, column=col_idx, value=0)
            wb.save(self.path)

        def _do_csv() -> None:
            # CSV: safe to rewrite — no formatting to preserve.
            df = pd.read_csv(
                self.path,
                header=header_row - 1,
                dtype={self._col("sales_order"): str, self._col("line_item"): str},
            )
            df[defect_col] = 0
            df.to_csv(self.path, index=False)

        _retry_on_lock(
            _do_xlsx if self._is_xlsx else _do_csv,
            label=f"add {defect_col} column to {self.path.name}",
            fatal=True, path=self.path,
        )

    def _find_defect_col_1based(self) -> int:
        defect_col = self._col("defect_count")

        def _do() -> int:
            wb = load_workbook(self.path, read_only=True)
            ws = self._sheet(wb)
            header_row = self.config.header_row
            for col in range(1, ws.max_column + 1):
                if ws.cell(row=header_row, column=col).value == defect_col:
                    wb.close()
                    return col
            wb.close()
            raise RuntimeError(
                f"'{defect_col}' column not found on row {header_row} of "
                f"sheet {self.config.xlsx_sheet!r} in {self.path}"
            )

        col = _retry_on_lock(_do, label=f"locate {defect_col} column", fatal=True, path=self.path)
        assert col is not None
        return col

    def _write_xlsx_cell(self, row_index: int, count: int) -> None:
        # pandas 0-based row_index + header_row + 1 = Excel row number.
        # (header_row is 1-based; data starts at header_row + 1.)
        excel_row = row_index + self.config.header_row + 1

        def _do() -> None:
            wb = load_workbook(self.path)
            ws = self._sheet(wb)
            ws.cell(row=excel_row, column=self._xlsx_defect_col, value=count)
            wb.save(self.path)

        # fatal=False: if Excel/OneDrive is holding the file mid-session,
        # don't crash the kiosk. The in-memory count is already correct;
        # the next successful write to this row overwrites stale state.
        _retry_on_lock(_do, label=f"write defect count to row {excel_row}", fatal=False, path=self.path)

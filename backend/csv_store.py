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
import os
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


# Per-attempt retry schedule for PermissionError on the data file. Sized
# to absorb a typical OneDrive sync window (5–15s) inside a single
# inner cycle, so the operator usually doesn't see the outer-loop
# backoff kick in. Persistent unavailability (cloud-only hydration,
# Excel left open) is bounded by the outer background-retry loop in
# main.py, not here.
_LOCK_RETRY_DELAYS = (0.5, 1.0, 2.0, 4.0, 8.0)            # ~15.5s

# Windows file attribute set on OneDrive Files-On-Demand cloud-only
# placeholders. See https://learn.microsoft.com/en-us/sharepoint/files-on-demand-windows
_FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS = 0x00400000

T = TypeVar("T")


class NotReadyError(RuntimeError):
    """Raised by store ops when load() hasn't completed yet — typically
    while OneDrive is hydrating a cloud-only Detail10.xlsx on Windows.
    WebSocket handlers translate this to a 'data is loading' ErrorMsg
    instead of crashing the connection."""


def _locked_file_hint(path: Path) -> str:
    return (
        f"could not access {path} — file is locked. "
        f"Likely causes: (1) Excel has the file open (close it; check "
        f"Task Manager for stray EXCEL.EXE); (2) OneDrive is mid-sync; "
        f"(3) the file is a cloud-only placeholder showing a cloud icon "
        f"in Explorer (right-click → 'Always keep on this device' to "
        f"download it permanently); (4) consider moving the project "
        f"out of OneDrive (see WINDOWS.md § 7)."
    )


def _is_cloud_only_placeholder(path: Path) -> bool:
    """True if `path` is a OneDrive Files-On-Demand cloud-only stub.
    Windows-only — returns False on macOS/Linux (st_file_attributes
    is absent there)."""
    try:
        attrs = os.stat(path).st_file_attributes  # type: ignore[attr-defined]
    except (AttributeError, OSError):
        return False
    return bool(attrs & _FILE_ATTRIBUTE_RECALL_ON_DATA_ACCESS)


def _hydrate_if_placeholder(path: Path) -> None:
    """Trigger OneDrive download if `path` is a cloud-only placeholder.
    Reading any byte initiates hydration. We don't wait for it to
    finish — the outer retry loop in main.py will reattempt load()
    and pick up the file once OneDrive has it locally."""
    if not _is_cloud_only_placeholder(path):
        return
    log.info(
        "%s is a OneDrive cloud-only placeholder — reading first byte to "
        "trigger hydration; will retry once download completes",
        path.name,
    )
    try:
        with open(path, "rb") as f:
            f.read(1)
    except PermissionError as e:
        # Hydration trigger is best-effort; the actual read attempt below
        # surfaces any persistent lock.
        log.info("hydration trigger blocked (%s) — OneDrive is still busy", e)


def _retry_on_lock(fn: Callable[[], T], *, label: str, fatal: bool, path: Path) -> T | None:
    """Retry fn() on PermissionError with a short budget (~3.7s).

    fatal=True: re-raise PermissionError with an actionable message after
    the budget is spent. The caller (load() during startup) is wrapped
    in main.py's background retry loop, which absorbs the longer waits.

    fatal=False: log + return None. Used for in-session writes where a
    transient lock must not crash the kiosk; the in-memory state is
    correct and the next successful write reconciles."""
    last_err: PermissionError | None = None
    for delay in (0.0, *_LOCK_RETRY_DELAYS):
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
        # Most recent load() failure, exposed to handlers so the browser
        # can show the operator a useful message while we keep retrying.
        self.loading_error: str | None = None

    # ---------- column shortcuts ---------------------------------------

    def _col(self, field_name: str) -> str:
        return self.config.column(field_name)

    def is_ready(self) -> bool:
        return self._df is not None

    def _require_loaded(self) -> pd.DataFrame:
        if self._df is None:
            raise NotReadyError(
                self.loading_error
                or "data sheet has not finished loading yet"
            )
        return self._df

    # ---------- public API ---------------------------------------------

    def load(self) -> None:
        if not self.path.exists():
            raise FileNotFoundError(f"data file not found: {self.path}")

        # Windows + OneDrive Files-On-Demand: kick the placeholder so
        # OneDrive starts downloading before pandas tries to open it.
        # No-op on macOS/Linux and on already-local files.
        _hydrate_if_placeholder(self.path)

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
        df = self._require_loaded()
        so = self._col("sales_order")
        li = self._col("line_item")
        
        mask = (df[so].astype(str) == str(sales_order)) & (df[li].astype(str) == str(line_item))
        matches = df[mask]
        
        if matches.empty:
            return None
            
        row_index = int(matches.index[0])
        row = matches.iloc[0]
        
        # Restored to original clean mapping without reading defect_count columns
        fields = RowFields(
            product=str(row[self._col("product")]),
            shade_number=str(row[self._col("shade_number")]),
            shade_name=str(row[self._col("shade_name")]),
            hook_code=str(row[self._col("hook_code")]),
            eye_code=str(row[self._col("eye_code")]),
            quantity=_f(row[self._col("quantity")]),
            qty_with_tolerance=_f(row[self._col("qty_with_tolerance")]),
            defect_count=int(_f(row[self._col("defect_count")])),
        )
        return row_index, fields

    # ---------- admin panel ---------------------------------------------

    def get_columns(self) -> list[str]:
        """All columns in sheet-native order, for the admin table header."""
        df = self._require_loaded()
        return [str(c) for c in df.columns]

    def get_rows(self, start_date: date | None, end_date: date | None) -> tuple[list[dict[str, str]], int]:
        """Return (filtered_rows, total_rows).

        Filter by Del Date range (inclusive) if provided and the column exists.
        Unparseable date cells stay out of a range-filtered result (pd.to_datetime
        with errors='coerce' turns them into NaT, which compares False).
        Every cell is stringified so the payload is JSON-safe.
        """
        df = self._require_loaded()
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
            df = self._require_loaded()

            defect_col = self._col("defect_count")
            df.at[row_index, defect_col] = count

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

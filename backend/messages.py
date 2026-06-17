"""Message schemas shared across the /ws/ui and /ws/pi channels.

Kept in lock-step with frontend/src/types/messages.ts. If you change one, change
the other — the two ends rely on the `type` literal for dispatch.
"""

from __future__ import annotations

from typing import Annotated, Literal, Union

from pydantic import BaseModel, Field, TypeAdapter


# ---------- /ws/ui : client -> server --------------------------------------


class LoginMsg(BaseModel):
    type: Literal["login"] = "login"
    email: str
    role: Literal["worker", "admin"]


class LookupMsg(BaseModel):
    type: Literal["lookup"] = "lookup"
    sales_order: str
    line_item: str


class StartJobMsg(BaseModel):
    type: Literal["start_job"] = "start_job"
    item: str
    order: str


class StartMsg(BaseModel):
    type: Literal["start"] = "start"


class StopMsg(BaseModel):
    type: Literal["stop"] = "stop"


class ManualDefectCountMsg(BaseModel):
    type: Literal["manual_defect_count"] = "manual_defect_count"
    defect_count: int


class AdminLoadMsg(BaseModel):
    """Admin asks the server for the current table, optionally filtered by Del Date."""
    type: Literal["admin_load"] = "admin_load"
    start_date: str | None = None   # "YYYY-MM-DD" inclusive
    end_date: str | None = None     # "YYYY-MM-DD" inclusive


UiClientMsg = Annotated[
    Union[LoginMsg, LookupMsg, StopMsg, AdminLoadMsg, StartJobMsg, ManualDefectCountMsg],
    Field(discriminator="type"),
]
ui_client_adapter: TypeAdapter[UiClientMsg] = TypeAdapter(UiClientMsg)


# ---------- /ws/ui : server -> client --------------------------------------


class SessionMsg(BaseModel):
    type: Literal["session"] = "session"
    session_id: str
    role: Literal["worker", "admin"]


class RowFields(BaseModel):
    product: str
    shade_number: str
    shade_name: str
    hook_code: str
    eye_code: str
    quantity: float
    qty_with_tolerance: float
    defect_count: int = 0


class RowMsg(BaseModel):
    type: Literal["row"] = "row"
    fields: RowFields


class ErrorMsg(BaseModel):
    type: Literal["error"] = "error"
    message: str


class StartedMsg(BaseModel):
    type: Literal["started"] = "started"


class CountMsg(BaseModel):
    type: Literal["count"] = "count"
    value: int


class StoppedMsg(BaseModel):
    type: Literal["stopped"] = "stopped"
    final_count: int


class AdminDataMsg(BaseModel):
    """Full table payload — sent in response to admin_load."""
    type: Literal["admin_data"] = "admin_data"
    columns: list[str]
    rows: list[dict[str, str]]
    total: int    # total rows in the dataset (for "Showing N of M")


class AdminRowUpdateMsg(BaseModel):
    """Fan-out broadcast whenever a worker's defect count ticks."""
    type: Literal["admin_row_update"] = "admin_row_update"
    sales_order: str
    line_item: str
    defect_count: int


# ---------- /ws/pi : client -> server --------------------------------------


class IncrementMsg(BaseModel):
    type: Literal["increment"] = "increment"


PiClientMsg = Annotated[Union[IncrementMsg], Field(discriminator="type")]
pi_client_adapter: TypeAdapter[PiClientMsg] = TypeAdapter(PiClientMsg)

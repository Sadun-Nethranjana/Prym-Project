"""TOML-based runtime configuration.

Resolves the data file path against the directory of the config file itself,
so the app doesn't care about the caller's cwd.
"""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal


DEFAULT_CONFIG_NAME = "config.toml"

Role = Literal["worker", "admin"]


@dataclass
class WorkerRecord:
    name: str
    email: str


# Internal field name -> default column header as it would appear in the sheet.
DEFAULT_COLUMNS: dict[str, str] = {
    "sales_order": "Sales Order",
    "line_item": "Line Item",
    "product": "Product",
    "shade_number": "Shade #",
    "shade_name": "Shade Name",
    "hook_code": "Hook Code",
    "eye_code": "Eye Code",
    "quantity": "Quantity",
    "qty_with_tolerance": "Qty with tolerance",
    "defect_count": "Defect count",
}


@dataclass
class AuthConfig:
    worker_email: str
    admin_email: str
    additional_workers: list[WorkerRecord] = field(default_factory=list)

    def role_for(self, email: str) -> Role | None:
        """Return the role for an email, or None if the email is unknown."""
        e = email.strip().lower()
        if e == self.worker_email.lower():
            return "worker"
        if e == self.admin_email.lower():
            return "admin"
        for worker in self.additional_workers:
            if e == worker.email.lower():
                return "worker"
        return None

    def all_workers(self) -> list[WorkerRecord]:
        records = [WorkerRecord(name=self.worker_email, email=self.worker_email)]
        records.extend(self.additional_workers)
        return records


@dataclass
class Config:
    auth: AuthConfig
    data_path: Path
    xlsx_sheet: str | None = None
    # 1-based row index of the header row.
    header_row: int = 1
    # Internal field name -> actual column header in the sheet.
    columns: dict[str, str] = field(default_factory=dict)

    def column(self, field_name: str) -> str:
        return self.columns.get(field_name) or DEFAULT_COLUMNS[field_name]


def _project_root() -> Path:
    return Path(__file__).resolve().parent.parent


def load(config_path: Path | None = None) -> Config:
    if config_path is None:
        env = os.environ.get("HE_VISION_CONFIG")
        config_path = Path(env) if env else _project_root() / DEFAULT_CONFIG_NAME

    config_path = config_path.resolve()
    if not config_path.exists():
        raise FileNotFoundError(f"config file not found: {config_path}")

    with config_path.open("rb") as f:
        doc = tomllib.load(f)

    auth_raw = doc.get("auth") or {}
    worker_email = auth_raw.get("worker_email")
    admin_email = auth_raw.get("admin_email")
    if not worker_email or not admin_email:
        raise ValueError(
            f"{config_path} must define [auth].worker_email and [auth].admin_email"
        )
    if worker_email.strip().lower() == admin_email.strip().lower():
        raise ValueError(
            "[auth].worker_email and admin_email must be different"
        )

    additional_workers_raw = auth_raw.get("additional_workers") or {}
    additional_workers: list[WorkerRecord] = []
    for key, worker_def in additional_workers_raw.items():
        if not isinstance(worker_def, dict):
            continue
        email = worker_def.get("email")
        if not email:
            raise ValueError(
                f"[auth.additional_workers.{key}] must include an email"
            )
        name = worker_def.get("name") or key or email
        additional_workers.append(WorkerRecord(name=name, email=email))

    auth = AuthConfig(
        worker_email=worker_email,
        admin_email=admin_email,
        additional_workers=additional_workers,
    )

    storage = doc.get("storage") or {}
    raw_path = storage.get("data_path")
    if not raw_path:
        raise ValueError(f"{config_path} is missing [storage].data_path")

    data_path = Path(raw_path)
    if not data_path.is_absolute():
        data_path = (config_path.parent / data_path).resolve()

    header_row = int(storage.get("header_row", 1))
    if header_row < 1:
        raise ValueError("[storage].header_row must be >= 1 (1 = first row)")

    columns = dict(storage.get("columns") or {})
    unknown = set(columns) - set(DEFAULT_COLUMNS)
    if unknown:
        raise ValueError(
            f"[storage.columns] has unknown field names: {sorted(unknown)}. "
            f"Known: {sorted(DEFAULT_COLUMNS)}"
        )

    return Config(
        auth=auth,
        data_path=data_path,
        xlsx_sheet=storage.get("xlsx_sheet"),
        header_row=header_row,
        columns=columns,
    )

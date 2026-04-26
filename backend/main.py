"""FastAPI entrypoint: two WebSocket channels + static SPA mount."""

from __future__ import annotations

import asyncio
import logging
import os
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import config as app_config
from datetime import date

from .csv_store import CsvStore, NotReadyError
from .messages import (
    AdminDataMsg,
    AdminLoadMsg,
    AdminRowUpdateMsg,
    CountMsg,
    ErrorMsg,
    LookupMsg,
    LoginMsg,
    RowMsg,
    SessionMsg,
    StartedMsg,
    StartMsg,
    StopMsg,
    StoppedMsg,
    pi_client_adapter,
    ui_client_adapter,
)
from .session import SessionManager

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
log = logging.getLogger("he-vision")

BACKEND_DIR = Path(__file__).resolve().parent
FRONTEND_DIST = BACKEND_DIR.parent / "frontend" / "dist"

cfg = app_config.load()
log.info(
    "config loaded: data_path=%s sheet=%s header_row=%d",
    cfg.data_path, cfg.xlsx_sheet or "(default)", cfg.header_row,
)


def _warn_if_in_onedrive(data_path: Path) -> None:
    """Windows operators routinely clone the project into a OneDrive-synced
    folder (e.g. OneDrive\\Desktop), then hit recurring file locks because
    OneDrive grabs the xlsx during sync. Telling them up front is much
    cheaper than letting them debug retry-loop logs."""
    candidates = [
        os.environ.get("OneDrive"),
        os.environ.get("OneDriveCommercial"),
        os.environ.get("OneDriveConsumer"),
    ]
    for root in candidates:
        if not root:
            continue
        try:
            data_path.resolve().relative_to(Path(root).resolve())
        except ValueError:
            continue
        log.warning(
            "data file is inside OneDrive (%s). OneDrive will periodically "
            "lock the file during sync, causing retry warnings on startup "
            "and during writes. The app handles this — uvicorn will keep "
            "retrying — but for a smooth kiosk experience move the project "
            "to a non-synced folder (e.g. C:\\dev\\he-vision) and run "
            "without --reload. See WINDOWS.md § 7.",
            root,
        )
        return


_warn_if_in_onedrive(cfg.data_path)

csv_store = CsvStore(cfg)
sessions = SessionManager(csv_store)


# User-visible message when a WebSocket op is attempted before load() has
# finished. Hits during Windows + OneDrive cold starts where Detail10.xlsx
# is hydrating from the cloud.
NOT_READY_MESSAGE = (
    "Data sheet is still loading from OneDrive — please try again in a moment."
)


async def _load_with_retry() -> None:
    """Load the data file in the background, retrying forever with bounded
    exponential backoff. Lets uvicorn boot even when Detail10.xlsx is
    a cloud-only OneDrive placeholder, mid-sync, or briefly locked by
    Excel — none of those should crash the kiosk."""
    delay = 1.0
    max_delay = 30.0
    while True:
        try:
            await asyncio.to_thread(csv_store.load)
            csv_store.loading_error = None
            log.info("csv_store ready")
            return
        except asyncio.CancelledError:
            raise
        except Exception as e:
            csv_store.loading_error = str(e)
            log.warning("csv_store.load failed (%s) — retrying in %.1fs", e, delay)
            await asyncio.sleep(delay)
            delay = min(delay * 2, max_delay)


@asynccontextmanager
async def lifespan(app: FastAPI):  # noqa: ARG001
    load_task = asyncio.create_task(_load_with_retry(), name="csv_store_load")
    try:
        yield
    finally:
        load_task.cancel()
        try:
            await load_task
        except (asyncio.CancelledError, Exception):
            pass


app = FastAPI(lifespan=lifespan)

# CORS — permissive for dev (Vite on :5173). Tighten in production.
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


# ---------- helpers --------------------------------------------------------


async def _send(ws: WebSocket, msg) -> None:
    """Send a Pydantic message as JSON; swallow disconnects (caller handles them)."""
    try:
        await ws.send_json(msg.model_dump())
    except Exception:
        pass


def _parse_date(s: str | None) -> date | None:
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


# ---------- /ws/ui ---------------------------------------------------------


@app.websocket("/ws/ui")
async def ws_ui(ws: WebSocket) -> None:
    await ws.accept()
    session_id: str | None = None
    is_admin = False

    try:
        while True:
            raw = await ws.receive_json()
            try:
                msg = ui_client_adapter.validate_python(raw)
            except ValidationError as e:
                await _send(ws, ErrorMsg(message=f"bad message: {e.errors()[0]['msg']}"))
                continue

            if isinstance(msg, LoginMsg):
                expected_role = cfg.auth.role_for(msg.email)
                if expected_role is None or expected_role != msg.role:
                    await _send(ws, ErrorMsg(
                        message=f"Email / role not recognized for {msg.role!r} login.",
                    ))
                    continue

                if expected_role == "admin":
                    # Admins are read-only listeners; no worker session state.
                    is_admin = True
                    sessions.attach_admin(ws)
                    # Pseudo session id so the client has something to echo in
                    # its state; not used by the server for admins.
                    await _send(ws, SessionMsg(session_id="admin", role="admin"))
                    continue

                session = sessions.create(msg.email, expected_role)
                session_id = session.session_id
                sessions.attach_ui(session_id, ws)
                await _send(ws, SessionMsg(session_id=session_id, role=expected_role))

            elif isinstance(msg, AdminLoadMsg):
                if not is_admin:
                    await _send(ws, ErrorMsg(message="admin role required"))
                    continue
                start = _parse_date(msg.start_date)
                end = _parse_date(msg.end_date)
                try:
                    rows, total = csv_store.get_rows(start, end)
                    columns = csv_store.get_columns()
                except NotReadyError:
                    await _send(ws, ErrorMsg(message=NOT_READY_MESSAGE))
                    continue
                await _send(ws, AdminDataMsg(
                    columns=columns,
                    rows=rows,
                    total=total,
                ))

            elif isinstance(msg, LookupMsg):
                if session_id is None:
                    await _send(ws, ErrorMsg(message="not logged in"))
                    continue
                try:
                    hit = csv_store.lookup(msg.sales_order, msg.line_item)
                except NotReadyError:
                    await _send(ws, ErrorMsg(message=NOT_READY_MESSAGE))
                    continue
                if hit is None:
                    await _send(ws, ErrorMsg(message="No order found for that Sales Order + Line Item."))
                    continue
                row_index, fields = hit
                sessions.set_lookup(session_id, msg.sales_order, msg.line_item, row_index, fields)
                await _send(ws, RowMsg(fields=fields))

            elif isinstance(msg, StartMsg):
                if session_id is None or sessions.start(session_id) is None:
                    await _send(ws, ErrorMsg(message="Cannot start — look up an order first."))
                    continue
                await _send(ws, StartedMsg())

            elif isinstance(msg, StopMsg):
                if session_id is None:
                    await _send(ws, ErrorMsg(message="not logged in"))
                    continue
                session = await sessions.stop(session_id)
                if session is None:
                    await _send(ws, ErrorMsg(message="no active session"))
                    continue
                await _send(ws, StoppedMsg(final_count=session.count))

    except WebSocketDisconnect:
        log.info("ui ws disconnected: session=%s admin=%s", session_id, is_admin)
    finally:
        if is_admin:
            sessions.detach_admin(ws)
        if session_id:
            sessions.detach_ui(session_id)
            # End session entirely when UI disconnects — kiosk assumption.
            sessions.end(session_id)


# ---------- /ws/pi ---------------------------------------------------------


@app.websocket("/ws/pi")
async def ws_pi(ws: WebSocket) -> None:
    """Pi channel. Auto-attaches to whichever detection session is currently
    active — the kiosk only ever runs one at a time, so there's no ambiguity."""
    await ws.accept()

    session = sessions.attach_pi_to_active(ws)
    if session is None:
        log.info("pi ws rejected: no active detection session")
        await _send(ws, ErrorMsg(message="no active session — start detection in the UI first"))
        await ws.close(code=1008)
        return

    session_id = session.session_id
    log.info("pi ws attached to session=%s", session_id)

    try:
        while True:
            raw = await ws.receive_json()
            try:
                msg = pi_client_adapter.validate_python(raw)
            except ValidationError:
                continue

            if msg.type == "increment":
                new_count = await sessions.increment(session_id)
                if new_count is None:
                    # Session ended while we were connected.
                    await _send(ws, ErrorMsg(message="session ended"))
                    await ws.close(code=1000)
                    return

                if session.ui_ws is not None:
                    await _send(session.ui_ws, CountMsg(value=new_count))

                # Fan out to any admin dashboards watching the live count.
                if session.sales_order is not None and session.line_item is not None:
                    await sessions.broadcast_to_admins(AdminRowUpdateMsg(
                        sales_order=session.sales_order,
                        line_item=session.line_item,
                        defect_count=new_count,
                    ))

    except WebSocketDisconnect:
        log.info("pi ws disconnected: session=%s", session_id)
    finally:
        sessions.detach_pi(session_id)


# ---------- static frontend (production) ----------------------------------


if FRONTEND_DIST.exists():
    app.mount("/assets", StaticFiles(directory=FRONTEND_DIST / "assets"), name="assets")

    @app.get("/{full_path:path}")
    async def spa(full_path: str):  # noqa: ARG001
        index = FRONTEND_DIST / "index.html"
        if index.exists():
            return FileResponse(index)
        return JSONResponse({"error": "frontend not built"}, status_code=404)
else:
    @app.get("/")
    async def root():
        return {"status": "backend up", "frontend": "not built — run `cd frontend && npm run dev`"}

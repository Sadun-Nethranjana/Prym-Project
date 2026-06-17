"""FastAPI entrypoint: two WebSocket channels + static SPA mount."""

from __future__ import annotations

import subprocess
import sys
import asyncio
import json
import logging
import os
import time
import cv2
import numpy as np
import requests
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse, StreamingResponse
from fastapi.staticfiles import StaticFiles
from pydantic import ValidationError

from . import config as app_config
from .config import Role, WorkerRecord
from datetime import date

from .csv_store import CsvStore, NotReadyError
from backend.Camera import (
    ROI_X,
    ROI_Y,
    ROI_W,
    ROI_H,
    LINE_X_RATIO,
    LINE_BAND_PX,
    PIXELS_IN_BAND_THRESH,
    MIN_TIME_BETWEEN_COUNTS,
    build_belt_mask,
    detect_marks_in_belt,
)
from .messages import (
    AdminDataMsg,
    AdminLoadMsg,
    AdminRowUpdateMsg,
    CountMsg,
    ErrorMsg,
    LookupMsg,
    LoginMsg,
    ManualDefectCountMsg,
    RowMsg,
    SessionMsg,
    StartedMsg,
    StartJobMsg,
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

WORKERS_FILE = BACKEND_DIR / "workers.json"


def _load_runtime_workers() -> list[WorkerRecord]:
    if not WORKERS_FILE.exists():
        return []
    try:
        payload = json.loads(WORKERS_FILE.read_text(encoding="utf-8"))
        raw_workers = payload.get("workers", [])
        workers: list[WorkerRecord] = []
        for item in raw_workers:
            if not isinstance(item, dict):
                continue
            email = item.get("email")
            if not isinstance(email, str) or not email.strip():
                continue
            name = item.get("name") if isinstance(item.get("name"), str) and item.get("name").strip() else email
            workers.append(WorkerRecord(name=name, email=email.strip()))
        return workers
    except Exception:
        return []


def _save_runtime_workers(workers: list[WorkerRecord]) -> None:
    payload = {
        "workers": [
            {"name": w.name, "email": w.email}
            for w in workers
        ]
    }
    WORKERS_FILE.write_text(json.dumps(payload, indent=2), encoding="utf-8")


def _all_worker_records() -> list[WorkerRecord]:
    unique: dict[str, WorkerRecord] = {}
    default = WorkerRecord(name=cfg.auth.worker_email, email=cfg.auth.worker_email)
    for worker in [default] + cfg.auth.additional_workers:
        key = worker.email.strip().lower()
        if not key or key in unique:
            continue
        unique[key] = worker
    return list(unique.values())


cfg.auth.additional_workers.extend(_load_runtime_workers())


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


# ESP32 client helper ------------------------------------------------------
# Use the ESP32 IP address on your LAN.
ESP32_URL = "http://172.20.10.3"

def send_to_esp32(command: str) -> None:
    try:
        requests.get(f"{ESP32_URL}/{command}", timeout=0.5)
    except Exception as e:
        print(f"ESP32 Connection Error: {e}")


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

            elif isinstance(msg, StartJobMsg):
                log.info("job started: %s %s", msg.item, msg.order)
                if session_id is None:
                    await _send(ws, ErrorMsg(message="Cannot start — look up an order first."))
                    continue
                session = sessions.start(session_id)
                if session is None:
                    await _send(ws, ErrorMsg(message="Cannot start — look up an order first."))
                    continue
                # Camera streaming is handled by /video_feed now. Do not spawn camera.py.
                # subprocess.Popen([sys.executable, str(BACKEND_DIR / "camera.py")])
                send_to_esp32("on")
                await _send(ws, StartedMsg())
                await _send(ws, CountMsg(value=session.count))

            elif isinstance(msg, ManualDefectCountMsg):
                if session_id is None:
                    await _send(ws, ErrorMsg(message="Cannot update — not logged in."))
                    continue
                if msg.defect_count < 0:
                    await _send(ws, ErrorMsg(message="Defect count must be 0 or greater."))
                    continue
                session = sessions.get(session_id)
                if session is None or session.row_index is None or session.row_fields is None:
                    await _send(ws, ErrorMsg(message="Cannot update — look up an order first."))
                    continue
                try:
                    await csv_store.update_defect_count(session.row_index, msg.defect_count)
                except NotReadyError:
                    await _send(ws, ErrorMsg(message=NOT_READY_MESSAGE))
                    continue
                session.row_fields.defect_count = msg.defect_count
                if session.active:
                    session.count = msg.defect_count
                    await _send(ws, CountMsg(value=session.count))
                await _send(ws, RowMsg(fields=session.row_fields))
                await sessions.broadcast_to_admins(AdminRowUpdateMsg(
                    sales_order=session.sales_order or "",
                    line_item=session.line_item or "",
                    defect_count=msg.defect_count,
                ))

            elif isinstance(msg, StopMsg):
                if session_id is None:
                    await _send(ws, ErrorMsg(message="not logged in"))
                    continue

                current_session = sessions.get(session_id)
                session = await sessions.stop(session_id)
                if session is None:
                    await _send(ws, ErrorMsg(message="no active session"))
                    continue

                send_to_esp32("off")
                await _send(ws, StoppedMsg(final_count=session.count))

                if current_session is not None:
                    current_session.count = 0

    except WebSocketDisconnect:
        log.info("ui ws disconnected: session=%s admin=%s", session_id, is_admin)
    finally:
        if is_admin:
            sessions.detach_admin(ws)
        if session_id:
            sessions.detach_ui(session_id)
            # End session entirely when UI disconnects — kiosk assumption.
            sessions.end(session_id)


@app.get("/api/admin/workers")
async def get_workers():
    """Return list of registered workers."""
    workers = [
        {"name": w.name, "email": w.email, "role": "worker"}
        for w in _all_worker_records()
    ]
    return {"status": "ok", "workers": workers}


@app.post("/api/admin/add-worker")
async def add_worker(req: Request):
    payload = await req.json()
    name = (payload.get("name") or "").strip()
    email = (payload.get("email") or "").strip().lower()

    if not name or not email:
        return JSONResponse({"status": "error", "message": "Name and email are required."}, status_code=400)
    if email == cfg.auth.admin_email.lower():
        return JSONResponse({"status": "error", "message": "Cannot register the admin email as a worker."}, status_code=400)
    if cfg.auth.role_for(email) is not None:
        return JSONResponse({"status": "error", "message": "A user with that email is already registered."}, status_code=400)

    new_worker = WorkerRecord(name=name, email=email)
    cfg.auth.additional_workers.append(new_worker)

    runtime_workers = _load_runtime_workers()
    runtime_workers.append(new_worker)
    _save_runtime_workers(runtime_workers)

    return {"status": "success"}


@app.post("/camera_update")
async def camera_update(req: Request):
    data = await req.json()

    increment = data.get("increment")
    defect = data.get("defect")

    log.info("camera defect received: increment=%s defect=%s", increment, defect)

    active_session = sessions.active()
    if active_session is None:
        return {"status": "ok"}

    if isinstance(increment, int) and increment > 0:
        new_count = await sessions.increment(active_session.session_id)
        if new_count is None:
            return {"status": "ok"}
        defect = new_count
    elif isinstance(defect, int):
        active_session.count = defect  # fallback compatibility
    else:
        return {"status": "ok"}

    # SEND LIVE UPDATE TO WEBSITE
    await sessions.broadcast_to_ui(
        CountMsg(value=active_session.count)
    )

    return {"status": "ok"}


# ---------- video streaming -----------------------------------------------

video_camera = None

def generate_frames():
    global video_camera
    if video_camera is None or not video_camera.isOpened():
        video_camera = cv2.VideoCapture(0)  # Use 1 if using an external USB camera

    defect_count = 0
    last_count_time = 0.0
    in_band_prev = False

    try:
        while True:
            success, frame = video_camera.read()
            if not success:
                break

            cv2.rectangle(frame, (ROI_X, ROI_Y), (ROI_X + ROI_W, ROI_Y + ROI_H), (255, 255, 0), 2)
            line_x = int(ROI_W * LINE_X_RATIO)
            cv2.line(frame, (ROI_X + line_x, ROI_Y), (ROI_X + line_x, ROI_Y + ROI_H), (0, 255, 255), 2)

            roi = frame[ROI_Y:ROI_Y + ROI_H, ROI_X:ROI_X + ROI_W]
            belt_mask, belt_thresh_preview = build_belt_mask(roi)
            status = "NO BELT"
            mark_bin = np.zeros((ROI_H, ROI_W), dtype=np.uint8)

            if belt_mask is not None:
                status = "BELT OK"
                mark_bin, marks = detect_marks_in_belt(roi, belt_mask)

                belt_edges = cv2.Canny(belt_mask, 50, 150)
                disp_roi = frame[ROI_Y:ROI_Y + ROI_H, ROI_X:ROI_X + ROI_W]
                disp_roi[belt_edges > 0] = (0, 255, 255)
                for (c, (x, y, w, h), area, vr) in marks:
                    cv2.rectangle(
                        frame,
                        (ROI_X + x, ROI_Y + y),
                        (ROI_X + x + w, ROI_Y + y + h),
                        (0, 0, 255), 2,
                    )

                x0 = max(0, line_x - LINE_BAND_PX)
                x1 = min(ROI_W, line_x + LINE_BAND_PX)
                band = mark_bin[:, x0:x1]
                pixels_in_band = int(np.count_nonzero(band))
                in_band_now = (pixels_in_band >= PIXELS_IN_BAND_THRESH)
                now = time.time()
                if (not in_band_prev) and in_band_now and (now - last_count_time > MIN_TIME_BETWEEN_COUNTS):
                    defect_count += 1
                    last_count_time = now
                    try:
                        requests.post(
                            "http://127.0.0.1:8000/camera_update",
                            json={"job_id": 1, "increment": 1},
                            timeout=1,
                        )
                    except Exception:
                        pass
                in_band_prev = in_band_now

                cv2.rectangle(
                    frame,
                    (ROI_X + x0, ROI_Y),
                    (ROI_X + x1, ROI_Y + ROI_H),
                    (255, 0, 0), 2,
                )
                cv2.putText(frame, f"BandPixels: {pixels_in_band}", (20, 150),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, (255, 255, 255), 2)
            else:
                in_band_prev = False

            cv2.putText(frame, f"Defect Count: {defect_count}", (20, 40),
                        cv2.FONT_HERSHEY_SIMPLEX, 1.0, (255, 255, 255), 2)
            cv2.putText(frame, status, (20, 85),
                        cv2.FONT_HERSHEY_SIMPLEX, 0.9,
                        (0, 255, 0) if belt_mask is not None else (0, 0, 255), 2)

            ret, buffer = cv2.imencode('.jpg', frame)
            if not ret:
                break
            frame_bytes = buffer.tobytes()
            yield (b'--frame\r\n'
                   b'Content-Type: image/jpeg\r\n\r\n' + frame_bytes + b'\r\n')
    finally:
        if video_camera is not None:
            video_camera.release()
            video_camera = None

@app.get("/video_feed")
async def video_feed():
    return StreamingResponse(generate_frames(), media_type="multipart/x-mixed-replace; boundary=frame")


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

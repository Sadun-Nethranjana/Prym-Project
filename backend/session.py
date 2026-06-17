"""In-memory session manager.

Designed for a single kiosk. Each session links one UI WebSocket and (after the
worker starts detection) one Pi WebSocket to a specific CSV row.
"""

from __future__ import annotations

import asyncio
import logging
import secrets
from dataclasses import dataclass, field
from typing import Optional

from fastapi import WebSocket
from pydantic import BaseModel

from .config import Role
from .csv_store import CsvStore, NotReadyError
from .messages import RowFields

log = logging.getLogger(__name__)


@dataclass
class Session:
    session_id: str
    email: str
    role: Role
    ui_ws: Optional[WebSocket] = None
    pi_ws: Optional[WebSocket] = None
    sales_order: Optional[str] = None
    line_item: Optional[str] = None
    row_index: Optional[int] = None
    row_fields: Optional[RowFields] = None
    count: int = 0
    active: bool = False


class SessionManager:
    """Kiosk invariant: at most one 'active' detection session at a time.

    Logins create sessions freely, but only the most recent `start()` marks
    its session active, and the Pi channel auto-attaches to whichever that is.
    """

    def __init__(self, csv_store: CsvStore):
        self.csv_store = csv_store
        self._sessions: dict[str, Session] = {}
        self._active_session_id: str | None = None
        # Admin WS listeners — not worker sessions, just passive receivers of
        # the live defect-count broadcast.
        self._admin_sockets: list[WebSocket] = []

    # ---------- lifecycle -------------------------------------------------

    def create(self, email: str, role: Role) -> Session:
        session_id = secrets.token_urlsafe(12)
        session = Session(session_id=session_id, email=email, role=role)
        self._sessions[session_id] = session
        log.info("session created: %s (%s, role=%s)", session_id, email, role)
        return session

    def get(self, session_id: str) -> Session | None:
        return self._sessions.get(session_id)

    def end(self, session_id: str) -> None:
        if session_id in self._sessions:
            del self._sessions[session_id]
            if self._active_session_id == session_id:
                self._active_session_id = None
            log.info("session ended: %s", session_id)

    def active(self) -> Session | None:
        """Return the currently-running detection session, if any."""
        if self._active_session_id is None:
            return None
        return self._sessions.get(self._active_session_id)

    # ---------- socket attachment ----------------------------------------

    def attach_ui(self, session_id: str, ws: WebSocket) -> bool:
        s = self._sessions.get(session_id)
        if not s:
            return False
        s.ui_ws = ws
        return True

    def attach_pi_to_active(self, ws: WebSocket) -> Session | None:
        """Attach a Pi socket to whichever session is currently active.
        Returns None if no session has called start() (or the last one stopped)."""
        s = self.active()
        if s is None:
            return None
        s.pi_ws = ws
        return s

    def detach_ui(self, session_id: str) -> None:
        s = self._sessions.get(session_id)
        if s:
            s.ui_ws = None

    def detach_pi(self, session_id: str) -> None:
        s = self._sessions.get(session_id)
        if s:
            s.pi_ws = None

    # ---------- admin listeners -----------------------------------------

    def attach_admin(self, ws: WebSocket) -> None:
        self._admin_sockets.append(ws)
        log.info("admin ws attached (total admins: %d)", len(self._admin_sockets))

    def detach_admin(self, ws: WebSocket) -> None:
        if ws in self._admin_sockets:
            self._admin_sockets.remove(ws)
            log.info("admin ws detached (remaining: %d)", len(self._admin_sockets))

    async def broadcast_to_admins(self, msg: BaseModel) -> None:
        """Fan-out to every admin socket concurrently. One dead socket won't stall others."""
        if not self._admin_sockets:
            return
        payload = msg.model_dump()
        await asyncio.gather(
            *(ws.send_json(payload) for ws in list(self._admin_sockets)),
            return_exceptions=True,
        )

    async def broadcast_to_ui(self, msg):
        for s in self._sessions.values():
            if s.ui_ws:
                try:
                    await s.ui_ws.send_json(msg.model_dump())
                except:
                    pass

    # ---------- detection-session lifecycle ------------------------------

    def set_lookup(
        self,
        session_id: str,
        sales_order: str,
        line_item: str,
        row_index: int,
        fields: RowFields,
    ) -> None:
        s = self._sessions[session_id]
        s.sales_order = sales_order
        s.line_item = line_item
        s.row_index = row_index
        s.row_fields = fields

    def start(self, session_id: str) -> Session | None:
        s = self._sessions.get(session_id)
        if not s or s.row_index is None:
            return None
        s.count = s.row_fields.defect_count if s.row_fields is not None else 0
        s.active = True
        self._active_session_id = session_id
        log.info("detection started: session=%s row=%d starting_count=%d", session_id, s.row_index, s.count)
        return s

    async def stop(self, session_id: str) -> Session | None:
        s = self._sessions.get(session_id)
        if not s:
            return None
        s.active = False
        if self._active_session_id == session_id:
            self._active_session_id = None
        if s.row_index is not None:
            try:
                await self.csv_store.update_defect_count(s.row_index, s.count)
            except NotReadyError:
                # Defense-in-depth: a session can only have row_index set
                # via a successful lookup (which requires a loaded store),
                # so this branch should be unreachable. Log and keep going
                # rather than crash if the invariant ever breaks.
                log.warning(
                    "stop(%s): csv_store not ready — defect count not persisted",
                    session_id,
                )
        log.info("detection stopped: session=%s final_count=%d", session_id, s.count)
        return s

    async def increment(self, session_id: str) -> int | None:
        """Bump count, write CSV, return new count. None if session not active."""
        s = self._sessions.get(session_id)
        if not s or not s.active or s.row_index is None:
            return None
        s.count += 1
        try:
            await self.csv_store.update_defect_count(s.row_index, s.count)
        except NotReadyError:
            log.warning(
                "increment(%s): csv_store not ready — defect count not persisted",
                session_id,
            )
        return s.count

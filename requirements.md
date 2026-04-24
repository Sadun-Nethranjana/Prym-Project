# Prym — Hook-and-Eye Tape Defect-Detection UI

Source documents analyzed:
1. `Prym.pdf` — written spec of the UI flow.
2. `image.png` — screenshot of the production-planning Excel sheet that backs the UI.

---

## 1. System overview

A touchscreen / kiosk-style UI paired with a Raspberry Pi that runs a computer-vision pipeline to count defects on hook-and-eye tape production lines. The UI:

1. Authenticates a worker.
2. Looks up an order row from the Excel sheet using `Sales Order` + `Line Item`.
3. Lets the worker sanity-check the looked-up values against their paper handbook.
4. Signals the Raspberry Pi to begin defect detection.
5. Writes the live defect count back into the Excel row for that order.

The UI is a strict state machine — one slide at a time, no free navigation, and it always loops back to the login screen when a session ends.

---

## 2. UI flow (from `Prym.pdf`)

### Slide 1 — Login
- Two large buttons: **Worker Login** and **Admin Login**.
- `Worker Login` → Slide 2.
- `Admin Login` → (not specified in this spec — treat as TODO / future scope).

### Slide 2 — Order entry
- Two input fields:
  - **Sales Order** (first line)
  - **Line Item** (second line)
- `OK` button.
- On `OK`, the app looks the row up in the Excel sheet and advances to Slide 3.
- Validation (not in spec, but implied):
  - Both fields required.
  - If no matching row, stay on Slide 2 and show an error.

### Slide 3 — Order details (read-only display)
Displays the following fields read from the matched Excel row:

| Field              | Source column (Excel)        |
| ------------------ | ---------------------------- |
| Product            | `Product`                    |
| Shade #            | `Shade #`                    |
| Shade Name         | `Shade Name`                 |
| Hook Code          | `Hook` / `Hook Code`         |
| Eye Code           | `Eye Code`                   |
| Quantity           | `Quantity`                   |
| Qty with tolerance | `Qty with tolerance`         |

- Worker cross-checks these against their paper handbook.
- `OK` button → fires the "start detection" signal to the Raspberry Pi and advances to Slide 4.

### Slide 4 — Live defect count
- Shows the current **defect count** streamed from the Raspberry Pi.
- In parallel, the app updates the Excel cell on the order's row with the same defect count (so the production planner has a live view).
- Some terminal condition (not specified — e.g. worker presses "Done", or RPi signals end-of-batch) returns the app to Slide 1.

### Implicit state machine
```
  Login ──(Worker Login)──> OrderEntry ──(OK)──> OrderDetails ──(OK)──> Detection ──(Done)──> Login
```

---

## 3. Excel schema (inferred from `image.png`)

The screenshot shows a wide production-planning sheet (~30+ columns, many hundreds of rows, heavy conditional formatting). Columns visible from left to right, best-effort reading:

| # | Column (approx.)                | Notes                                              |
| - | ------------------------------- | -------------------------------------------------- |
| 1 | Product                         | e.g. product family codes                          |
| 2 | Charge / FG                     | charge number or finished-goods marker             |
| 3 | Sales Order                     | **primary lookup key (part 1)**                    |
| 4 | Line Item                       | **primary lookup key (part 2)**                    |
| 5 | Shade #                         | highlighted yellow in the sheet                    |
| 6 | Customer                        | customer name (e.g. "...PVT LTD")                  |
| 7 | Hook Code                       | shown on UI Slide 3                                |
| 8 | Eye Code                        | shown on UI Slide 3                                |
| 9 | Quantity                        | ordered qty                                        |
| 10| Width                           | extender width                                     |
| 11| Production Order Number         | internal order #                                   |
| 12| Qty with tolerance              | shown on UI Slide 3                                |
| 13| Starting Reference #            | yellow-highlighted column                          |
| 14| PLAN STATUS                     | e.g. PLANNED / IN PROGRESS                         |
| 15| Line Allotment                  | which line the order is assigned to                |
| 16| Line                            | line number                                        |
| 17| Current Status                  | Running / Completed / etc. (color-coded)           |
| 18| Remarks                         | free text                                          |
| 19| S'ATE Not ready / ETA ready date| mixed date + status column                         |
| 20| Process Status                  | process-stage status                               |
| 21| FG Balance                      | finished-goods balance                             |
| 22| Production Planned Tasks        |                                                    |
| 23| COMP TOT / COMP QTY             | completed totals (multiple sub-columns)            |
| 24| Dispatch                        | dispatch date/flag                                 |
| 25| Dispatch Tasks                  |                                                    |
| 26| Remarks (2)                     |                                                    |
| 27| ISI Line                        |                                                    |
| 28+| further right-hand columns     | not fully legible in screenshot                    |

### Conditional formatting observed
- **Red rows / cells** → delayed or blocked orders ("Plan delay", "Plan done…").
- **Green** → on-track / completed.
- **Blue** → running / in-progress.
- **Yellow** → key identifier columns (Shade #, Starting Reference).

### Cell that the UI writes to
The spec says: *"update the Excel sheet cell, which is aligned with the entered order number."*

Inferred: for the row matching `(Sales Order, Line Item)`, the app writes the current defect count into a dedicated **Defect Count** column. That column isn't explicitly labelled in the screenshot — it either already exists further right, or must be added as part of this project. **→ Clarify with stakeholder.**

---

## 4. Raspberry Pi integration

- Trigger: UI → Pi signal when worker clicks OK on Slide 3.
- Pi runs defect detection on hook-and-eye tape line(s).
- Pi → UI: streams defect count (protocol unspecified — likely WebSocket, MQTT, HTTP poll, or serial).
- UI → Excel: writes defect count on every update (or at end of batch — clarify).

### Open questions on the Pi side
- How is the session ended — time-based, manual "Done" button, or Pi-side signal?
- Is the count cumulative for the batch, or reset per clicked session?
- How are two workers on two lines disambiguated (if multi-line)?

---

## 5. Open questions / gaps in the spec

1. **Admin login** — scope and capabilities not defined.
2. **Authentication** — no mention of passwords / worker IDs; is it just a role selector?
3. **Excel access** — is this a local `.xlsx` file, a shared network file, OneDrive/SharePoint, or a Google Sheet? File-lock and concurrency behavior depends on this.
4. **Defect-count column** — which column does the write go to? Add one, or use existing?
5. **Transport** between Pi and UI — TCP, MQTT, serial over USB, Wi-Fi?
6. **Error paths** — what happens if the Pi is offline, Excel is locked by another user, or the lookup returns no row?
7. **End-of-session trigger** — who/what returns the UI to Slide 1?
8. **Handbook comparison** — is the worker's handbook cross-check just a manual visual check, or should the UI log their confirmation (audit trail)?

---

## 6. Suggested next steps

1. Get a sample `.xlsx` with real data (or a redacted copy) so column headers can be confirmed exactly.
2. Agree on the defect-count target column.
3. Decide the Pi ↔ UI protocol.
4. Prototype the UI as a simple 4-screen state machine (e.g. PyQt / Tkinter / a minimal web app) with a mock Excel reader.
5. Integrate the Pi signal once the UI skeleton is behaving.

---

## 7. Resolutions to §5 open questions

The kiosk has since been implemented (FastAPI + React + WebSocket + Python/Go mock-Pi). Each question below is tagged with its provenance: `[ANSWERED-BY-CODE]` (the implementation settled it), `[ANSWERED-BY-RESEARCH]` (industry norm or vendor documentation), or `[DEFERRED]` (deliberately out of scope for now).

1. **Admin login — `[ANSWERED-BY-CODE, PARTIAL]`.** Admin is a read-only operator view: a dashboard showing live defect counts and a date-filtered order table. No admin writes (no manual defect override, no session kill, no CSV export). Implemented in [frontend/src/views/AdminPanelView.tsx](frontend/src/views/AdminPanelView.tsx) and gated by `admin_email` in [config.toml](config.toml). Admins attach as read-only listeners on `/ws/ui` ([backend/main.py:118](backend/main.py#L118)).

2. **Authentication — `[ANSWERED-BY-CODE]`.** Email-based role selector, no passwords. [backend/config.py:37](backend/config.py#L37) defines `AuthConfig` with a static whitelist of two emails (`worker_email`, `admin_email`); the server-side `role_for()` resolves any login to `worker`, `admin`, or `None`. Adequate for a single-kiosk, single-line deployment; not adequate for multi-worker scale-out (see §8).

3. **Excel access — `[ANSWERED-BY-CODE]`.** Local file only — `.csv` via pandas or `.xlsx` via openpyxl. Path resolved relative to `config.toml`. In-process concurrency is guarded by an `asyncio.Lock` ([backend/csv_store.py:54](backend/csv_store.py#L54)). **Cross-process concurrency (another user opening the file in Excel) is not handled** — openpyxl's `save()` will raise `PermissionError` and surface as a generic error. See §8 for the recommended follow-up.

4. **Defect-count column — `[ANSWERED-BY-CODE]`.** Auto-added on first boot if missing. Name: `Defect count` (configured by `DEFAULT_COLUMNS` at [backend/config.py:22](backend/config.py#L22)). Appended to the right of the last existing column ([backend/csv_store.py:220](backend/csv_store.py#L220), `ws.max_column + 1`). If the column already exists, it is reused in place.

5. **Transport Pi ↔ UI — `[ANSWERED-BY-CODE]`.** WebSocket over TCP. Two channels on the backend: `/ws/ui` for the browser, `/ws/pi` for the sensor client. The `/ws/pi` channel sends only `increment` messages and is auto-routed to whichever session is currently active (single-kiosk assumption). No MQTT, no serial, no HTTP polling. Client reconnect logic lives in [frontend/src/hooks/useUiSocket.ts](frontend/src/hooks/useUiSocket.ts).

6. **Error paths — `[ANSWERED-BY-RESEARCH + CODE, PARTIAL]`.** Handled: missing-row lookup returns an `ErrorMsg` ([backend/main.py:151](backend/main.py#L151)); no-active-session `/ws/pi` connects are rejected. Not handled: xlsx locked by another user, Pi drops mid-session, backend restart mid-session. Recommendation (openpyxl has no built-in locking; OS-level retry is the accepted idiom): wrap `workbook.save()` in a retry-with-backoff (3 tries, 250 ms → 1 s → 4 s) and surface a user-facing "file in use — close Excel" message on final failure.

7. **End-of-session trigger — `[ANSWERED-BY-CODE]`.** Worker clicks **Stop detection** in [frontend/src/views/DetectionView.tsx:78](frontend/src/views/DetectionView.tsx#L78). The backend writes the final count and transitions the UI back to `order_entry`. A separate **Log out** button from `order_entry` returns to login. No auto-timeout, no Pi-side end-of-batch signal.

8. **Handbook comparison audit — `[DEFERRED with recommendation]`.** Current behaviour: static instruction text on [frontend/src/views/OrderDetailsView.tsx](frontend/src/views/OrderDetailsView.tsx); the worker clicks **Confirm & Start** (line 76–80) with no logged acknowledgment. ISO 9001 Clause 8.5.2 (identification & traceability) and ISO 10013 (electronic records) support treating this click as an audit record. Recommendation when this becomes a requirement: persist `{worker_email, sales_order, line_item, timestamp, displayed_values}` to an append-only audit log (e.g. a SQLite file next to the xlsx). Flagged here so reviewers know it is a deliberate deferral, not an oversight.

---

## 8. Reality-check findings against the real Excel files

These are mismatches between the inferred schema in §3 and the real `H&E Master Plan Final-.xlsx` / `Detail10.xlsx` now present in the project directory. They were not visible in the original screenshot and matter because they will silently break lookups when the app is pointed at real data.

1. **Column-name typo in the planning sheet.** The real sheet uses `Qty with tollerence` (Prym convention, consistent across all 20 `Detail*` tabs). The seeded `backend/data/orders.csv` uses the correct English spelling `Qty with tolerance`, and the code matches the csv spelling. When the app is pointed at the real xlsx, the lookup returns null for this field. *Follow-up:* pick one spelling and make `csv_store.py` tolerant of both (normalise on read).

2. **Header row is row 3, not row 1.** `H&E Master Plan Final-.xlsx` uses row 1 for a title, row 2 blank, headers on row 3. `csv_store.py` assumes headers live in row 1. *Follow-up:* dynamic header detection — scan the first 5 rows for one that contains both `Sales Order` and `Line Item`.

3. **Master plan has 20 sheets and no `Defect count` anywhere.** Sheets: `Detail1`–`Detail11`, `Master Plan`, `Daily Plan`, `Morning meeting pivot new`, `Speed order status`, `Sewing Board`, `Abbriviation`, `Conf.Date Time`, `System Balance zero`, `Product INFO`. Auto-add would place `Defect count` at column 35 of whichever sheet is opened, which risks disturbing conditional formatting and right-hand columns. *Follow-up:* pin the target sheet via `xlsx_sheet` in `config.toml` (already supported, currently commented out) and document this in §4 of the README.

4. **`Detail10.xlsx` already has `Defect count` as column 34.** Use that file as the canonical target for demos against real data; point `data_path` in `config.toml` at it.

### Suggested implementation follow-ups (not yet tracked)

- Normalise `tolerance`/`tollerence` in the `csv_store.py` read path.
- Dynamic header-row detection in `csv_store.py` (scan first 5 rows).
- Retry-with-backoff on `openpyxl` `save()` in `csv_store.py` (per §7 item 6).
- Audit log on the **Confirm & Start** click (per §7 item 8).

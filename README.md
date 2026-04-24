# HE-Vision — Defect Detection Kiosk

A kiosk web app for hook-and-eye tape production workers. Worker logs in, picks an
order by **Sales Order + Line Item**, confirms the details from their handbook,
and sees a live defect count streamed from the production line. The count is
persisted into the source CSV so the planner always has the latest number.

## Architecture at a glance

```
┌──────────────┐   /ws/ui   ┌──────────────┐   /ws/pi   ┌──────────────┐
│  React UI    │ ◀───────▶  │  FastAPI     │ ◀───────── │  Raspberry   │
│  (Vite)      │            │  backend     │            │  Pi sensor   │
└──────────────┘            │  + pandas    │            │  (or fake_pi)│
                            │  + CSV on    │            └──────────────┘
                            │  disk        │
                            └──────────────┘
```

- `/ws/ui` — worker's browser: login, lookup, start, stop, live count pushes.
- `/ws/pi` — sensor client: `increment` events only. The real Pi is out of scope here; `tools/fake_pi.py` stands in for demos and testing.

---

## Quick start

### 1. Backend

```bash
cd /Users/mnimesh/cleartoken/utils/personal/he-vision
python3.13 -m venv .venv        # already done if you see ./.venv
.venv/bin/pip install -r requirements.txt
.venv/bin/uvicorn backend.main:app --reload --port 8000
```

### Configuration

All runtime settings live in [config.toml](config.toml) at the project root:

```toml
[storage]
data_path = "backend/data/orders.csv"   # .csv or .xlsx both work
# xlsx_sheet = "Planning"               # pick the tab name when using .xlsx
```

- **Relative `data_path`** is resolved from the config file's own directory, so
  you can `cd` anywhere and still point uvicorn at this project.
- **`.csv`** — pandas reads and rewrites the whole file on each defect update.
- **`.xlsx`** — pandas reads for lookup, but every defect-count write goes
  through openpyxl at the **cell level**. Conditional formatting, row colors,
  column widths, and formulas on every other cell are preserved. This matters
  for the real production-planning sheet where the red/green/blue row
  highlights carry workflow meaning.
- `HE_VISION_CONFIG=/some/other/config.toml` overrides the default config path.

On first boot the backend auto-adds a `Defect count` column if the data file
doesn't already have one.

### 2. Frontend

```bash
cd frontend
npm install
npm run dev
```

Open **http://localhost:5173**. The Vite dev server proxies `/ws` to the
backend on port 8000, so WebSockets just work.

### 3. Try it end-to-end

1. Log in with any email.
2. Enter a Sales Order + Line Item that exists in the CSV — seeded examples:
   `SO-1001 / 10`, `SO-1001 / 20`, `SO-1002 / 10`, `SO-1003 / 10`, `SO-1003 / 20`.
3. Confirm the details — you land on the detection screen with a live counter at 0.
4. In another terminal, fire some defect events with either mock. Neither
   needs a session ID — the `/ws/pi` channel auto-attaches to whichever
   detection session is currently running (kiosk = one at a time):
   ```bash
   # Python
   .venv/bin/python tools/fake_pi.py --count 5

   # Go (build once, run anywhere — cross-compile for the real Pi later)
   cd tools/mock-pi && go build -o mock-pi .
   ./mock-pi --count 5 --interval 300ms
   ```
5. Watch the counter animate to 5. Open `backend/data/orders.csv` — the row for that
   order now shows `Defect count = 5`.
6. Click **Stop detection** — you return to order entry; the CSV keeps the 5.

### 4. Production build (single origin)

```bash
cd frontend && npm run build
cd .. && .venv/bin/uvicorn backend.main:app --port 8000
```

FastAPI now serves `frontend/dist/` from `/` and the WebSockets from `/ws/*` on
the same origin — open http://localhost:8000.

---

## Project layout

```
he-vision/
├── config.toml            # data_path (.csv or .xlsx) + optional sheet name
├── backend/
│   ├── main.py            # FastAPI app + /ws/ui + /ws/pi + static mount
│   ├── config.py          # tomllib-backed config loader
│   ├── csv_store.py       # pandas for CSV, openpyxl cell-level for XLSX
│   ├── session.py         # in-memory SessionManager
│   ├── messages.py        # Pydantic discriminated unions (shared schema)
│   └── data/orders.csv
├── frontend/
│   └── src/
│       ├── App.tsx        # useReducer view state machine
│       ├── hooks/useUiSocket.ts   # typed WS client w/ reconnect
│       ├── types/messages.ts      # mirrors backend messages.py
│       ├── views/         # Login, OrderEntry, OrderDetails, Detection
│       └── components/ui/ # shadcn-style Button/Input/Label/Card
├── tools/
│   ├── fake_pi.py         # Python mock sensor (quick, no build)
│   └── mock-pi/           # Go mock sensor — static binary, ARM-cross-compilable for the real Pi
│       └── main.go
├── screenshots/           # Captures from worker/admin/demo flows (see § Screenshots)
├── requirements.txt
├── requirements.md
└── README.md
```

## Screenshots

All captures from manual walkthroughs live under [screenshots/](screenshots/). Grouped by flow:

### Worker kiosk flow

- [initial.png](screenshots/initial.png) — login screen on first load
- [worker_signed_in.png](screenshots/worker_signed_in.png) — order-entry after worker login
- [auth_rejected.png](screenshots/auth_rejected.png) — login with an email not in the whitelist
- [details.png](screenshots/details.png) — order-details slide (seeded CSV)
- [detection_0.png](screenshots/detection_0.png) / [detection_7.png](screenshots/detection_7.png) — detection slide at counts 0 and 7
- [detection_nosid_0.png](screenshots/detection_nosid_0.png) / [detection_nosid_6.png](screenshots/detection_nosid_6.png) — same, for the session-less `/ws/pi` auto-routing path
- [after_stop.png](screenshots/after_stop.png) — return to order entry after **Stop detection**

### Admin panel

- [admin_landed.png](screenshots/admin_landed.png) — admin login landing
- [admin_signed_in.png](screenshots/admin_signed_in.png) — dashboard immediately after sign-in
- [admin_live_count.png](screenshots/admin_live_count.png) — live defect count streaming in admin view
- [admin_filtered.png](screenshots/admin_filtered.png) — date-filtered order table

### End-to-end demo runs (seeded CSV)

- [demo_settled.png](screenshots/demo_settled.png) / [demo_stopped.png](screenshots/demo_stopped.png) — first demo run
- [demo2_details.png](screenshots/demo2_details.png) / [demo2_final_8.png](screenshots/demo2_final_8.png) / [demo2_stopped.png](screenshots/demo2_stopped.png) — second demo run
- [defect_demo_10.png](screenshots/defect_demo_10.png) — counter reaching 10 defects

### Real-data runs (against `Detail10.xlsx`)

- [real_details.png](screenshots/real_details.png) / [real_details_10093622.png](screenshots/real_details_10093622.png) — details slide on a real order
- [real_detection_8.png](screenshots/real_detection_8.png) / [real_detection_final.png](screenshots/real_detection_final.png) — detection slide on real data

## Message protocol

See `backend/messages.py` (Python) and `frontend/src/types/messages.ts`
(TypeScript). Both sides agree on a discriminated union with a `type` literal.

| Direction           | Channel   | Messages                                                       |
| ------------------- | --------- | -------------------------------------------------------------- |
| UI → server         | `/ws/ui`  | `login`, `lookup`, `start`, `stop`                             |
| server → UI         | `/ws/ui`  | `session`, `row`, `error`, `started`, `count`, `stopped`       |
| Pi/fake_pi → server | `/ws/pi` | `increment` — server auto-routes to the one active session |

## Out of scope

- Raspberry Pi firmware — backend exposes the endpoint; the device side is a separate track.
- Admin login — button is present on the login screen but only shows an informational message.
- Multi-kiosk scale-out — one backend process against one CSV. A proper DB is needed for multi-line operation.

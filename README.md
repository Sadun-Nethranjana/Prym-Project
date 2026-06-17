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

cd C:\Users\sadun\he-vision\he-vision
.venv\Scripts\Activate.ps1
uvicorn backend.main:app --reload --port 8000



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

cd C:\Users\sadun\he-vision\he-vision\frontend
npm install
npm run dev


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
=======
# Prym Project



## Getting started

To make it easy for you to get started with GitLab, here's a list of recommended next steps.

Already a pro? Just edit this README.md and make it your own. Want to make it easy? [Use the template at the bottom](#editing-this-readme)!

## Add your files

* [Create](https://docs.gitlab.com/user/project/repository/web_editor/#create-a-file) or [upload](https://docs.gitlab.com/user/project/repository/web_editor/#upload-a-file) files
* [Add files using the command line](https://docs.gitlab.com/topics/git/add_files/#add-files-to-a-git-repository) or push an existing Git repository with the following command:

```
cd existing_repo
git remote add origin https://gitlab.com/Sadun-Nethranjana/prym-project.git
git branch -M main
git push -uf origin main
```

## Integrate with your tools

* [Set up project integrations](https://gitlab.com/Sadun-Nethranjana/prym-project/-/settings/integrations)

## Collaborate with your team

* [Invite team members and collaborators](https://docs.gitlab.com/user/project/members/)
* [Create a new merge request](https://docs.gitlab.com/user/project/merge_requests/creating_merge_requests/)
* [Automatically close issues from merge requests](https://docs.gitlab.com/user/project/issues/managing_issues/#closing-issues-automatically)
* [Enable merge request approvals](https://docs.gitlab.com/user/project/merge_requests/approvals/)
* [Set auto-merge](https://docs.gitlab.com/user/project/merge_requests/auto_merge/)

## Test and Deploy

Use the built-in continuous integration in GitLab.

* [Get started with GitLab CI/CD](https://docs.gitlab.com/ci/quick_start/)
* [Analyze your code for known vulnerabilities with Static Application Security Testing (SAST)](https://docs.gitlab.com/user/application_security/sast/)
* [Deploy to Kubernetes, Amazon EC2, or Amazon ECS using Auto Deploy](https://docs.gitlab.com/topics/autodevops/requirements/)
* [Use pull-based deployments for improved Kubernetes management](https://docs.gitlab.com/user/clusters/agent/)
* [Set up protected environments](https://docs.gitlab.com/ci/environments/protected_environments/)

***

# Editing this README

When you're ready to make this README your own, just edit this file and use the handy template below (or feel free to structure it however you want - this is just a starting point!). Thanks to [makeareadme.com](https://www.makeareadme.com/) for this template.

## Suggestions for a good README

Every project is different, so consider which of these sections apply to yours. The sections used in the template are suggestions for most open source projects. Also keep in mind that while a README can be too long and detailed, too long is better than too short. If you think your README is too long, consider utilizing another form of documentation rather than cutting out information.

## Name
Choose a self-explaining name for your project.

## Description
Let people know what your project can do specifically. Provide context and add a link to any reference visitors might be unfamiliar with. A list of Features or a Background subsection can also be added here. If there are alternatives to your project, this is a good place to list differentiating factors.

## Badges
On some READMEs, you may see small images that convey metadata, such as whether or not all the tests are passing for the project. You can use Shields to add some to your README. Many services also have instructions for adding a badge.

## Visuals
Depending on what you are making, it can be a good idea to include screenshots or even a video (you'll frequently see GIFs rather than actual videos). Tools like ttygif can help, but check out Asciinema for a more sophisticated method.

## Installation
Within a particular ecosystem, there may be a common way of installing things, such as using Yarn, NuGet, or Homebrew. However, consider the possibility that whoever is reading your README is a novice and would like more guidance. Listing specific steps helps remove ambiguity and gets people to using your project as quickly as possible. If it only runs in a specific context like a particular programming language version or operating system or has dependencies that have to be installed manually, also add a Requirements subsection.

## Usage
Use examples liberally, and show the expected output if you can. It's helpful to have inline the smallest example of usage that you can demonstrate, while providing links to more sophisticated examples if they are too long to reasonably include in the README.

## Support
Tell people where they can go to for help. It can be any combination of an issue tracker, a chat room, an email address, etc.

## Roadmap
If you have ideas for releases in the future, it is a good idea to list them in the README.

## Contributing
State if you are open to contributions and what your requirements are for accepting them.

For people who want to make changes to your project, it's helpful to have some documentation on how to get started. Perhaps there is a script that they should run or some environment variables that they need to set. Make these steps explicit. These instructions could also be useful to your future self.

You can also document commands to lint the code or run tests. These steps help to ensure high code quality and reduce the likelihood that the changes inadvertently break something. Having instructions for running tests is especially helpful if it requires external setup, such as starting a Selenium server for testing in a browser.

## Authors and acknowledgment
Show your appreciation to those who have contributed to the project.

## License
For open source projects, say how it is licensed.

## Project status
If you have run out of energy or time for your project, put a note at the top of the README saying that development has slowed down or stopped completely. Someone may choose to fork your project or volunteer to step in as a maintainer or owner, allowing your project to keep going. You can also make an explicit request for maintainers.


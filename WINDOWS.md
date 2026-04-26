# Running HE-Vision on Windows

The main [README.md](README.md) is written for macOS / Linux paths
(`.venv/bin/uvicorn`, `python3.13`, etc). On Windows those paths and
commands don't exist — use this guide instead.

Tested on **Windows 10 / 11** with **PowerShell 7** (Windows PowerShell 5.1
also works; differences are called out where they matter).

---

## 1. Prerequisites

Install these once, in this order. All of them put themselves on `PATH`
when you tick the installer's "Add to PATH" box — make sure you tick it.

| Tool | Version | Where |
| --- | --- | --- |
| **Python** | 3.11 or newer (3.13 recommended) | <https://www.python.org/downloads/windows/> |
| **Node.js** | 18 LTS or newer (ships with `npm`) | <https://nodejs.org/en/download> |
| **Go** *(optional — only for `tools/mock-pi`)* | 1.21+ | <https://go.dev/dl/> |
| **Git** *(optional, for cloning)* | latest | <https://git-scm.com/download/win> |

> The backend uses `tomllib`, which is part of Python's standard library
> from **3.11** onward. Anything older will fail on `import tomllib` —
> upgrade Python rather than `pip install tomli`.

Verify everything is reachable before you continue:

```powershell
py --version
node --version
npm --version
go version          # only if you plan to use the Go mock sensor
```

---

## 2. Allow PowerShell to activate virtual environments

This is the **single most common first-time failure on Windows**. By
default, PowerShell refuses to run `Activate.ps1` and you get:

```
.venv\Scripts\Activate.ps1 cannot be loaded because running scripts
is disabled on this system.
```

Open PowerShell **as your normal user** (not Admin) and run once:

```powershell
Set-ExecutionPolicy -Scope CurrentUser -ExecutionPolicy RemoteSigned
```

`RemoteSigned` only allows local scripts to run unsigned — scripts
downloaded from the internet still need a signature. This is the
recommended dev setting per Microsoft's docs.

If you can't or don't want to change the policy, you have two escape
hatches that work without it:

1. Use **Command Prompt** (`cmd.exe`) instead of PowerShell — the
   activation script there is `.venv\Scripts\activate.bat` and doesn't
   touch ExecutionPolicy at all.
2. Skip activation and call the venv's interpreter directly:
   `.venv\Scripts\python.exe -m uvicorn ...` — works in any shell.

---

## 3. Backend (FastAPI)

From the project root in PowerShell:

```powershell
cd path\to\he-vision

# Create the venv (only once)
py -3.13 -m venv .venv

# Activate it (re-run this every new terminal)
.venv\Scripts\Activate.ps1

# Install dependencies
pip install -r requirements.txt

# Run the dev server with hot reload
uvicorn backend.main:app --reload --port 8000
```

Equivalent in **cmd.exe** — only the activate line changes:

```cmd
py -3.13 -m venv .venv
.venv\Scripts\activate.bat
pip install -r requirements.txt
uvicorn backend.main:app --reload --port 8000
```

If activation is blocked and you don't want to change ExecutionPolicy:

```powershell
.venv\Scripts\python.exe -m pip install -r requirements.txt
.venv\Scripts\python.exe -m uvicorn backend.main:app --reload --port 8000
```

The first time it boots, Windows Defender Firewall will pop up asking
whether to allow `python.exe` to accept incoming connections. **Allow
on Private networks**; you don't need Public unless you want other
machines on the LAN to hit the kiosk.

The backend should now be live on <http://localhost:8000>. Configuration
in [config.toml](config.toml) is OS-agnostic — `data_path` is resolved
relative to the config file's own directory, so you don't need to
rewrite paths with backslashes.

> **⚠ Don't run from inside OneDrive.** If you cloned into
> `C:\Users\<you>\OneDrive\...` (e.g. OneDrive-redirected Desktop or
> Documents), OneDrive will periodically lock `Detail10.xlsx` during sync
> and you'll see repeated `file locked ([Errno 13] Permission denied)`
> warnings. The app handles this — uvicorn keeps retrying — but it's
> noisy and writes back to the sheet are flaky. The startup log will
> say `data file is inside OneDrive` if you're affected. **Fixes** in
> order of preference:
>
> 1. Move the project to a non-synced location: `git clone <url> C:\dev\he-vision`.
> 2. Drop `--reload` for kiosk runs (`uvicorn backend.main:app --port 8000`) — `--reload` re-touches files on every code change, which makes OneDrive sync more often.
> 3. Pause OneDrive sync before starting uvicorn: tray → OneDrive icon → ⚙ → **Pause syncing**.

---

## 4. Frontend (Vite + React)

In a **second** PowerShell window (leave the backend running):

```powershell
cd path\to\he-vision\frontend
npm install
npm run dev
```

Open <http://localhost:5173>. Vite proxies `/ws` to the backend on
port 8000, so WebSockets work end-to-end.

> **Long-path warning.** `npm install` creates deeply nested paths under
> `node_modules\`. If you see `ENAMETOOLONG` or `path too long`, enable
> Win32 long-path support once (run as Administrator):
> ```powershell
> New-ItemProperty -Path "HKLM:\SYSTEM\CurrentControlSet\Control\FileSystem" `
>   -Name "LongPathsEnabled" -Value 1 -PropertyType DWORD -Force
> ```
> Then sign out and back in. Most modern Windows 11 installs already
> have this on.

---

## 5. Try it end-to-end

1. Visit <http://localhost:5173> and log in with the worker email from
   `config.toml` (`worker@prym.local` by default).
2. Enter a Sales Order + Line Item from the loaded sheet (the seeded
   examples in the README work against `backend/data/orders.csv`; the
   real data lives in `Detail10.xlsx`).
3. Confirm details — you land on the detection screen with a live counter at 0.
4. In a **third** terminal, fire some defect events:

   > ⚠ Both mocks attach to whichever detection session is currently
   > active. If you skip step 3, the server immediately closes the
   > socket with code 1008 and the mock will exit after 1–2 messages.

   **Python mock** (uses the same venv):
   ```powershell
   .venv\Scripts\python.exe tools\fake_pi.py --count 5
   ```

   **Go mock** (`mock-pi.exe`, since this is Windows):
   ```powershell
   cd tools\mock-pi
   go build -o mock-pi.exe .
   .\mock-pi.exe --count 5 --interval 300ms
   ```

5. Watch the counter animate to 5. Open `backend\data\orders.csv` (or
   `Detail10.xlsx`) — the row for that order now shows `Defect count = 5`.

---

## 6. Production build (single origin)

```powershell
cd frontend
npm run build
cd ..
.venv\Scripts\python.exe -m uvicorn backend.main:app --port 8000
```

FastAPI now serves `frontend\dist\` from `/` and the WebSockets from
`/ws/*` on the same origin — open <http://localhost:8000>.

---

## 7. Troubleshooting cheatsheet

| Symptom | Cause | Fix |
| --- | --- | --- |
| `Activate.ps1 cannot be loaded because running scripts is disabled` | Default ExecutionPolicy | Run `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned` (see § 2) |
| `'python3.13' is not recognized` | The Linux-style command doesn't exist on Windows | Use `py -3.13` (Python launcher) or just `python` if 3.13 is the default |
| `'uvicorn' is not recognized` after install | venv isn't activated in this terminal | Re-run `.venv\Scripts\Activate.ps1`, or call `.venv\Scripts\uvicorn.exe ...` directly |
| `[Errno 13] error while attempting to bind on address ('0.0.0.0', 8000)` | Port already in use (often by a stale uvicorn) | `Get-Process -Id (Get-NetTCPConnection -LocalPort 8000).OwningProcess` then `Stop-Process` it, or pass `--port 8001` |
| `ImportError: No module named 'tomllib'` | Python < 3.11 | Install Python 3.11+; `tomllib` is stdlib from 3.11 |
| `ModuleNotFoundError: No module named 'pandas'` (or any dep) | venv not activated, or installed into a different Python | Activate the venv first (see § 2), then re-run `pip install -r requirements.txt` |
| `error: Microsoft Visual C++ 14.0 or greater is required` during `pip install` | A dep is building from source because no prebuilt wheel exists for your Python version | Either install **Build Tools for Visual Studio 2022** (C++ workload) or downgrade to a Python version that has wheels for `pandas`/`scipy`/`pillow` (3.11–3.13 all have them) |
| `EACCES` / `EPERM` on `npm install` | Antivirus is scanning files mid-install | Allowlist the project folder, or pause real-time scanning for that folder |
| Repeating `WARNING ... read Detail10.xlsx: file locked` in the backend log on startup | OneDrive is hydrating a cloud-only file, holding a brief sync lock, or Excel has the sheet open | The backend keeps retrying with backoff — uvicorn stays up. Open <http://localhost:5173>; you'll see *"Data sheet is still loading from OneDrive — please try again in a moment."* until the log prints `csv_store ready`, at which point the worker UI works without restarting uvicorn. To make this faster on subsequent starts, right-click `Detail10.xlsx` in Explorer → **Always keep on this device** (replaces the cloud icon with a green check). If retries never succeed, the file is genuinely locked — close Excel (Task Manager → kill stray `EXCEL.EXE`). Permanent fix: move the project out of OneDrive (e.g. `C:\dev\he-vision`) so `--reload` and pandas don't fight OneDrive's sync |
| `ENAMETOOLONG` / `path too long` | 260-char `MAX_PATH` limit | Enable LongPathsEnabled (see § 4) |
| Frontend loads but WebSocket can't connect | Backend isn't running, or it's on a different port | Confirm `uvicorn` is up on 8000 and the Vite proxy in [frontend/vite.config.ts](frontend/vite.config.ts) targets that port |
| Firewall popup blocks the connection | Windows Defender Firewall first-run prompt was dismissed | Settings → Network & Internet → Windows Firewall → Allow an app → tick Python (private network) |

---

## 8. Translating commands from the main README

When you read the main [README.md](README.md), apply these substitutions:

| README (macOS/Linux) | Windows equivalent |
| --- | --- |
| `python3.13` | `py -3.13` |
| `.venv/bin/python` | `.venv\Scripts\python.exe` |
| `.venv/bin/pip` | `.venv\Scripts\pip.exe` |
| `.venv/bin/uvicorn` | `.venv\Scripts\uvicorn.exe` (or activate venv and use `uvicorn`) |
| `./mock-pi` | `.\mock-pi.exe` (and build with `go build -o mock-pi.exe .`) |
| `/Users/.../he-vision` | Whatever path you cloned to, e.g. `C:\dev\he-vision` |

Path separators (`/` vs `\`) work either way in most Windows tools, but
the executable extensions (`.exe`, `.bat`, `.ps1`) and venv layout
(`Scripts\` instead of `bin/`) are non-negotiable.

# Runbook: installing, running and demoing RoomReady

**Use this when:** setting the app up on a group member's laptop, before the presentation, or when something breaks.

## Prerequisites

- Python 3.10 or newer. On Windows, tick **"Add python.exe to PATH"** in the installer.
- Internet for the **first run only** (it installs about 150 MB of packages). After that the app works offline.
- Port 8501 free on the laptop.

## Install and run

| Step | Windows | Mac |
|---|---|---|
| 1. Unzip `RoomReady.zip`. Any folder works; a path without `&` is safest | e.g. `E:\iim\RoomReady` | e.g. `~/RoomReady` |
| 2. Start | Double-click `run_windows.bat`, or `./run.sh` in Git Bash | In Terminal: `cd ~/RoomReady && ./run.sh` |
| 3. Wait | The first run takes 1 to 2 min (it creates `.venv` and installs packages) | same |
| 4. Use | The browser opens http://localhost:8501 | same |
| Stop | Close the black window | Ctrl+C |

Check that it works with `.venv\Scripts\python -m pytest -q` (Mac: `.venv/bin/python -m pytest -q`). All tests should pass in under 10 seconds.

## Demo-day checklist (night before)

1. [ ] Run the app once on the presenting laptop **with internet**, so packages are installed.
2. [ ] Turn Wi-Fi off and run it again. It must still start.
3. [ ] Click through all 8 tabs once. The first open of *Before vs after* and *Arrival forecast* takes about 5 s while models train; after that it's instant.
4. [ ] In *Integration & event log*, press **Reset this day's log**, so earlier test messages don't appear on the board.
5. [ ] Set the sidebar to day **7**, PMS **OPERA**, process **Today (manual)**, then press **Start**.
6. [ ] Follow the demo script in the [README](../README.md#3-minute-demo-script).
7. [ ] Keep the backup screen recording on the desktop.

## Troubleshooting

| Symptom | Cause | Fix |
|---|---|---|
| "Python 3.10 or newer is needed" / `'python' is not recognized` | Python isn't installed or isn't on PATH | Install from python.org with "Add to PATH", then reopen the window |
| `pip` errors on first run | No internet, or a proxy on campus Wi-Fi | Use a phone hotspot for the first run |
| Browser shows "This site can't be reached" | The server is still starting, or port 8501 is taken | Wait 10 s and refresh. If the port is taken: `.venv\Scripts\python -m streamlit run app.py --server.port 8502` |
| Browser doesn't open by itself | Pop-up or default-browser setting | Open http://localhost:8501 manually |
| Board shows rooms blocked or extra requests from earlier | Live demo events persist in the log (by design) | *Integration & event log* → **Reset this day's log** |
| Git Bash: `'E:\...\Digital' is not recognized as an internal or external command` | Git Bash starts a `.bat` through cmd.exe, and cmd cuts the path at `&` | Run `./run.sh` in Git Bash, or double-click `run_windows.bat`. Better: rename the folder without `&` |
| Renamed or moved the RoomReady folder | A `.venv` stores the absolute path it was created in. Its activate script and `streamlit.exe` still point at the old path, so a terminal can show `(.venv)` while `python` is really your global Python | Close VS Code terminals, then run `run_windows.bat` or `./run.sh` once: it detects this and rebuilds `.venv` (1-2 min, needs internet). Then open a new terminal |
| `.venv\Scripts\python.exe - Access is denied` while rebuilding, then `failed to locate pyvenv.cfg` | A program still uses the old `.venv` (usually VS Code's Python extension or a running RoomReady window), so it was only half deleted | Close VS Code and RoomReady (or end `python.exe` in Task Manager), delete the `.venv` folder in File Explorer, then run `run_windows.bat` again |
| `timeout: invalid time interval '/t'` when starting from Git Bash | Git Bash's own `timeout` shadowed the Windows one (fixed in 0.3.1) | Use the 0.3.1 `run_windows.bat`, or `./run.sh` in Git Bash |
| Windows won't rename the folder | VS Code, a terminal or the running app has files open in it | Close them first, then rename |
| App errors after replacing files with a newer version | An old `.venv` or an old log file | Delete the `.venv` folder and `data/event_log.sqlite`, then run again |
| Tagger is slow | `ROOMREADY_LLM_MODEL` is set but Ollama isn't running (15 s timeout) | Unset the variable; the rules tagger is the default |
| "Health check: does not match the simulator" in the Integration tab | Live demo events (blocked rooms, malformed messages) changed the log | Expected after demo actions; reset the log to return to the baseline |

## Rollback

Keep the previous `RoomReady.zip`. To roll back, unzip it to a new folder and run it. Nothing is installed
outside the folder, so versions never interfere with each other.

## Updating

1. Change the code or `config.py`.
2. Run `python -m pytest -q`. The docs tests tell you which page needs updating.
3. Add an entry to [CHANGELOG.md](../CHANGELOG.md).
4. Re-zip the folder **without** `.venv/`, `__pycache__/` and `data/event_log.sqlite`.

## Who to ask

| Topic | Owner |
|---|---|
| Simulation assumptions, hotel numbers | *(group member who did the hotel calls)* |
| Models and tagger | *(AI owner)* |
| Screens and demo | *(demo owner)* |
| Slides, Ignite mapping | *(slides owner)* |

Fill in names once the group assigns roles.

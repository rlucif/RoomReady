# RoomReady

**Room-ready prediction and guest-request routing for pilgrim-town hotels.**
This is the DT&ET group project prototype (IIM Bodh Gaya, MBA Term V, 2026-27).

During peak season, a Bodh Gaya hotel often has 20 rooms of one tour group checking out after breakfast
and a bus of 20 more pilgrims arriving at 10:30. Front desk, housekeeping and maintenance coordinate over
WhatsApp. RoomReady sits on top of the hotel's existing booking system (PMS) and does five things:

- It tells housekeepers which room to clean next.
- It predicts when each room will be ready.
- It plans which rooms go to which group.
- It tags guest messages in English, Hindi, Hinglish, Thai and Vietnamese, then routes them with time limits.
- It sells early check-in when a room is predicted to be ready and no tour group promised earlier needs it.

## Run it

**Windows:** double-click `run_windows.bat` (or run it from Command Prompt or PowerShell).
**Git Bash on Windows, Mac or Linux:** open a terminal in this folder and run `./run.sh`.

The folder can have any name. If you rename or move it, the next run notices that the old `.venv`
belongs to the old path and rebuilds it (about 1 to 2 minutes). A path without `&` is still safer for other tools.

The first run creates a private Python environment in `.venv` and installs the packages. That needs
internet and takes about 1 to 2 minutes. After that, the app opens at http://localhost:8501 and works
offline.

You need Python 3.10 or newer. On Windows, tick "Add python.exe to PATH" when you install it.

Manual alternative:
```
python -m venv .venv
.venv\Scripts\activate         (Git Bash: source .venv/Scripts/activate, Mac: source .venv/bin/activate)
python -m pip install -r requirements.txt
python -m streamlit run app.py
```

Run the tests with `python -m pytest -q`. They take under 10 seconds and include checks that keep the docs in step with the code.

**Documentation:** start at [docs/index.md](docs/index.md). For a quick picture, see [ARCHITECTURE.md](ARCHITECTURE.md).
Setup problems are covered in the [runbook](docs/runbook.md), and changes are listed in the [CHANGELOG](CHANGELOG.md).

## 3-minute demo script

1. **Open on the problem.** In the sidebar, choose **Today (manual, WhatsApp)**, press **Start**, then step
   to **10:30**. The Thai bus is in the lobby. On the board, yellow rooms are clean but the desk doesn't know
   it yet, and the header shows guests waiting.
2. **Switch to With RoomReady** at the same time. More rooms are green (sellable), and dirty rooms show a
   predicted ready time.
3. **Front desk & bus planner tab.** Pick the Sri Lankan group and drag the bus ETA earlier. The assignment
   model re-plans which rooms to give the group, keeping it on as few floors as possible.
4. **Guest requests tab.** Send *"Heater not working in room 304, very cold, please jaldi"*, or the Thai
   example. It is tagged Maintenance / High, assigned with a 20-minute SLA, and if the room is about to be
   sold it is blocked and a swap is suggested.
5. **Before vs after tab.** It shows the same day, same guests and same faults, with only the process
   changed. Point to the "average over 10 days" table so nobody thinks it was one lucky day.
6. *(Optional)* **Arrival forecast (real data).** This uses 1.19 lakh real bookings. Group blocks cancel
   61% of the time, so the hotel should staff for expected arrivals and reconfirm group blocks.
7. *(Optional)* **Guest evidence (real reviews).** 17 check-in complaints at 6 of 11 Bodh Gaya hotels,
   each matched to the RoomReady feature that answers it.

## What is real and what is simulated

| Part | Data |
|---|---|
| Hotel day (rooms, checkouts, arrivals, clean times, faults, messages) | **Simulated.** Assumptions are in `roomready/config.py` |
| Clean-time model training history | **Simulated** (60 days). No public dataset records hotel cleaning times |
| Arrival / no-show forecast | **Real public data:** Hotel Booking Demand (Antonio, Almeida & Nunes, 2019, *Data in Brief*, CC BY 4.0), two hotels in Portugal, 2015-17 |
| Guest evidence | **Real reviews** of 11 Bodh Gaya hotels, scanned by hand on 20 Dec 2026 ([review scan](docs/review-scan.md)) |
| PMS adapters | **Illustrative formats**, not the vendors' real API schemas (we have no OPERA or eZee access) |

Each simulated input, its reasoning and public sources are in [docs/assumptions.md](docs/assumptions.md).
The [sensitivity test](docs/sensitivity.md) re-runs the 10 days with kinder and harsher assumptions
(`python scripts/sensitivity.py`, about 20 s): RoomReady lowers the wait in 11 of 12 scenarios, and in the
12th neither process has any real wait. The [stress test](docs/stress-test.md) (`python scripts/stress_test.py`)
checks 200 simulated days, extreme settings and malformed PMS input.

## Optional: use a local language model for tagging

The keyword tagger is the default, so the demo never depends on a model. If [Ollama](https://ollama.com)
is installed and a model has been pulled, start the app with:
```
set ROOMREADY_LLM_MODEL=llama3.2        (Mac: export ROOMREADY_LLM_MODEL=llama3.2)
streamlit run app.py
```
If the model can't be reached, the tagger falls back to the rules automatically.

## Files

```
app.py                     Streamlit screens (8 tabs)
roomready/                 Code: one module per job (see docs/modules.md)
data/hotel_bookings.csv.gz Real dataset (trimmed columns)
data/review_scan.csv       Real hotel reviews scanned by hand (and review_search_log.csv)
run_windows.bat, run.sh    One-click start (run_mac.sh is kept and calls run.sh)
scripts/sensitivity.py     Re-runs the simulation under other assumptions (writes docs/sensitivity.md)
scripts/stress_test.py     200 days, extreme settings and bad PMS input (see docs/stress-test.md)
scripts/venv_check.py      Used by the run scripts: is .venv from this folder, and complete?
tests/                     Code tests + documentation checks
ARCHITECTURE.md            One-page architecture overview
CHANGELOG.md               What changed, when and why
docs/                      Index, ADRs, design and code reviews, module guide, data dictionary, runbook, diagrams
```

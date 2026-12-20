# Changelog

All notable changes to RoomReady. Newest first. Dates are IST.

## 0.3.3 · 20 Dec 2026 · shorter comments (no behaviour change)

- Removed banner and obvious comments; docstrings cut to one line. Kept short notes on non-obvious logic (lock, dataset quirk, idempotency, CR fixes) and usage lines in the scripts.
- Same 45 tests pass; diagrams regenerate byte-identical.

## 0.3.2 · 20 Dec 2026 · code review fixes (schema unchanged)

From the [code review](docs/code-review.md). Regression tests in `tests/test_review_fixes.py`; 45 tests in total.

**Fixed**
- CR1: the bus planner in *Today (manual)* mode used RoomReady's rooms (showed 15 ready instead of 7 on day 7 at 10:00).
  New `simulation.planner_candidates`.
- CR2: event-log reads now take the lock, so several browser tabs can share the log safely.
- CR3: early check-in labels use `config.EARLY_CHECKIN_FEE` instead of a typed "₹500".
- CR5: an old-format log is renamed and kept, not dropped.
- CR6: housekeeping-board tooltips are HTML-escaped.
- CR7: "120 minutes" or "120 people" is no longer read as room 120.
- CR8: `venv_check.py` compares real paths, so junctions and `subst` drives don't force a rebuild.

**Documented**
- CR4: in the simulation, group allocation only sees rooms ready at arrival ([modules.md](docs/modules.md#prototype-shortcuts)).

## 0.3.1 · 19 Dec 2026 · runs from any folder name (schema unchanged)

Found when the project folder (`...Digital Transformation & Emerging Technology...`) would not start from
Git Bash. See finding R9 in the [system design review](docs/system-design-review.md).

**Fixed**
- `run_windows.bat` quotes every path, uses CRLF line endings, and rebuilds `.venv` when the folder was
  renamed or moved (a venv stores its absolute path, so the old one silently falls back to global Python).
- If `.venv` cannot be deleted (a program still uses it), the scripts stop with a clear message instead of
  starting with a half-deleted environment.
- Started from Git Bash, `run_windows.bat` now uses Windows' own `timeout` and `find`, not Git Bash's.
- Package installs always go through the venv's own python (`.venv\Scripts\python.exe -m pip`), never a global pip.

**Added**
- `run.sh`: one-command start for Git Bash on Windows, macOS and Linux. `run_mac.sh` now calls it.
- `scripts/venv_check.py`: tells the run scripts whether `.venv` belongs to this folder and has the packages.
- `tests/test_portability.py`: no hard-coded absolute paths; the project runs from a path with spaces and `&`;
  the venv check spots a renamed folder. 40 tests in total.

## 0.3.0 · 19 Dec 2026 · assumptions and sensitivity test (schema unchanged)

The hotel calls for real baseline numbers were dropped (no time before the deadline), so the
simulated assumptions are now documented and stress-tested instead.

**Added**
- `docs/assumptions.md`: every simulated input with its value, reasoning, public source where one exists,
  and how the pilot would measure it.
- `scripts/sensitivity.py`: re-runs the 10 simulated days under 12 scenarios (manual process kinder or worse,
  4 or 6 housekeepers, cleaning faster or slower, buses earlier or later, and a least-favourable combination).
  Writes `docs/sensitivity.md`, `data/sensitivity.csv` and `docs/diagrams/sensitivity.svg`.
  Result: RoomReady lowers the average wait in all 12 scenarios.
- `tests/test_sensitivity.py`.

## 0.2.0 · 19 Dec 2026 · architecture review fixes (schema version 2)

Changes from the [system design review](docs/system-design-review.md).

**Changed**
- The board and header KPIs in RoomReady mode are now rebuilt from the event log (`projections.py`),
  not from simulator records (R1).
- The event log is split into streams (one per day and PMS), so browser tabs no longer wipe each other's data (R3).
- The pilot design uses Azure SQL + Service Bus instead of Event Hubs, and an offline-first housekeeper app (R6, R7).

**Added**
- Idempotency key per event: re-delivered events are ignored (R3).
- WAL mode, a write lock, and `recorded_at` and `schema_version` columns.
- `safe_ingest`: unreadable PMS messages become `INGEST_ERROR` dead-letter events (R4).
- `ROOM_SNAPSHOT` start-of-day events, and `req_id` on request events.
- An Integration tab health check, plus "replay events", "send a malformed message" and "reset log" buttons.
- Docs: `docs/` index, module guide, data dictionary, runbook, system design review, ADR-0002, ADR-0003, this changelog.
- `tests/test_docs.py` keeps the docs in step with the code. 31 tests in total.

**Fixed**
- Group check-ins assigned by the allocation model were missing from the log (R2).
- Ticket-card text was rendered as HTML without escaping (R5).

## 0.1.0 · 19 Dec 2026 · first working prototype (schema version 1)

- Idea locked: RoomReady (renamed from ParkSync AI) for Bodh Gaya pilgrim hotels.
- Streamlit app with 7 tabs; before vs after simulation; ready-time model; multilingual tagger;
  group allocation (Hungarian); no-show model on real data; PMS adapters; SQLite event log.
- ADR-0001, architecture diagrams, one-click run scripts for Windows and Mac. 20 tests.

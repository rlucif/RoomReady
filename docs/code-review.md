# Code review (20 Dec 2026)

A full read of the code (about 2,400 lines) after v0.3.1, with each suspicion checked by running it.
Verdict: approve. One finding changed what the demo shows (CR1). It is fixed with the others below.
Every fix has a regression test in `tests/test_review_fixes.py` (or the test named in the row).

| # | Where | Finding | Impact | Fix | Status |
|---|---|---|---|---|---|
| CR1 | `app.py`, bus planner | In *Today (manual)* mode the planner counted rooms from the RoomReady run. Day 7 at 10:00 showed 15 rooms ready for the Thai bus when the manual process had 7 | Made RoomReady look less useful than it is, and disagreed with the "Next bus" header number | New `simulation.planner_candidates(res, t, use_forecast)` takes rooms from the run being shown; only RoomReady adds forecast rooms | **Fixed** |
| CR2 | `integration.py`, `EventLog` | One SQLite connection is shared by every browser session. Writes took the lock, reads (`events()`, `count()`) did not | Two tabs open at once could raise "Recursive use of cursors" | Reads take the same lock. The test fails without it | **Fixed** |
| CR3 | `app.py`, front desk tab | "₹500" was typed into two labels | Labels go wrong if the fee in `config.py` changes | Labels use `config.EARLY_CHECKIN_FEE` | **Fixed** |
| CR4 | `simulation.py`, group check-in | Inside the simulation a bus is offered only rooms ready at arrival, so the lateness term of the Hungarian cost is always 0. Over 10 days it placed 296 of 340 group rooms; the rest are roomed one by one near the group's floor | None on the results; matters for how the model is described | Documented in [modules.md](modules.md#prototype-shortcuts). The bus planner tab does use predicted ready times | Documented |
| CR5 | `integration.py`, log start-up | A log file from an older version had its table dropped silently | Fine in a demo; in a pilot it would delete history | The old table is renamed `events_old_<time>` and kept | **Fixed** |
| CR6 | `app.py`, housekeeping board | Room tooltips were not HTML-escaped | None today (the text comes from `config.py`); unsafe if fault text ever comes from a PMS | Escaped | **Fixed** |
| CR7 | `tagger.py`, `extract_room` | "waited 120 minutes" or "120 people" was read as room 120 | Wrong room on a ticket | Numbers followed by minutes, people, pax or ₹, and times such as 10:20, are no longer room numbers | **Fixed** |
| CR8 | `scripts/venv_check.py` | Compared paths with `abspath` | A folder reached through a junction or `subst` drive would rebuild `.venv` on every run | Uses `realpath` | **Fixed** |

## What was already good

- Every file path is relative to the project folder, and every SQL query is parameterised.
- The event log is idempotent and has a dead-letter record for unreadable PMS messages.
- LLM output is checked against fixed lists; ticket text is escaped.
- The app listens on localhost only.
- Both modes replay the same seeded day, so the before/after difference comes from the process alone.

Earlier architecture findings (R1-R9) are in the [system design review](system-design-review.md).

# Stress test (20 Dec 2026)

The prototype was pushed far past a normal demo day to find what breaks. Everything here can be re-run:
`python scripts/stress_test.py` (about 30 s) and `python -m pytest -q` (the findings are in `tests/test_stress.py`).

## Plan

| Area | What could break | How it was tested |
|---|---|---|
| Simulation | Rule breaks on unusual days: a room given twice, a guest roomed before the room is ready, a housekeeper in two rooms | 200 simulated days in both modes, every day checked against 9 rules |
| Results | RoomReady only wins on lucky days | Count of days where RoomReady cuts the wait, worst day in each mode |
| Settings | Crashes or nonsense when `config.py` changes | 19 extreme settings, 10 days each (0 to 12 housekeepers, triple cleaning time, 60% faults, no technicians, small hotels) |
| Event log | Lost or doubled events when several browser tabs write at once; slow with a big log | 16 threads x 400 writes on one log; 2 connections on one file; 100,000 events written, read and re-sent |
| PMS adapters | A bad message crashes the pipeline, or garbage gets in | 9,000 random and malformed messages through all 3 adapters |
| Tagger | Crash or slowdown on odd text; wrong room numbers | 5,000 random strings in 5 scripts and emoji; a 350,000-character message; room-number edge cases |
| Group allocation | Fails with too few rooms or too many guests | No suitable room, more guests than rooms, 200 guests x 400 rooms |
| App | An error on some seed, mode, time or button | 160 scripted interactions: 4 days, both modes, all 3 PMS, first and last time, bus ETA extremes, every button, odd messages |

## What held up

- Event log: no errors and no lost or doubled rows under concurrent writes. 100,000 events write in 0.8 s, read in 0.2 s, and re-sending all of them adds 0.
- Tagger: no crash on any input; 0.3 s for a 350,000-character message.
- Allocation: correct on every edge case; 200 guests x 400 rooms in 0.02 s.
- App: 160 interactions with no exception.
- Simulation speed: about 40 ms per simulated day.

## What broke, and the fix

| # | Finding | Effect | Fix |
|---|---|---|---|
| ST1 | The day generator could book more Suites (or Deluxe) than the hotel had free that day: 18 of 200 days, including day 2 of the 10 used for the KPIs | Guests on those days never got a room and "waited" until midnight, inflating both modes' average wait | Individual bookings fall back to the best room type still available, as a PMS would. Same random draws, so other days are unchanged |
| ST2 | The front desk upgraded guests into the last Suites or Deluxe rooms that later bookings needed (both modes) | A guest who booked a Suite was left with no room; this caused the only 2 days of 200 where RoomReady lost | An upgrade is allowed only if enough rooms of each higher type stay free for the guests who booked them |
| ST3 | Early check-in offers did not reserve the room they promised, so two guests could be promised one room | 40 of 688 promises (6%) were missed by more than 15 min | The offer records its room, holds it until the guest arrives, and gives it to them. Now 5 of 687 (under 1%) |
| ST4 | A room number at the end of a sentence was missed ("AC not working in room 101.") | The request lost its room number | The full stop now blocks only decimals such as 101.5 |
| ST5 | `safe_ingest` crashed on a message that is not plain JSON (bytes, a set) | Broke its promise never to crash the pipeline | The raw message is stored as text |
| ST6 | Adapters accepted impossible times and rooms (26:00, 23:99, room 0, room 999999) | Garbage events in the log | Times must be 00:00-24:00 and rooms must exist on a hotel floor; anything else becomes `INGEST_ERROR` |
| ST7 | No housekeepers crashed the forecast; a hotel under 60 rooms gave meaningless days silently | Confusing failures when editing `config.py` | The forecast copes with no staff; the day generator stops with a clear message under 60 rooms |

### Second pass (same day): your laptop's exact setup

The tests and the app were re-run on Python 3.14 with the same library versions as the team laptop
(pandas 3.1, scikit-learn 1.10, Streamlit 1.68). All tests and 160 app interactions passed; these were left:

| # | Finding | Effect | Fix |
|---|---|---|---|
| ST8 | The event log never closed its database file | Python warned "unclosed database"; on Windows an open file is locked, so the log could not be deleted or moved | `EventLog.close()`, and `with EventLog(...) as log:` closes it; tests now close every log. `.gitignore` also ignores the log's `-wal` and `-shm` files |
| ST9 | RoomReady sold early check-in on the last ready rooms while a tour group, promised earlier, had none (only when capacity runs out) | With 0 or 1 housekeepers RoomReady waited slightly longer than the manual process (609 vs 612 min) | An early check-in is sold only if enough rooms will be ready for every guest promised a room by that time |
| ST10 | The longest bar label in the sensitivity chart (130) ran off the right edge | Label cut off on the slide | The chart's axes now grow to fit the largest value |

## Effect on the headline numbers (10 days, seeds 1-10)

| KPI | Manual, before fixes | Manual, now | RoomReady, before fixes | RoomReady, now |
|---|---|---|---|---|
| Average wait beyond promise | 15.2 min | **12.5 min** | 2.9 min | **2.1 min** |
| Whole bus group roomed | 69 min | **69 min** | 18 min | **26 min** |
| Requests in SLA | 50% | **50%** | 78% | **78%** |
| Early check-in revenue per day | ₹0 | **₹0** | ₹1,700 | **₹1,600** |

Day 2 no longer overbooks, so both waits fall. Groups now take slightly longer with RoomReady because they can
no longer take Suites and Deluxe rooms that later guests booked: the earlier 18 min was too good. Early check-in
earns ₹100 a day less because RoomReady no longer sells rooms a tour group needs (ST9). Over 200 days
RoomReady now cuts the wait on every day (198 of 200 before the fixes; worst day 22.6 → 5.1 min). The sensitivity
test was re-run: RoomReady cuts the wait in 11 of 12 scenarios, and in the 12th neither process has any real wait.

## Not covered

- Many people using one Streamlit server at once (the log is safe; the app itself was not load-tested).
- A real PMS feed: the adapters are illustrations.
- Extreme settings where capacity runs out (0 to 2 housekeepers, triple cleaning time, no technicians) leave
  guests without rooms in both modes. That is expected, not a bug; RoomReady still waits less in every one.

# Module guide

This guide is for a group member who needs to explain, change or extend the code.
Each module is small enough to read in 10 minutes. `tests/test_docs.py` fails if a module in
`roomready/` is not listed here.

## Map

```
app.py ─────────────┬─► simulation.py ──► scenario.py, config.py, ready_model.py, tagger.py, allocation.py
   (screens)        ├─► projections.py ─► integration.py (event log)
                    ├─► forecast.py      (real dataset)
                    ├─► evidence.py      (real hotel reviews)
                    └─► integration.py   (adapters, event log)
```

| Module | Owns | Read this when |
|---|---|---|
| `config.py` | Every simulation assumption: hotel size, staff and speeds, clean times, fault rate, manual-process delays, SLA targets, ₹500 fee | You get real numbers from a hotel. **This is the only file to edit.** |
| `scenario.py` | Builds one simulated day: 45 departures (one Vietnamese group), two arriving buses (Thai 10:30, Sri Lankan 12:30), 16 individual guests, 28 guest messages | You want a different day pattern or more message examples (`MESSAGE_BANK`) |
| `simulation.py` | Minute-by-minute day in two modes (`before` = WhatsApp process, `after` = RoomReady); live ready-time forecast; KPIs; board statuses; rooms the bus planner may offer (`planner_candidates`) | You want to change a process rule or add a KPI |
| `ready_model.py` | Gradient-boosting model of clean time; trained on 60 simulated days of logs | You want to explain the AI part or retrain on real logs |
| `tagger.py` | Language detection and keyword rules for department and urgency, plus room-number extraction; optional Ollama LLM with fallback | Adding a language or keywords |
| `allocation.py` | Group-to-room assignment (Hungarian method) with costs for lateness, upgrades and floor spread | Linking to the Session 6 matching numericals |
| `forecast.py` | No-show model on the real booking dataset; tomorrow's expected arrivals and staffing | The real-data part of the presentation |
| `integration.py` | PMS adapters, canonical `Event`, SQLite `EventLog` (streams, idempotency, WAL), `safe_ingest` dead letters, `EVENT_TYPES` | Adding a PMS or an event type |
| `projections.py` | Rebuilds the board and operational KPIs by replaying the log | Proving "the log is the source of truth" |
| `evidence.py` | Loads the hand-scanned hotel reviews (`data/review_scan.csv`), counts check-in complaints and maps each type to a RoomReady feature | Updating the review scan or the *Guest evidence* tab |
| `app.py` | Streamlit screens: 8 tabs, sidebar clock | Changing what is shown |

## How to…

**Use real hotel numbers.** Edit `config.py` (for example `BASE_CLEAN`, `HOUSEKEEPERS`, `MANUAL_*` delays),
then run `python -m pytest -q`. If the "RoomReady beats manual" test fails, the real numbers changed the
story. Report that honestly instead of tuning it away.

**Add a PMS adapter.** In `integration.py`, subclass `PMSAdapter` with `name`, `to_native` and `from_native`,
then add it to `ADAPTERS`. Add a row to the adapters table in [data-dictionary.md](data-dictionary.md).
The round-trip test picks it up automatically.

**Add a language.** In `tagger.py`, add keywords to each department in `KEYWORDS` and urgency words to
`HIGH_WORDS`. Add script or character detection in `detect_language`. Add 2 or 3 test messages to
`scenario.MESSAGE_BANK`. The accuracy test requires at least 90% correct departments.

**Add an event type.** Add it to `integration.EVENT_TYPES`. If it changes a room's status, add it to
`projections.TRANSITIONS`. Emit it in `simulation.py`, and add a row to
[data-dictionary.md](data-dictionary.md#event-types). The tests fail if any of these is missed.

**Use a local LLM for tagging.** Install Ollama, pull a model, then set `ROOMREADY_LLM_MODEL` (see the README).

## Prototype shortcuts

These are deliberate simplifications. Say them out loud in the viva, and remove them in a pilot.

1. **The rules engine and the ready-time forecast live inside the simulator** and read its room records,
   not the event log. Only the board and the KPIs are rebuilt from the log ([ADR-0002](adr/0002-event-log-source-of-truth.md)).
   In the pilot, the rules service subscribes to the log.
2. **Operations data is simulated.** Clean times, faults and manual delays are assumptions in `config.py`.
   Each one is explained in [assumptions.md](assumptions.md), and `scripts/sensitivity.py` checks that the
   result holds when they change ([sensitivity.md](sensitivity.md)).
3. **Adapters use illustrative formats.** We have no OPERA, eZee or IDS Next access.
4. **Group check-in in the simulation uses only rooms ready when the bus arrives**, so the lateness
   term of the allocation cost is 0 there; members who don't fit are roomed one by one near the group's floor.
   The bus planner tab uses `simulation.planner_candidates`, which adds forecast rooms in RoomReady mode
   ([code review](code-review.md), CR4).
5. **One process, one machine.** The event log is SQLite on the laptop. The pilot uses Azure SQL ([ADR-0003](adr/0003-pilot-platform.md)).
6. **The clean-time model trains on simulated history** generated by the same process as the test day,
   so its accuracy is optimistic. The 1-hour-ahead forecast error (about 18 min) is the more honest number,
   because it includes queueing and unforeseen faults.

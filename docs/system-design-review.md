# System design review: RoomReady

**Reviewed:** 19 Dec 2026 · **Scope:** prototype (v0.2) and proposed pilot · **Result:** fit for purpose as a
prototype. Eight findings: four fixed in code, two fixed in the pilot design, two left as stated limits.

This review asks whether the design does what it claims, where it breaks, and what changes when it moves
into a real hotel. The decisions themselves are recorded in the [ADRs](adr/).

## 1. Requirements

### Functional (prototype)

| # | Requirement | Where |
|---|---|---|
| F1 | Take checkout and check-in events from any PMS through an adapter | `integration.py` |
| F2 | Keep one shared, append-only record of everything that happens | `integration.EventLog` |
| F3 | Show each room's live status and its predicted ready time | Housekeeping board, `projections.board`, `simulation.forecast_at` |
| F4 | Tell housekeepers which room to clean next (the room the next guest needs) | `simulation.demand_priority` |
| F5 | Plan which rooms go to an arriving tour group | `allocation.allocate_group` |
| F6 | Tag guest messages (5 languages), route them with an SLA timer, escalate late ones | `tagger.py`, simulator step 4 |
| F7 | Offer paid early check-in when a room is predicted ready and not needed by guests promised earlier | simulator step 7 |
| F8 | Compare KPIs before vs after on the same day | Before vs after tab |
| F9 | Forecast no-shows from booking history (real data) | `forecast.py` |

### Non-functional

| Quality | Prototype target | Pilot target | Status |
|---|---|---|---|
| Cost | ₹0 | Low tens of thousands of ₹ a month; covered by early check-in revenue | Met / to verify |
| Runs offline | Yes (presentation day) | Housekeeper app works through network drops | Met / designed (ADR-0003) |
| Latency | Screen refresh < 1 s | Status visible to the desk < 5 s after a tap | Met (log replay about 1 ms) |
| Correctness | Replayed state = simulated state | No lost or doubled events | Met (tested) |
| Availability | Single laptop | If RoomReady is down, the hotel keeps working on PMS + WhatsApp | By design: PMS untouched |
| Privacy | Synthetic data only | DPDP Act 2023: minimise, retain 90 days, mask names | Planned |
| Explainability | Every number traceable | Managers can see why a room or urgency was chosen | Met (matched keywords, cost terms) |

### Constraints

One week to build, a student team, no PMS vendor access, no public data on cleaning times, and a laptop for the demo.

## 2. Load estimate

These figures are measured on simulated day 7 for a 120-room hotel.

| Measure | One hotel | 100 hotels (chain scenario) |
|---|---|---|
| Events per day | about 420 (120 start-of-day snapshots, 45 checkouts, 50 check-ins, 28 requests, …) | about 42,000 |
| Peak rate | about 50 checkouts in 2 hours, under 1 event a second | under 50 events a second |
| Storage | about 120 KB a day (SQLite with index) | about 4 GB a year |
| Full-day replay | about 1 ms | partitioned by hotel and day, so the same |

**What this means:** the load is tiny. Throughput never drives the design. Reliability (no lost or
doubled events), offline tolerance and staff adoption do. This is why the pilot design dropped the
streaming platform it first proposed (see finding R6).

## 3. Data flow

```
PMS message ──adapter──► canonical Event ──► EventLog (stream = hotel/day, key = idempotency key)
                                              │
     guest text ──tagger──► REQUEST_CREATED ──┤
                                              ├──► projections.board(t)  ──► housekeeping board, header KPIs
                                              ├──► projections.kpis()     ──► health check, manager KPIs
                                              └──► (pilot) forecast + rules read the same log
```

Full event schema: [data-dictionary.md](data-dictionary.md).

## 4. Findings

| # | Finding | Risk | Resolution | Status |
|---|---|---|---|---|
| R1 | The architecture said "screens read from the event log", but the board read the simulator's internal records. The log was only a copy. | The central claim could not be demonstrated | Added `projections.py`. In RoomReady mode the board and header KPIs are now rebuilt from the log. A test checks that the replayed state equals the simulator's at every 15 minutes, and that the KPIs match exactly. | **Fixed** |
| R2 | Group check-ins assigned by the allocation model never reached the log. Rooms showed Ready after guests were in them. | Wrong board, wrong KPIs | `CHECKED_IN` is now emitted for every assignment path. `ROOM_READY` is emitted when it happens, so same-minute ordering is right. | **Fixed** |
| R3 | The log was one shared table. Changing the day in one browser tab wiped the log for every tab. There was no protection against duplicate delivery. | Data loss; double-counted checkouts when a webhook retries | Each stream is one hotel-day. Every event has an idempotency key (`UNIQUE(stream, event_key)`), writes are serialised with a lock, and SQLite runs in WAL mode. The schema version is stored on each row. | **Fixed** |
| R4 | A malformed PMS message would raise an exception and stop the pipeline | One bad message breaks the demo or the pilot | `safe_ingest` turns any parse failure into an `INGEST_ERROR` event that keeps the raw payload, so it can be replayed. This is a dead-letter pattern. | **Fixed** |
| R5 | Text from guests or from the optional LLM was rendered as HTML on the ticket card without escaping | HTML injection on a staff screen | All card fields are escaped. LLM output is also validated against a fixed set of departments and urgencies. | **Fixed** |
| R6 | The pilot used Azure Event Hubs, a streaming platform sized for millions of events, for about 420 events a day | Unneeded cost and complexity | The pilot now uses an Azure SQL events table plus a Service Bus queue, which has retries and dead-lettering built in. See ADR-0003. | **Fixed (design)** |
| R7 | The pilot assumed a stable internet connection. Bodh Gaya hotels see outages, and housekeepers use basic phones. | Staff go back to WhatsApp and the data stops | The housekeeper app becomes an offline-first PWA: it queues taps and voice notes and syncs later. The event key makes replays safe. The PMS stays the system of record, so an outage falls back to today's process. | **Fixed (design)** |
| R8 | The ready-time forecast and the rules engine still read the simulator's room records, not the log | The prototype shortcut must be removed in the pilot | Stated in [modules.md](modules.md#prototype-shortcuts). The pilot rules service subscribes to the log. | Documented |
| R9 | The launch scripts assumed the folder path never changes and is safe for cmd.exe. On a Windows path containing `&` (`...Digital Transformation & Emerging Technology...`), starting the `.bat` from Git Bash failed, and after the folder was renamed the `.venv` still pointed at the old path | The app does not start on a group member's laptop; a terminal shows `(.venv)` but uses global Python | Code was already path-safe (all paths relative to `__file__`). Launchers now quote every path, use CRLF, and run `scripts/venv_check.py`, which compares the path recorded in `.venv` with the current folder and rebuilds `.venv` when they differ. New `run.sh` works in Git Bash, macOS and Linux. `tests/test_portability.py` runs the project from a path with spaces and `&` and blocks hard-coded absolute paths | **Fixed** |

## 5. Failure modes

| Failure | What happens in the prototype | Pilot behaviour |
|---|---|---|
| PMS sends the same event twice | Ignored (same key) | Same; Service Bus also de-duplicates |
| PMS sends an unreadable event | `INGEST_ERROR` stored with the raw payload | Dead-letter queue and an alert to the duty manager |
| Event arrives late (out of order) | The replay sorts by event time | Same; `recorded_at` shows the delay so adapter lag can be monitored |
| Local LLM is slow or down | The tagger falls back to rules after the timeout | Same; the language service has a rules fallback |
| Housekeeper offline | n/a | Taps are queued on the phone and synced later |
| RoomReady down | n/a | The PMS and WhatsApp still work; nothing is lost from the PMS |
| Model drifts (new staff, new season) | n/a | Track 1-hour-ahead forecast error daily; retrain weekly; alert if over 20 min |

## 6. Security and privacy

- The app binds to `localhost` only and sends no usage statistics (`.streamlit/config.toml`).
- The prototype holds only synthetic guest names and messages. The real dataset has no personal identifiers.
- The pilot needs: a DPDP Act 2023 notice to guests, a 90-day retention period for message text,
  role-based access (housekeepers see rooms, not names), and an audit trail (the log already provides one).
- Staff tracking is sensitive. Show team-level KPIs, never per-person speed rankings. This is also a
  change-management point for the presentation.

## 7. Monitoring (pilot)

| Signal | Alert when |
|---|---|
| Adapter lag (`recorded_at` minus event time) | Over 2 minutes |
| `INGEST_ERROR` count | Any |
| Requests escalated | More than 3 in an hour |
| Forecast error 1 hour ahead (already computed in `simulation.prediction_accuracy`) | Over 20 min daily average |
| Rooms "clean, not released" for over 15 min | Any |

## 8. What to revisit as it grows

- **Multi-property:** the stream key becomes `hotel_id/business_date`. Add a property dimension to the KPIs.
- **Write-back to the PMS:** room status written back to the PMS needs the vendor's certification. Read-only is enough for a pilot.
- **Models:** retrain on the hotel's own log. Add the staff roster and the arrival forecast as inputs to the cleaning priority.
- **Microsoft mapping:** verify Ignite 2026 announcements against the Book of News before they replace the pilot services.

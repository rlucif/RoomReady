# RoomReady architecture

**In one sentence:** RoomReady is a thin layer over a hotel's existing booking system (PMS). Every update
from the PMS, housekeepers, technicians and guests becomes an event in one log, and the screens are
rebuilt from that log. The PMS itself is never changed.

![RoomReady prototype architecture](docs/diagrams/roomready_architecture_prototype.png)

## Goals

1. Cut the time between "guest checks out" and "the desk can sell the room", above all when a tour bus arrives.
2. Stop guest requests from getting lost, in any of the 5 languages a Bodh Gaya hotel hears.
3. Work with any PMS, and keep working the old way if RoomReady is down.
4. For the course: a working, offline, ₹0 prototype that shows the transformation honestly.

## Components

| Layer | What it does | Code |
|---|---|---|
| Existing systems | PMS (OPERA / eZee / IDS Next), guest messages, booking history; unchanged | simulated in `scenario.py`; real data in `data/` |
| Integration | One adapter per PMS turns native messages into canonical events; the tagger turns guest text into tagged requests | `integration.py`, `tagger.py` |
| Shared data | Append-only, duplicate-safe event log, one stream per hotel-day | `integration.EventLog` |
| Decide | Rules (cleaning priority, assignment, SLA timers, escalation) are plain automation. AI and optimisation: ready-time model, group allocation, no-show forecast | `simulation.py`, `ready_model.py`, `allocation.py`, `forecast.py` |
| Screens | Housekeeping board, front desk and bus planner, guest chat, before-vs-after KPIs, real-data forecast, integration view | `app.py`, `projections.py` |

Module-level detail: [docs/modules.md](docs/modules.md). Event and KPI definitions: [docs/data-dictionary.md](docs/data-dictionary.md).

## Key decisions

| ADR | Decision | Status |
|---|---|---|
| [0001](docs/adr/0001-prototype-architecture.md) | One modular Python app (Streamlit + SQLite), not microservices or low-code | Accepted |
| [0002](docs/adr/0002-event-log-source-of-truth.md) | The event log is the source of truth; screens are projections; idempotent, partitioned log | Accepted |
| [0003](docs/adr/0003-pilot-platform.md) | Pilot on small managed services (Azure SQL + Service Bus, Functions, Azure ML, offline-first PWA, Power BI) | Proposed |

## From prototype to pilot

![RoomReady pilot architecture](docs/diagrams/roomready_architecture_pilot.png)

The layers and the data flow stay the same. Only the adapters (real vendor APIs) and the hosting change.
The [system design review](docs/system-design-review.md) covers the load estimate (about 420 events per
hotel-day), failure modes, privacy and monitoring.

## Honest limits

Hotel operations data is simulated, and the assumptions are in `roomready/config.py`. PMS formats are
illustrative. The rules engine and the forecast still read simulator records; only the board and the KPIs
are rebuilt from the log. See [prototype shortcuts](docs/modules.md#prototype-shortcuts).

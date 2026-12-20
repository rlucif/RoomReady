# ADR-0001: Prototype architecture (one modular Python app around an event log)

**Status:** Accepted (prototype)
**Date:** 19 Dec 2026
**Deciders:** DTET project group (IIM Bodh Gaya, Term V)

## Context

**The idea we locked.** RoomReady (earlier working name ParkSync AI) is a thin layer on top of a hotel's
existing booking system (PMS). It targets one problem: *the room isn't ready when the guest arrives.*
The setting is a 120-room mid-scale pilgrim hotel in Bodh Gaya in peak season (October to March).
Tour groups from Thailand, Vietnam, Sri Lanka and elsewhere check out after early prayers and breakfast,
and new groups arrive by bus around midday. So 20 or more rooms have to turn over at once.

**What goes wrong today.** The front desk, housekeeping and maintenance coordinate by phone and WhatsApp.
The front desk learns late that a room has been vacated or cleaned. The supervisor inspects in batches.
A fault such as a broken heater is found late. Guest messages in four or five languages get lost in the
group chat. The result is that clean rooms sit unsold, buses wait in the lobby, and nobody can confidently
sell early check-in.

**Constraints.**
- One week to build, with ₹0 budget. It must run on a student laptop (Windows or Mac) and work offline in class.
- We have no access to a real PMS (OPERA, eZee or IDS Next). The integration has to be mocked, and the slides must say so.
- No public dataset records hotel cleaning times, so operations data has to be simulated. Where real
  public data exists (booking cancellations), we use it.
- The professor's brief asks for a working prototype that demonstrates the transformation, not a production system.
- The design must show a credible path to a real hotel. That means it keeps the PMS as the system of record
  (the strangler pattern from Session 10) and stays vendor-neutral.

## Decision

Build **one Python application with clear internal module boundaries**:

- A Streamlit app provides the user interface.
- An **append-only event log on SQLite** sits at the centre.
- **PMS adapters** sit at the edge. Each one turns a vendor's messages into canonical events.
- The **rules engine**, the **AI models** (scikit-learn), and the **assignment solver** (SciPy) all read from the log.

![RoomReady prototype architecture](../diagrams/roomready_architecture_prototype.png)

How it grows for a real-hotel pilot: [pilot diagram](../diagrams/roomready_architecture_pilot.png) and [ADR-0003](0003-pilot-platform.md).

Each module matches a service we would split out later. The prototype ships as a folder with a one-click run
script.

```
Hotel PMS (OPERA / eZee / IDS Next) ──► PMS adapter ──► Event log (SQLite) ──► Rules engine ──► Housekeeping board
Guest messages (any language) ──────────► Tagger ───────┘          │              (assign, SLA timers, escalate)
                                                                     ├──► Ready-time model ──► Group allocation ──► Front desk
                                                                     ├──► Arrival forecast (real data)
                                                                     └──► Manager KPIs (before vs after)
```

| Module | File | Kind |
|---|---|---|
| PMS adapters, event log | `roomready/integration.py` | Integration ("Sync") |
| Day simulator (before and after process) | `roomready/simulation.py`, `scenario.py`, `config.py` | Mock world |
| Room-ready time model | `roomready/ready_model.py` | AI (gradient boosting) |
| Guest message tagger | `roomready/tagger.py` | Rules first, optional local LLM |
| Group room allocation | `roomready/allocation.py` | Optimisation (Hungarian method) |
| Arrival / no-show forecast | `roomready/forecast.py` | AI on real public data |
| Screens | `app.py` | Streamlit |

## Options considered

### Option A: Modular Python app with Streamlit, SQLite event log, and adapters (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Low: one language, one process, one command to run |
| Cost | ₹0; works offline |
| Scalability | One hotel, one machine. Enough for a demo and a single-property pilot |
| Team familiarity | High: Python and pandas are already used in the course |

**Pros:** We can build it in a week. The demo can't break because a network or cloud service is down. The
module boundaries already show the future services. The adapter and event-log design is the real
architectural idea, and it is visible on screen.
**Cons:** Streamlit is not a production front end for housekeepers' phones. SQLite is single-writer.
Everything runs in one process.

### Option B: Microservices (FastAPI services, message broker, React front end, Docker)

| Dimension | Assessment |
|---|---|
| Complexity | High: 5+ services, a broker, a container setup |
| Cost | ₹0 locally, but hours of setup on every laptop |
| Scalability | High |
| Team familiarity | Low to medium |

**Pros:** It looks like the target state, and it scales to a hotel chain.
**Cons:** It would take most of the week to build. The demo depends on Docker working on presentation day.
It adds no business insight. As Session 10 argued, microservices are a destination, not a starting point.

### Option C: Low-code on the Microsoft stack (Power Apps, Power Automate, Power BI)

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Needs licences or trials and a tenant; the student tenant may block features |
| Scalability | Medium |
| Team familiarity | Medium |

**Pros:** It fits the brief's Microsoft angle, and hotel staff would find Power Apps familiar.
**Cons:** Custom ML and the assignment solver are awkward to build here. Licensing could block the demo.
It would be harder to show *how* the prediction works.

### Option D: Modify the PMS itself

This option was rejected. Students can't get vendor access. Most Indian mid-scale hotels can't change
their PMS anyway, and the vendor-neutral layer is the business point.

## Trade-off analysis

The deciding factor is the brief. The professor grades the transformation story (sector, data,
journey, problem, solution) and a prototype that *works*, so build risk weighs more than scalability.

Option A keeps the architecture honest: the PMS stays the system of record, and adapters plus an event
log is exactly how a strangler layer starts. It also keeps the demo safe, because it needs no internet, no
cloud tenant and no Docker.

We give up a production-grade UI and multi-user concurrency. That is acceptable for a prototype. The
module boundaries map one-to-one onto Option B's services when a pilot needs them, and onto Microsoft
services in the Ignite mapping. Microsoft is covered as a mapping slide, which is what the brief asks for,
not as a runtime dependency.

**AI vs plain automation (honest framing).** Most of the measured gain comes from **automation and data
flow**: instant status, a priority cleaning queue, one-tap inspection and SLA timers. AI adds three things
on top:
1. ready-time prediction (for promises and early check-in);
2. multilingual message tagging;
3. no-show forecasting (for staffing and reconfirming group blocks).

The language model is optional. The keyword tagger is the default, so the demo never waits on a model.

## Feasibility evidence (measured on this prototype)

| Check | Result |
|---|---|
| Libraries install and run on Python 3.10+ (Streamlit, pandas, scikit-learn, SciPy, Plotly) | Yes, about 1 minute to install |
| Real data available offline | Hotel Booking Demand, 119,388 bookings, bundled (0.7 MB, gzipped) |
| No-show model on real data | AUC **0.88** on held-out bookings; group bookings cancel **61%** vs 15% for direct bookings |
| Clean-time model (simulated history, 2,560 tasks) | Mean error **5.5 min** vs 9.5 min for a simple average |
| Live room-ready forecast about 1 hour ahead | Mean error **18 min**; **73%** within 15 min (includes unforeseen faults) |
| Message tagger (24 messages, 5 languages) | Department **100%**, urgency **96%** correct |
| Simulation speed | Under 0.3 s per simulated day; the app responds instantly |
| Automated tests | All pass (`python -m pytest -q`); see [CHANGELOG](../../CHANGELOG.md) for the current count |

**Before vs after (average of 10 simulated days, same guests and faults; only the process differs):**

| KPI | Manual today | With RoomReady |
|---|---|---|
| Average check-in wait beyond promise | 12.5 min | **2.1 min** |
| Minutes until the whole bus group is roomed | 69 min | **26 min** |
| Guests roomed within 10 min of promise | 74% | **92%** |
| Departure rooms sellable by 14:00 (of 45) | 33 | **41** |
| Checkout-to-sellable turnaround | 183 min | **135 min** |
| Out-of-order room-hours per day | 4.6 | **2.4** |
| Guest requests closed within SLA | 50% | **78%** |
| Early check-in revenue per day | ₹0 | **₹1,600** |

These numbers come from a simulation with stated assumptions (`roomready/config.py`). They show that the
mechanism works. They are not a forecast for any real hotel. A pilot would replace the assumptions with
the hotel's own baseline measurements. Updated 20 Dec 2026 after the [stress test](../stress-test.md) fixed
an overbooking bug and stopped upgrades from taking rooms that later guests booked, and again after early
check-in stopped selling rooms that a tour group needs.

## Consequences

**Easier:**
- Swapping the PMS only needs a new adapter class. The demo switches between OPERA, eZee and IDS Next styles live.
- The board and the operational KPIs are rebuilt from the event log (see [ADR-0002](0002-event-log-source-of-truth.md)), so the same log feeds the screens and an audit trail.
- The scope is narrow and the code is readable, so each group member can explain their module in the viva.

**Harder:**
- There is no real-time multi-user sync. The app shows one simulated day and is not a live system.
- Housekeepers in a real hotel need a mobile, one-tap (or voice) interface. Streamlit is a desktop demo.
- Operations data is simulated. The results depend on the assumptions in `config.py`.

**To revisit at pilot stage:**
- Move the event log to a managed store, and the adapters to the vendor's real API (OHIP for OPERA Cloud).
- Split the rules engine and the models into services, and give housekeepers a mobile PWA.
- Retrain the clean-time and no-show models on the hotel's own history.
- Check the DPDP Act 2023 position on guest messages. We'd also need staff consent on tracking, so
  the system doesn't read as surveillance.

## Where Microsoft fits (for the Ignite mapping slide)

Each module has a natural Microsoft home. Examples are an Azure-hosted event store, Microsoft Fabric or
Power BI for the KPIs, Azure AI Foundry for the tagger and forecast models (including running them
on-premises), and Power Apps for the housekeeper app.

**Action:** Before naming any *Ignite 2026* announcement on a slide, check it against Microsoft's official
Ignite 2026 Book of News. The idea brief's list (HorizonDB, Microsoft IQ, Agent 365, Foundry Local on Azure
Local and others) has not been verified here.

## Action items

1. [x] Lock the idea and scope (RoomReady, group-arrival crunch, Bodh Gaya)
2. [x] Build the prototype, with tests and a run script for Windows and Mac
3. [ ] Call 2 or 3 Bodh Gaya hotels for real baseline numbers (clean time, check-in waits, group share) and update `config.py`
4. [ ] Verify the Ignite 2026 announcements against the Book of News, then write the mapping slide
5. [ ] Write the sector, data-intensity and digital-journey slides (steps 1 to 3 of the brief)
6. [ ] Rehearse the 3-minute demo script (see README) and record a backup video

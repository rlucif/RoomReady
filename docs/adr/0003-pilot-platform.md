# ADR-0003: Platform for a one-hotel pilot

**Status:** Proposed (for the roadmap slide; not built)
**Date:** 19 Dec 2026
**Deciders:** DTET project group
**Diagram:** [pilot architecture](../diagrams/roomready_architecture_pilot.png)

## Context

The prototype runs on one laptop with simulated data. A pilot would run in one 100 to 150 room Bodh Gaya
hotel for about 6 months. It would be used by about 25 staff, including housekeepers on basic Android
phones. The internet connection is unreliable, the IT budget is thin, and the PMS must not be disturbed.
The load is about 420 events a day ([review, section 2](../system-design-review.md#2-load-estimate)).

## Decision

Keep the prototype's layers and give each one a small managed service:

| Layer | Pilot choice | Why |
|---|---|---|
| PMS integration | Vendor API (Oracle OHIP for OPERA Cloud; eZee / IDS Next APIs), one adapter each, on Azure Functions | Pay per call, no servers, same adapter code |
| Event store | Azure SQL table (same schema as the prototype) | The load is tiny; SQL is familiar and cheap |
| Queue | Azure Service Bus (duplicate detection, dead-letter queue) | Retries and dead letters built in (findings R3, R4) |
| Rules | Azure Functions subscribed to the queue | Same Python rules |
| Models | Azure Machine Learning, retrained weekly on the hotel's own log | Replaces simulated training data |
| Housekeeper app | Offline-first PWA: one tap, Hindi voice notes | Works through network drops (finding R7) |
| Guest messages | WhatsApp Business API | Guests already use WhatsApp |
| Manager KPIs | Power BI on the events table | Fits the brief's Microsoft angle |

## Options considered

### Option A: Streaming platform (Azure Event Hubs + stream analytics)

| Dimension | Assessment |
|---|---|
| Complexity | High |
| Cost | Higher fixed cost |
| Scalability | Millions of events a second, far beyond need |
| Team familiarity | Low |

This was rejected for a pilot: it is sized for about 10,000 times the load. Reconsider it for a 500+ hotel chain.

### Option B: Small managed services around an SQL event table (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Low, mostly pay-per-use |
| Scalability | Comfortably 100 hotels (about 42,000 events a day) |
| Team familiarity | Medium to high |

### Option C: On-premises server in the hotel

| Dimension | Assessment |
|---|---|
| Complexity | Medium |
| Cost | Hardware plus someone to maintain it |
| Scalability | One property |
| Team familiarity | Medium |

**Pros:** It works without internet. **Cons:** Nobody on site can maintain it. This was rejected; the
offline-first app covers the outage risk instead.

## Consequences

- Moving from prototype to pilot changes the adapters (real APIs) and storage (SQLite → Azure SQL), not the design.
- Offline sync means events can arrive late. The replay already sorts by event time, and the
  idempotency key makes re-sends safe.
- **Before any Microsoft product appears on a slide as an "Ignite 2026" item, check it against the
  official Book of News.** The table above uses established services only.
- The privacy work (DPDP notice, retention, role-based access) must be done before go-live
  ([review, section 6](../system-design-review.md#6-security-and-privacy)).

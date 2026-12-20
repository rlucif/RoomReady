# ADR-0002: The event log is the source of truth for RoomReady state

**Status:** Accepted
**Date:** 19 Dec 2026
**Deciders:** DTET project group
**Related:** [system design review](../system-design-review.md) findings R1 to R4

## Context

RoomReady combines facts from several places. The PMS reports checkouts and check-ins, housekeepers
report cleaning, technicians report fixes, and guests send messages. The design review found that the
prototype *wrote* these facts to an event log but drew the screens from the simulator's internal records.
That made the log a copy rather than the record. It also found that the log had no protection against
duplicate deliveries, and that one browser tab could wipe another tab's data.

## Decision

1. **Every fact is an event** in one append-only log. Nothing updates a room's status directly.
2. **Screens are projections.** `projections.board(events, t)` replays the log to get each room's
   status at minute *t*. `projections.kpis(events)` computes turnaround, rooms sellable by 14:00,
   out-of-order hours and SLA compliance.
3. **Streams.** The log is split by stream: one hotel and one business day (`v2/day7/OPERA` in the prototype).
4. **Idempotency.** Each event has a key: the source system's id when there is one, otherwise a hash of
   its content. `UNIQUE(stream, event_key)` makes a re-delivery a no-op.
5. **Dead letters.** A message an adapter can't parse becomes an `INGEST_ERROR` event that keeps the raw payload.
6. **Start-of-day snapshot.** `ROOM_SNAPSHOT` events carry each room's status from the PMS night audit,
   so a replay needs no other input.

## Options considered

### Option A: Mutable room table (status column updated in place)

| Dimension | Assessment |
|---|---|
| Complexity | Low |
| Cost | ₹0 |
| Scalability | Fine |
| Team familiarity | High |

**Pros:** It's the simplest thing that works, and it's familiar from spreadsheets.
**Cons:** It keeps no history. "How long was 304 dirty?" or "what did the desk know at 10:30?" can't be
answered. Before-vs-after KPIs need a separate log anyway. Concurrent updates overwrite each other.

### Option B: Event log + projections (chosen)

| Dimension | Assessment |
|---|---|
| Complexity | Medium: replay logic and event design |
| Cost | ₹0 (SQLite) |
| Scalability | Fine: about 420 events per hotel-day, replay about 1 ms |
| Team familiarity | Medium: an idea from the SOA / microservices session |

**Pros:** It gives a full audit trail, time travel (the clock slider), and KPIs from the same data as the
screens. Duplicate-safe ingestion is natural. New screens need no new data collection.
**Cons:** Event types must be designed and documented. A replay bug shows wrong state, which a test now guards against.

### Option C: Both (log for KPIs, table for screens)

This was rejected. Two copies drift apart, which is exactly what the review found.

## Consequences

- The clock slider is now real time travel over the log, not over simulator records.
- Live demo actions (a guest message, a blocked room, a malformed PMS message) show up on the board
  immediately, because they are just more events.
- **Adding an event type** means adding it to `integration.EVENT_TYPES`, to `projections.TRANSITIONS`
  if it changes a room's status, and to [data-dictionary.md](../data-dictionary.md). `tests/test_docs.py` fails if the docs are missed.
- **Prototype shortcut still open:** the ready-time forecast and the rules engine read the simulator's records.
  In the pilot they subscribe to the log ([modules.md](../modules.md#prototype-shortcuts)).

## Action items

1. [x] `projections.py` with a board and KPIs; a test proves equality with the simulator
2. [x] Stream, idempotency key, WAL, write lock, schema version
3. [x] `safe_ingest` dead-letter path
4. [ ] Pilot: move the forecast and the rules onto the log

# Data dictionary

Schema version: **2** (stored on every row as `schema_version`; matches `integration.SCHEMA_VERSION`)

This is the contract between the adapters, the event log and everything that reads it.
`tests/test_docs.py` fails if an event type, adapter or SLA target in the code is missing here.

## Canonical event

| Field | Type | Meaning |
|---|---|---|
| `minute` | int | Event time, in minutes after midnight on the business day (`600` = 10:00) |
| `type` | text | One of the event types below |
| `room` | int or null | Room number (`304`); null for events not about a room |
| `source` | text | Who produced it: `pms:opera`, `pms:ezee`, `pms:idsnext`, `housekeeping`, `maintenance`, `guest`, `guest-chat`, `staff`, `roomready`, `adapter:<name>` |
| `payload` | JSON | Type-specific details (below) |
| `event_id` | text or null | Source system's id if it has one; otherwise a content hash is used as the key |

## Storage: `data/event_log.sqlite`, table `events`

| Column | Notes |
|---|---|
| `id` | Insert order; breaks ties between events in the same minute |
| `stream` | Partition: one hotel-day. Prototype format `v2/day<seed>/<PMS>` |
| `event_key` | Idempotency key. `UNIQUE(stream, event_key)`: a re-delivered event is ignored |
| `minute`, `type`, `room`, `source`, `payload` | As above |
| `recorded_at` | Wall-clock time the event was stored. Minus the event time, this is the adapter lag |
| `schema_version` | Version of this dictionary the row was written with |

Index: `(stream, minute)`. Journal mode: WAL. Delete the file to start fresh; it is rebuilt on the next run.

## Event types

| Type | Produced by | Payload | Board effect |
|---|---|---|---|
| `ROOM_SNAPSHOT` | PMS night audit (start of day) | `status`, `type`, `floor` | Sets the starting status: Occupied, Due out or Ready |
| `CHECKED_OUT` | PMS (via adapter) | `group`, `guest` | → Dirty |
| `HK_ASSIGNED` | RoomReady rules (manual mode: WhatsApp) | `hk` (housekeeper name) | → Cleaning |
| `CLEAN_DONE` | Housekeeper tap | `hk` | → Clean, not released |
| `FAULT_REPORTED` | Housekeeper tap | `fault` | → Out of order |
| `FAULT_FIXED` | Technician tap | `fault` | → Clean, not released |
| `ROOM_READY` | One-tap inspection (manual mode: supervisor) | `inspected_by` | → Ready (the desk can sell it) |
| `CHECKED_IN` | PMS (via adapter) | `guest` | → Arrived |
| `EARLY_CHECKIN_OFFER` | RoomReady | `guest`, `ready_by`, `fee` | none |
| `REQUEST_CREATED` | Guest message after tagging | `req_id`, `text`, `dept`, `urgency`, `lang` | none |
| `REQUEST_CLOSED` | Staff tap | `req_id`, `text` | none |
| `REQUEST_ESCALATED` | RoomReady SLA timer | `req_id`, `text`, `to` | none |
| `ROOM_BLOCKED` | RoomReady, when a maintenance message names a room about to be sold | `reason` | → Out of order |
| `INGEST_ERROR` | Adapter could not parse a PMS message (dead letter) | `error`, `raw` (first 500 characters) | none |

### Board states

`Occupied` → `Due out` → `Dirty` → `Cleaning` → (`Out of order` →) `Clean, not released` → `Ready` → `Arrived`

"Clean, not released" is the gap the project is about. In the manual process a room can sit there for
an hour, waiting for the supervisor's round and a WhatsApp message. With RoomReady it lasts the 5-minute
one-tap inspection.

## SLA targets (`config.SLA_MIN`)

| Urgency | Target | Examples |
|---|---|---|
| High | 20 min | heater broken in winter, leak, smoke, locked out |
| Medium | 45 min | no hot water, room cleaning, extra bed, food order |
| Low | 120 min | towels, taxi booking, late checkout question |

## KPI definitions

| KPI | Definition | Source |
|---|---|---|
| Check-in wait beyond promise | Room handed over minus the promised time. The promise is the bus ETA for groups, the ETA for paid early check-in, otherwise max(ETA, 14:00) | Simulator |
| Group fully roomed | Last room of the group handed over minus the bus ETA | Simulator |
| Turnaround | `ROOM_READY` minus `CHECKED_OUT`, averaged over departure rooms | **Event log** (`projections.kpis`) |
| Rooms sellable by 14:00 | Departure rooms with `ROOM_READY` at or before 14:00 | **Event log** |
| Out-of-order room-hours | Sum of `FAULT_FIXED` minus `FAULT_REPORTED` | **Event log** |
| Requests in SLA | `REQUEST_CLOSED` minus `REQUEST_CREATED` within target. The simulator uses the true urgency; the log uses the tagged urgency | Both |
| Early check-in revenue | Accepted offers × ₹500 | Simulator |
| Forecast error 1 hour ahead | abs(predicted − actual ready time) for forecasts made 45 to 75 min before the room was ready | `simulation.prediction_accuracy` |

## PMS adapters (native formats are illustrations, not vendor schemas)

| Adapter | Native shape | Example |
|---|---|---|
| OPERA (illustrative) | Reservation update with status text | `{"eventName": "UPDATE_RESERVATION", "reservation": {"reservationStatus": "CHECKED OUT", "roomId": "304"}, "eventTime": "...T10:05:00+05:30"}` |
| eZee (illustrative) | Flat webhook with an action code (2 = check-in, 3 = check-out) | `{"Action": 3, "RoomNo": 304, "Time": "10:05"}` |
| IDS Next (illustrative) | One CSV line per transaction | `{"line": "CO,304,10:05,Mr Lee"}` |

## Real dataset: `data/hotel_bookings.csv.gz`

This is the Hotel Booking Demand dataset (Antonio, Almeida & Nunes, 2019, *Data in Brief*, CC BY 4.0).
It holds 119,388 bookings from two Portuguese hotels, 2015-17, trimmed to these columns:
`hotel, is_canceled, lead_time, arrival_date_year, arrival_date_month, arrival_date_day_of_month,
stays_in_weekend_nights, stays_in_week_nights, adults, children, market_segment, distribution_channel,
is_repeated_guest, previous_cancellations, booking_changes, deposit_type, customer_type,
days_in_waiting_list, total_of_special_requests, adr`.

The model uses `forecast.FEATURES`. `deposit_type` is deliberately left out because of a dataset quirk
("Non Refund" bookings cancel about 99% of the time).

## Review scan: `data/review_scan.csv` and `data/review_search_log.csv`

Real hotel reviews, scanned by hand on 20 Dec 2026 (see [review-scan.md](review-scan.md)).

`review_scan.csv`, one row per logged review: `hotel, site, month` (YYYY-MM, approximate), `stars`,
`complaint` (one of `evidence.COMPLAINTS`), `quote` (short, reviewer names left out),
`sample` (`Newest` = read unfiltered, `Search` = found by keyword).

`review_search_log.csv`, one row per hotel: `hotel, google_reviews`, results for each keyword
(`checkin_results, group_results, wait_results, ready_results, lobby_results`), `relevant_hits, note`.
Google showed at most 5 results per search without sign-in, so the counts are lower bounds.

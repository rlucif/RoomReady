"""Read models built only from the event log.

This is what makes the event log the single source of truth: the housekeeping
board and the operational KPIs in RoomReady mode are rebuilt by replaying
events, not read from the simulator's internal records. tests/test_roomready.py
checks that the replayed state matches the simulator minute by minute.
"""

from __future__ import annotations

from collections.abc import Iterable

from . import config as C
from .integration import Event

# How each event moves a room on the board
TRANSITIONS = {
    "CHECKED_OUT": "Dirty",
    "HK_ASSIGNED": "Cleaning",
    "CLEAN_DONE": "Clean, not released",
    "FAULT_REPORTED": "Out of order",
    "ROOM_BLOCKED": "Out of order",
    "FAULT_FIXED": "Clean, not released",
    "ROOM_READY": "Ready",
    "CHECKED_IN": "Arrived",
}


def board(events: Iterable[Event], t: int | None = None) -> dict[int, str]:
    """Room number -> status at minute t, by replaying the log in order."""
    status: dict[int, str] = {}
    for ev in events:
        if t is not None and ev.minute > t:
            break
        if ev.room is None:
            continue
        if ev.type == "ROOM_SNAPSHOT":
            status[ev.room] = ev.payload["status"]
        elif ev.type in TRANSITIONS:
            status[ev.room] = TRANSITIONS[ev.type]
    return status


def kpis(events: Iterable[Event]) -> dict:
    """Operational KPIs that need nothing but the log."""
    checkout, ready, fault_open = {}, {}, {}
    ooo_min = 0
    created, closed = {}, {}
    for ev in events:
        if ev.type == "CHECKED_OUT":
            checkout[ev.room] = ev.minute
        elif ev.type == "ROOM_READY" and ev.room in checkout:
            ready[ev.room] = ev.minute
        elif ev.type == "FAULT_REPORTED":
            fault_open[ev.room] = ev.minute
        elif ev.type == "FAULT_FIXED" and ev.room in fault_open:
            ooo_min += ev.minute - fault_open.pop(ev.room)
        elif ev.type == "REQUEST_CREATED" and "req_id" in ev.payload:
            created[ev.payload["req_id"]] = (ev.minute, ev.payload.get("urgency", "Medium"))
        elif ev.type == "REQUEST_CLOSED" and "req_id" in ev.payload:
            closed[ev.payload["req_id"]] = ev.minute
    turn = [ready[r] - checkout[r] for r in ready]
    in_sla = [rid for rid, (m, urg) in created.items()
              if rid in closed and closed[rid] - m <= C.SLA_MIN[urg]]
    return {
        "avg_turnaround_min": sum(turn) / len(turn) if turn else 0.0,
        "rooms_ready_by_1400": sum(1 for m in ready.values() if m <= C.STANDARD_CHECKIN),
        "ooo_room_hours": ooo_min / 60,
        # uses the urgency RoomReady assigned (the only urgency a live system knows)
        "pct_requests_in_sla_tagged": 100 * len(in_sla) / max(1, len(created)),
    }

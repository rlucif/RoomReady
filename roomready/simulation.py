"""Minute-by-minute simulation of the 06:00 to 20:00 hotel day, in two modes.

before  The manual process: checkouts and ready rooms are relayed by phone and
        WhatsApp, the supervisor inspects once an hour, housekeepers clean in
        room-number order, technicians work first come first served, and early
        check-in is given away free when a room happens to be free.
after   RoomReady: PMS events arrive instantly through the adapter, housekeepers
        are told which room to clean next (the one the next arrival needs),
        inspection is a one-tap check, guest messages are tagged and routed with
        SLA timers, groups are allocated by the assignment model, and early
        arrivals are offered paid early check-in when a room is predicted ready.

Both modes replay the same day (same checkouts, same hidden clean times, same
faults), so the difference in KPIs comes only from the process.
"""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import config as C
from .allocation import Candidate, allocate_group
from .integration import ADAPTERS, Event, ingest_pms_event
from .ready_model import ReadyModel, true_clean_minutes
from .scenario import Arrival, GuestMessage, Scenario
from .tagger import TagResult, tag_rules

SIM_END = C.DAY_END + 240


@dataclass
class RoomRecord:
    room: int
    floor: int
    room_type: str
    departure: bool
    checkout: int | None = None
    expected_checkout: int | None = None
    nights: int = 1
    group: str | None = None
    full_linen: bool = False
    fault: str | None = None
    fault_fix: int = 0
    noise: float = 1.0
    hk_known: int | None = None
    clean_start: int | None = None
    clean_end: int | None = None
    hk_id: str | None = None
    fault_found: int | None = None
    fault_reported: int | None = None
    fix_start: int | None = None
    fix_end: int | None = None
    inspected: int | None = None
    ready_known: int | None = None       # when the front desk can sell the room
    assigned_to: str | None = None
    assigned_at: int | None = None
    predicted_at_checkout: float | None = None


@dataclass
class ArrivalRecord:
    arrival: Arrival
    promise: int
    early_offer: bool = False
    early_accepted: bool = False
    offer_ready_at: float | None = None
    room: int | None = None
    assigned_at: int | None = None

    @property
    def wait(self) -> float:
        end = self.assigned_at if self.assigned_at is not None else SIM_END
        return max(0, end - self.promise)


@dataclass
class RequestRecord:
    msg: GuestMessage
    tag: TagResult
    created: int
    assigned: int | None = None
    closed: int | None = None
    lost: bool = False
    escalated: int | None = None

    @property
    def sla(self) -> int:
        return C.SLA_MIN[self.msg.true_urgency]

    @property
    def within_sla(self) -> bool:
        return self.closed is not None and self.closed - self.created <= self.sla


@dataclass
class SimResult:
    mode: str
    scenario: Scenario
    rooms: dict[int, RoomRecord]
    arrivals: list[ArrivalRecord]
    requests: list[RequestRecord]
    events: list[Event] = field(default_factory=list)
    native_samples: list[tuple[dict, Event]] = field(default_factory=list)
    kpis: dict = field(default_factory=dict)
    pred_log: list[tuple[int, int, float]] = field(default_factory=list)   # (minute, room, predicted ready)


@dataclass
class _HK:
    hk: C.Housekeeper
    floor: int
    free_at: int
    room: int | None = None


@dataclass
class _Job:
    kind: str          # "fault" or "request"
    ref: int           # room number or request index
    available: int
    priority: int
    work: int


# ---- Prediction ------------------------------------------------------------------

def predict_ready_times(res_rooms: dict[int, RoomRecord], t: int, model: ReadyModel,
                        mode: str = "after", priority: list[int] | None = None) -> dict[int, float]:
    """Predict when each not-yet-ready departure room will be sellable, using only facts known at t."""
    pred: dict[int, float] = {}
    hk_free = {h.hk_id: max(t, h.shift_start) for h in C.HOUSEKEEPERS}
    hk_speed = {h.hk_id: h.speed for h in C.HOUSEKEEPERS}
    queue = []
    for r in res_rooms.values():
        if not r.departure:
            continue
        if r.ready_known is not None and r.ready_known <= t:
            continue
        if r.clean_end is not None and r.clean_end <= t:
            if r.fault_found is not None and (r.fix_end is None or r.fix_end > t):
                start = r.fix_start if (r.fix_start is not None and r.fix_start <= t) else max(t, r.fault_found + 5)
                pred[r.room] = max(t + 5, start + C.FAULT_FIX_MEAN) + C.INSPECT_MIN
            else:
                pred[r.room] = max(t + 1, (r.fix_end or r.clean_end) + C.INSPECT_MIN)
            continue
        if r.clean_start is not None and r.clean_start <= t:
            d = model.predict(r.room_type, r.nights, bool(r.group), r.full_linen, hk_speed[r.hk_id], r.clean_start)
            end = max(t + 2, r.clean_start + d)
            hk_free[r.hk_id] = max(hk_free[r.hk_id], end)
            pred[r.room] = end + C.INSPECT_MIN
            continue
        avail = r.checkout if (r.checkout is not None and r.checkout <= t) else max(t, r.expected_checkout or t)
        queue.append((avail, r))
    if priority:
        order = {room: i for i, room in enumerate(priority)}
        queue.sort(key=lambda x: (order.get(x[1].room, 999), x[0], x[1].room))
    else:
        queue.sort(key=lambda x: (x[0], x[1].room))
    for avail, r in queue:
        hk_id = min(hk_free, key=lambda h: max(hk_free[h], avail))
        start = max(hk_free[hk_id], avail)
        d = model.predict(r.room_type, r.nights, bool(r.group), r.full_linen, hk_speed[hk_id], int(start))
        hk_free[hk_id] = start + d + 1.5
        pred[r.room] = start + d + C.INSPECT_MIN
    return pred


# ---- Simulation --------------------------------------------------------------------

def _uniform(rng, rng_pair):
    return rng.randint(*rng_pair)


def run(scn: Scenario, model: ReadyModel, mode: str = "after", adapter_name: str | None = None) -> SimResult:
    assert mode in ("before", "after")
    after = mode == "after"
    rng = random.Random(scn.seed * 1000 + (1 if after else 2))
    adapter = ADAPTERS[adapter_name or next(iter(ADAPTERS))]

    rooms: dict[int, RoomRecord] = {}
    for room in scn.rooms:
        rooms[room.number] = RoomRecord(room.number, room.floor, room.room_type, False)
    for n in scn.vacant_ready:
        rooms[n].ready_known = C.DAY_START - 60
        rooms[n].inspected = C.DAY_START - 60
    for d in scn.departures:
        r = rooms[d.room]
        r.departure = True
        r.checkout, r.expected_checkout, r.nights = d.checkout, d.expected_checkout, d.nights
        r.group, r.full_linen, r.fault, r.fault_fix, r.noise = d.group, d.full_linen, d.fault, d.fault_fix, d.noise

    arrivals = [ArrivalRecord(a, a.eta if a.group else max(a.eta, C.STANDARD_CHECKIN)) for a in scn.arrivals]
    requests: list[RequestRecord] = []
    hks = [_HK(h, h.home_floor, h.shift_start) for h in C.HOUSEKEEPERS]
    tech_free = [C.DAY_START] * C.TECHNICIANS
    jobs: list[_Job] = []
    events: list[Event] = []
    native_samples: list[tuple[dict, Event]] = []
    group_floors: dict[str, list[int]] = {}
    pending_inspect: list[tuple[int, int]] = []    # (room, ready-for-inspection minute) in before mode
    pred_log: list[tuple[int, int, float]] = []

    msgs = {m.minute: [] for m in scn.messages}
    for m in scn.messages:
        msgs[m.minute].append(m)

    def mark_clean_done(r: RoomRecord, m: int):
        if after:
            r.inspected = m + C.INSPECT_MIN
            r.ready_known = r.inspected
            events.append(Event(r.ready_known, "ROOM_READY", r.room, "roomready", {"inspected_by": "one-tap"}))
        else:
            pending_inspect.append((r.room, m))

    def demand_priority(m: int) -> list[int]:
        """Order dirty rooms by how soon an arriving guest needs that room type (after mode)."""
        unassigned = [a for a in arrivals if a.room is None and a.arrival.eta <= m + 8 * 60]
        unassigned.sort(key=lambda a: (a.promise if not a.arrival.group else a.arrival.eta, a.arrival.arrival_id))
        supply = [r for r in rooms.values() if r.assigned_to is None and (
            (r.ready_known is not None) or (r.clean_start is not None))]
        supply_types = sorted((C.TYPE_RANK[r.room_type] for r in supply))
        uncovered = []
        for a in unassigned:
            need = C.TYPE_RANK[a.arrival.room_type]
            fit = next((i for i, s in enumerate(supply_types) if s >= need), None)
            if fit is None:
                uncovered.append(need)
            else:
                supply_types.pop(fit)
        dirty = [r for r in rooms.values() if r.departure and r.clean_start is None
                 and r.hk_known is not None and r.hk_known <= m]
        order = []
        for need in uncovered:
            cands = [r for r in dirty if r not in order and C.TYPE_RANK[r.room_type] >= need]
            if cands:
                cands.sort(key=lambda r: (C.TYPE_RANK[r.room_type] - need, r.checkout, r.room))
                order.append(cands[0])
        rest = sorted((r for r in dirty if r not in order), key=lambda r: (r.checkout, r.room))
        return [r.room for r in order + rest]

    def pick_room_for_hk(h: _HK, m: int) -> RoomRecord | None:
        dirty = [r for r in rooms.values() if r.departure and r.clean_start is None
                 and r.hk_known is not None and r.hk_known <= m]
        if not dirty:
            return None
        if after:
            prio = demand_priority(m)
            top = prio[:2]          # among the two most urgent, prefer the housekeeper's own floor
            cands = [rooms[n] for n in top]
            same = [r for r in cands if r.floor == h.floor]
            return same[0] if same else cands[0]
        # before: own floor in room-number order, else nearest floor
        dirty.sort(key=lambda r: (abs(r.floor - h.floor), r.room))
        return dirty[0]

    def sellable(m: int) -> list[RoomRecord]:
        return [r for r in rooms.values() if r.assigned_to is None and r.ready_known is not None and r.ready_known <= m]

    def assign(a: ArrivalRecord, r: RoomRecord, m: int):
        a.room, a.assigned_at = r.room, m
        r.assigned_to, r.assigned_at = a.arrival.arrival_id, m
        ev = Event(m, "CHECKED_IN", r.room, "pms", {"guest": a.arrival.guest})
        native, canon = ingest_pms_event(ev, adapter)
        events.append(canon)

    # Start-of-day snapshot from the PMS (as after the night audit): every room's status
    for r in rooms.values():
        status = "Due out" if r.departure else ("Ready" if r.ready_known is not None else "Occupied")
        events.append(Event(C.DAY_START, "ROOM_SNAPSHOT", r.room, "pms",
                            {"status": status, "type": r.room_type, "floor": r.floor}))

    for m in range(C.DAY_START, SIM_END + 1):
        # 0. every 15 minutes, log the live ready-time forecast (after mode) for accuracy checks
        if after and m % 15 == 0 and m <= C.DAY_END:
            for room_no, p in predict_ready_times(rooms, m, model, priority=demand_priority(m)).items():
                pred_log.append((m, room_no, p))

        # 1. checkouts
        for r in rooms.values():
            if r.departure and r.checkout == m:
                r.hk_known = m if after else m + _uniform(rng, C.MANUAL_CHECKOUT_RELAY)
                if after:
                    pr = predict_ready_times(rooms, m, model, priority=demand_priority(m))
                    r.predicted_at_checkout = pr.get(r.room)
                ev = Event(m, "CHECKED_OUT", r.room, "pms", {"group": r.group or ""})
                native, canon = ingest_pms_event(ev, adapter)
                events.append(canon)
                if len(native_samples) < 6:
                    native_samples.append((native, canon))

        # 2. cleaning finishes
        for h in hks:
            if h.room is not None and h.free_at == m:
                r = rooms[h.room]
                r.clean_end = m
                events.append(Event(m, "CLEAN_DONE", r.room, "housekeeping", {"hk": h.hk.name}))
                if r.fault:
                    r.fault_found = m
                    r.fault_reported = m if after else m + _uniform(rng, C.MANUAL_FAULT_RELAY)
                    prio = 0 if after else 9
                    jobs.append(_Job("fault", r.room, r.fault_reported, prio, r.fault_fix))
                    events.append(Event(r.fault_reported, "FAULT_REPORTED", r.room, "housekeeping",
                                        {"fault": r.fault}))
                else:
                    mark_clean_done(r, m)
                h.room = None

        # 3. supervisor inspection round (before mode only)
        if not after and m % C.MANUAL_INSPECTION_ROUND == 0 and m >= 8 * 60:
            for room_no, _ in list(pending_inspect):
                r = rooms[room_no]
                r.inspected = m
                r.ready_known = m + _uniform(rng, C.MANUAL_READY_RELAY)
            pending_inspect.clear()

        # 4. guest messages
        for msg in msgs.get(m, []):
            tg = tag_rules(msg.text)
            rr = RequestRecord(msg, tg, m)
            idx = len(requests)
            requests.append(rr)
            events.append(Event(m, "REQUEST_CREATED", msg.room, "guest", {
                "req_id": msg.msg_id, "text": msg.text, "dept": tg.department, "urgency": tg.urgency,
                "lang": tg.language}))
            if after:
                rr.assigned = m + 2
                if tg.department == "Maintenance":
                    jobs.append(_Job("request", idx, rr.assigned, {"High": 0, "Medium": 2, "Low": 3}[tg.urgency], msg.work_min))
                else:
                    rr.closed = rr.assigned + msg.work_min
            else:
                rr.assigned = m + _uniform(rng, C.MANUAL_REQUEST_ACK)
                if rng.random() < C.MANUAL_REQUEST_LOST_RATE:
                    rr.lost = True
                    rr.assigned += C.MANUAL_REQUEST_LOST_PENALTY
                if msg.true_dept == "Maintenance":
                    jobs.append(_Job("request", idx, rr.assigned, 9, msg.work_min))
                else:
                    rr.closed = rr.assigned + msg.work_min

        # 5. technicians
        for i in range(len(tech_free)):
            if tech_free[i] > m:
                continue
            ready_jobs = [j for j in jobs if j.available <= m]
            if not ready_jobs:
                break
            job = min(ready_jobs, key=lambda j: (j.priority, j.available))
            jobs.remove(job)
            tech_free[i] = m + job.work
            if job.kind == "fault":
                r = rooms[job.ref]
                r.fix_start, r.fix_end = m, m + job.work
            else:
                rr = requests[job.ref]
                rr.closed = m + job.work
        for r in rooms.values():
            if r.fix_end == m:
                events.append(Event(m, "FAULT_FIXED", r.room, "maintenance", {"fault": r.fault}))
                mark_clean_done(r, m)

        # 6. housekeeper dispatch
        for h in hks:
            if h.room is None and h.free_at <= m and m >= h.hk.shift_start:
                r = pick_room_for_hk(h, m)
                if r is None:
                    continue
                d = true_clean_minutes(r.room_type, r.nights, bool(r.group), r.full_linen, h.hk.speed, m, r.noise)
                d += C.FLOOR_CHANGE_MIN if r.floor != h.floor else 0
                r.clean_start, r.hk_id = m, h.hk.hk_id
                h.room, h.floor, h.free_at = r.room, r.floor, m + max(8, int(round(d)))
                events.append(Event(m, "HK_ASSIGNED", r.room, "roomready" if after else "whatsapp",
                                    {"hk": h.hk.name}))

        # 7. early check-in offers (after mode): two hours before an early FIT arrival
        if after:
            for a in arrivals:
                ar = a.arrival
                if ar.group or ar.eta >= C.STANDARD_CHECKIN or a.early_offer:
                    continue
                if m == max(C.DAY_START, ar.eta - 120):
                    pr = predict_ready_times(rooms, m, model, priority=demand_priority(m))
                    claimed = {x.room for x in arrivals if x.early_accepted}
                    options = [t for n, t in pr.items() if C.TYPE_RANK[rooms[n].room_type] >= C.TYPE_RANK[ar.room_type]
                               and n not in claimed]
                    options += [ar.eta - 1 for r in sellable(m) if C.TYPE_RANK[r.room_type] >= C.TYPE_RANK[ar.room_type]]
                    best = min(options) if options else None
                    if best is not None and best <= ar.eta + 15:
                        a.early_offer, a.offer_ready_at = True, best
                        events.append(Event(m, "EARLY_CHECKIN_OFFER", None, "roomready", {
                            "guest": ar.guest, "ready_by": C.fmt_time(max(best, ar.eta)), "fee": C.EARLY_CHECKIN_FEE}))
                        if rng.random() < C.EARLY_CHECKIN_ACCEPT:
                            a.early_accepted = True
                            a.promise = ar.eta

        # 8. front desk assigns rooms to guests who are here
        waiting = [a for a in arrivals if a.room is None and a.arrival.eta <= m]
        if waiting:
            waiting.sort(key=lambda a: (a.arrival.eta, a.arrival.arrival_id))
            free = sellable(m)
            if after:
                done_groups = set()
                for a in waiting:
                    g = a.arrival.group
                    if g and g not in done_groups and g not in group_floors:
                        done_groups.add(g)
                        members = [x for x in waiting if x.arrival.group == g]
                        cands = [Candidate(r.room, r.floor, r.room_type, m) for r in free]
                        plan = allocate_group([x.arrival.room_type for x in members], cands, m)
                        floors = []
                        for x, slot in zip(members, plan):
                            if slot.room is not None:
                                assign(x, rooms[slot.room], m)
                                floors.append(slot.floor)
                        group_floors[g] = floors or [1]
                        free = sellable(m)
            for a in waiting:
                if a.room is not None or not free:
                    continue
                need = C.TYPE_RANK[a.arrival.room_type]
                cands = [r for r in free if C.TYPE_RANK[r.room_type] >= need]
                if not cands:
                    continue
                if after and a.arrival.group:
                    fl = group_floors.get(a.arrival.group, [1])
                    target = max(set(fl), key=fl.count)
                    cands.sort(key=lambda r: (C.TYPE_RANK[r.room_type] - need, abs(r.floor - target), r.room))
                elif after:
                    cands.sort(key=lambda r: (C.TYPE_RANK[r.room_type] - need, r.room))
                else:
                    cands.sort(key=lambda r: (r.room_type != a.arrival.room_type, r.room))
                r = cands[0]
                assign(a, r, m)
                free.remove(r)

    # escalations (after mode: SLA timer fires if the request is still open)
    for rr in requests:
        limit = rr.created + C.SLA_MIN[rr.tag.urgency]
        if after and (rr.closed is None or rr.closed > limit):
            rr.escalated = limit
            events.append(Event(limit, "REQUEST_ESCALATED", rr.msg.room, "roomready",
                                {"req_id": rr.msg.msg_id, "text": rr.msg.text, "to": "Duty manager"}))
        if rr.closed is not None:
            events.append(Event(rr.closed, "REQUEST_CLOSED", rr.msg.room, "staff",
                                {"req_id": rr.msg.msg_id, "text": rr.msg.text}))
    if not after:   # manual process: the release time is only known after the run
        for r in rooms.values():
            if r.departure and r.ready_known is not None:
                events.append(Event(r.ready_known, "ROOM_READY", r.room, "supervisor", {}))
    events.sort(key=lambda e: e.minute)     # stable: same-minute events keep the order they happened in

    res = SimResult(mode, scn, rooms, arrivals, requests, events, native_samples, pred_log=pred_log)
    res.kpis = compute_kpis(res)
    return res


# ---- KPIs -------------------------------------------------------------------------------

def compute_kpis(res: SimResult) -> dict:
    deps = [r for r in res.rooms.values() if r.departure]
    waits = [a.wait for a in res.arrivals]
    grp = {}
    for g in res.scenario.groups:
        members = [a for a in res.arrivals if a.arrival.group == g.name]
        last = max((a.assigned_at or SIM_END) for a in members)
        floors = {res.rooms[a.room].floor for a in members if a.room}
        grp[g.name] = {"fully_roomed_after_eta": last - g.eta, "floors_used": len(floors),
                       "avg_wait": sum(a.wait for a in members) / len(members)}
    turn = [r.ready_known - r.checkout for r in deps if r.ready_known]
    ooo = sum(((r.fix_end or SIM_END) - r.fault_found) for r in deps if r.fault_found) / 60
    early = [a for a in res.arrivals if a.early_accepted]
    return {
        "avg_wait_min": sum(waits) / len(waits),
        "fit_avg_wait_min": _mean([a.wait for a in res.arrivals if not a.arrival.group]),
        "group_avg_wait_min": _mean([a.wait for a in res.arrivals if a.arrival.group]),
        "pct_roomed_within_10": 100 * sum(w <= 10 for w in waits) / len(waits),
        "rooms_ready_by_1400": sum(1 for r in deps if r.ready_known and r.ready_known <= C.STANDARD_CHECKIN),
        "departures": len(deps),
        "avg_turnaround_min": _mean(turn),
        "ooo_room_hours": ooo,
        "pct_requests_in_sla": 100 * sum(rr.within_sla for rr in res.requests) / max(1, len(res.requests)),
        "lost_requests": sum(rr.lost for rr in res.requests),
        "early_checkins_sold": len(early),
        "early_checkin_revenue": len(early) * C.EARLY_CHECKIN_FEE,
        "groups": grp,
    }


def _mean(xs):
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def prediction_accuracy(res: SimResult) -> dict:
    """How close the live forecast was to the actual ready time, by how far ahead it was made.

    The forecast is refreshed every 15 minutes. 'At checkout' is the first
    forecast for a room (often hours ahead); '~1 hour ahead' is what the front
    desk uses to promise a room to an arriving guest or bus.
    """
    actual = {r.room: r.ready_known for r in res.rooms.values() if r.departure and r.ready_known}
    at_checkout = [abs(r.predicted_at_checkout - r.ready_known) for r in res.rooms.values()
                   if r.departure and r.predicted_at_checkout is not None and r.ready_known is not None]
    hour = [abs(p - actual[room]) for t, room, p in res.pred_log
            if room in actual and 45 <= actual[room] - t <= 75]
    return {
        "mae_at_checkout": _mean(at_checkout),
        "mae_1h_ahead": _mean(hour),
        "pct_1h_within_15": 100 * sum(e <= 15 for e in hour) / max(1, len(hour)),
        "n_rooms": len(at_checkout),
        "n_1h": len(hour),
    }


# ---- Board status -------------------------------------------------------------------------

STATUS_ORDER = ["Occupied", "Due out", "Dirty", "Cleaning", "Out of order", "Clean, not released", "Ready", "Arrived"]
STATUS_COLORS = {
    "Occupied": "#b0b7c3", "Due out": "#c9b6f2", "Dirty": "#ef6f6c", "Cleaning": "#f7a541",
    "Out of order": "#5d4037", "Clean, not released": "#f4dc5b", "Ready": "#4caf6e", "Arrived": "#4a90d9",
}


def room_status(r: RoomRecord, t: int) -> str:
    """Actual status of a room at minute t."""
    if not r.departure:
        if r.ready_known is not None:            # vacant and clean at the start of the day
            return "Arrived" if (r.assigned_at is not None and r.assigned_at <= t) else "Ready"
        return "Occupied"
    if t < r.checkout:
        return "Due out"
    if r.assigned_at is not None and r.assigned_at <= t:
        return "Arrived"
    if r.ready_known is not None and r.ready_known <= t:
        return "Ready"
    if r.clean_start is None or t < r.clean_start:
        return "Dirty"
    if t < r.clean_end:
        return "Cleaning"
    if r.fault_found is not None and (r.fix_end is None or t < r.fix_end):
        return "Out of order"
    return "Clean, not released"


def sellable_at(res: SimResult, t: int) -> list[RoomRecord]:
    return [r for r in res.rooms.values() if room_status(r, t) == "Ready"]


def forecast_at(res: SimResult, t: int) -> dict[int, float]:
    """The live ready-time forecast RoomReady showed at time t (nearest 15-minute refresh)."""
    tick = (t // 15) * 15
    return {room: p for m, room, p in res.pred_log if m == tick}

"""Stress test: many simulated days, extreme settings and bad PMS input. Usage: python scripts/stress_test.py [days]"""

from __future__ import annotations

import random
import sys
import time
from contextlib import contextmanager
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roomready import config as C, integration, projections, ready_model, scenario, simulation  # noqa: E402
from roomready.simulation import room_status  # noqa: E402


@contextmanager
def patched(**kw):
    old = {k: getattr(C, k) for k in kw}
    try:
        for k, v in kw.items():
            setattr(C, k, v)
        yield
    finally:
        for k, v in old.items():
            setattr(C, k, v)


def check(res) -> list[str]:
    """Rules every simulated day must keep."""
    bad, rooms, given = [], res.rooms, set()
    for a in res.arrivals:
        if a.room is None:
            bad.append(f"{a.arrival.arrival_id} never got a room")
            continue
        r = rooms[a.room]
        if a.room in given:
            bad.append(f"room {a.room} given twice")
        given.add(a.room)
        if C.TYPE_RANK[r.room_type] < C.TYPE_RANK[a.arrival.room_type]:
            bad.append(f"{a.arrival.arrival_id} downgraded")
        if r.ready_known is None or r.ready_known > a.assigned_at or a.assigned_at < a.arrival.eta:
            bad.append(f"{a.arrival.arrival_id} roomed too early")
    for r in rooms.values():
        if r.departure and r.ready_known is not None and (r.clean_end is None or r.ready_known < r.clean_end):
            bad.append(f"{r.room} ready before cleaned")
        if r.fault and r.ready_known is not None and (r.fix_end is None or r.ready_known < r.fix_end):
            bad.append(f"{r.room} ready before fixed")
    jobs: dict[str, list] = {}
    for r in rooms.values():
        if r.clean_start is not None:
            jobs.setdefault(r.hk_id, []).append((r.clean_start, r.clean_end or 10**9))
    for js in jobs.values():
        js.sort()
        bad += ["a housekeeper cleaned two rooms at once" for (_, e1), (s2, _) in zip(js, js[1:]) if s2 < e1]
    if res.mode == "after":
        lk, k = projections.kpis(res.events), res.kpis
        if lk["rooms_ready_by_1400"] != k["rooms_ready_by_1400"]:
            bad.append("KPIs rebuilt from the log differ from the simulator")
        for t in range(C.DAY_START, C.DAY_END + 1, 120):
            board = projections.board([e for e in res.events if e.minute <= t], t)
            if any(board.get(n) != room_status(r, t) for n, r in rooms.items()):
                bad.append(f"board from the log differs at {C.fmt_time(t)}")
    return bad


def sweep(model, days: int) -> None:
    t0, wins, viol, waits = time.time(), 0, [], []
    for s in range(1, days + 1):
        scn = scenario.generate_day(s)
        b, a = simulation.run(scn, model, "before"), simulation.run(scn, model, "after")
        viol += [(s, m.mode, v) for m in (b, a) for v in check(m)]
        wins += a.kpis["avg_wait_min"] < b.kpis["avg_wait_min"]
        waits.append((b.kpis["avg_wait_min"], a.kpis["avg_wait_min"]))
    print(f"{days} days x 2 modes in {time.time() - t0:.0f} s: RoomReady cuts the wait on {wins} days; "
          f"worst day {max(w[0] for w in waits):.1f} -> {max(w[1] for w in waits):.1f} min; rule breaks {len(viol)}")
    for v in viol[:5]:
        print("   ", v)


def extremes(model) -> None:
    def hk(n, start=7 * 60):
        return [C.Housekeeper(f"HK{i + 1}", f"H{i + 1}", start, 1.0, 1 + i % 4) for i in range(n)]
    cases = {
        "2 housekeepers": dict(HOUSEKEEPERS=hk(2)), "12 housekeepers": dict(HOUSEKEEPERS=hk(12)),
        "no housekeepers": dict(HOUSEKEEPERS=[]), "shifts start 13:00": dict(HOUSEKEEPERS=hk(5, 13 * 60)),
        "cleaning x3": dict(BASE_CLEAN={k: v * 3 for k, v in C.BASE_CLEAN.items()}),
        "60% faults": dict(FAULT_RATE=0.6), "no technicians": dict(TECHNICIANS=0),
        "every request lost": dict(MANUAL_REQUEST_LOST_RATE=1.0), "60-room hotel": dict(FLOORS=[1, 2]),
        "no suites (20 rooms a floor)": dict(ROOMS_PER_FLOOR=20),
    }
    print("Extreme settings, 10 days each (a guest left without a room is expected when capacity runs out):")
    for name, kw in cases.items():
        try:
            with patched(**kw):
                rs = [simulation.run(scenario.generate_day(s), model, m) for s in range(1, 11) for m in ("before", "after")]
            wb = sum(r.kpis["avg_wait_min"] for r in rs if r.mode == "before") / 10
            wa = sum(r.kpis["avg_wait_min"] for r in rs if r.mode == "after") / 10
            broke = sum(1 for r in rs for v in check(r) if "never got a room" not in v)
            print(f"   {name:30s} wait {wb:6.1f} -> {wa:6.1f} min, rule breaks {broke}")
        except Exception as exc:  # noqa: BLE001
            print(f"   {name:30s} CRASH {type(exc).__name__}: {exc}")


def bad_input() -> None:
    rng, crashes, accepted = random.Random(0), 0, 0
    junk = [None, 0, -5, "", "25:99", "12:30", "abc,1,2", "CO,101,09:30,Ana", "😀", 10**30, b"x", {1, 2}]
    keys = ["Action", "RoomNo", "Time", "line", "reservation", "eventTime"]
    for ad in integration.ADAPTERS.values():
        for _ in range(2000):
            native = {k: rng.choice(junk) for k in rng.sample(keys, rng.randint(0, 4))}
            try:
                ev = integration.safe_ingest(native, ad, 600)
                accepted += ev.type != "INGEST_ERROR"
            except Exception:  # noqa: BLE001
                crashes += 1
    print(f"6,000 random PMS messages: {crashes} crashes; {accepted} were well-formed and accepted, the rest became INGEST_ERROR")


if __name__ == "__main__":
    model = ready_model.train()
    sweep(model, int(sys.argv[1]) if len(sys.argv) > 1 else 200)
    extremes(model)
    bad_input()

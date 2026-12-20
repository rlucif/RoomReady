"""Regression tests for the code review findings (docs/code-review.md)."""

import sqlite3
import threading
from contextlib import closing
from pathlib import Path

from roomready import allocation, integration, ready_model, scenario, simulation, tagger

ROOT = Path(__file__).resolve().parent.parent


def _ready_by_eta(res, t, use_forecast, group):
    needs = [a.arrival.room_type for a in res.arrivals if a.arrival.group == group.name]
    plan = allocation.allocate_group(needs, simulation.planner_candidates(res, t, use_forecast), group.eta)
    return sum(s.room is not None and s.late_min <= 0 for s in plan)


def test_cr1_bus_planner_uses_the_process_being_shown():
    m = ready_model.train()
    scn = scenario.generate_day(7)
    before, after = simulation.run(scn, m, "before"), simulation.run(scn, m, "after")
    g = scn.groups[0]
    released_manual = [n for n, r in before.rooms.items() if simulation.room_status(r, 600) == "Ready"]
    cands = simulation.planner_candidates(before, 600, use_forecast=False)
    assert sorted(c.room for c in cands) == sorted(released_manual)
    assert _ready_by_eta(before, 600, False, g) < _ready_by_eta(after, 600, True, g)


def test_cr2_shared_log_survives_concurrent_sessions(tmp_path):
    log = integration.EventLog(tmp_path / "log.sqlite", "s")
    errors = []

    def worker(i):
        try:
            mine = log.for_stream(f"s{i % 3}")
            for k in range(40):
                mine.append(integration.Event(400 + k, "CHECKED_OUT", 100 + i, "pms", {"k": k}))
                mine.events()
                mine.count()
        except Exception as exc:  # noqa: BLE001
            errors.append(exc)

    threads = [threading.Thread(target=worker, args=(i,)) for i in range(8)]
    [t.start() for t in threads]
    [t.join() for t in threads]
    log.close()
    assert not errors


def test_cr3_fee_is_never_hard_coded_in_the_app():
    assert "₹500" not in (ROOT / "app.py").read_text(encoding="utf-8")


def test_cr5_old_log_is_kept_not_dropped(tmp_path):
    path = tmp_path / "old.sqlite"
    con = sqlite3.connect(path)
    con.execute("CREATE TABLE events (id INTEGER PRIMARY KEY, minute INTEGER, type TEXT)")
    con.execute("INSERT INTO events (minute, type) VALUES (400, 'CHECKED_OUT')")
    con.commit()
    con.close()
    integration.EventLog(path, "s").close()
    with closing(sqlite3.connect(path)) as con:
        tables = [r[0] for r in con.execute("SELECT name FROM sqlite_master WHERE type='table'")]
    assert any(t.startswith("events_old_") for t in tables) and "events" in tables


def test_cr7_room_numbers_are_not_confused_with_quantities():
    assert tagger.extract_room("Heater broken in 304, very cold") == 304
    assert tagger.extract_room("Room 207 mein geyser kaam nahi kar raha") == 207
    assert tagger.extract_room("We have waited 120 minutes for the room") is None
    assert tagger.extract_room("Breakfast for 120 people at 6 am") is None
    assert tagger.extract_room("Taxi at 10:20 please") is None

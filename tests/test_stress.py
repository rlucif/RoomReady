"""Regression tests for the stress-test findings (docs/stress-test.md)."""

import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roomready import config as C, integration, ready_model, scenario, simulation, tagger  # noqa: E402

MODEL = ready_model.train()


def _supply_meets_bookings(scn):
    rooms = {r.number: r for r in scn.rooms}
    free = [rooms[n].room_type for n in scn.vacant_ready] + [rooms[d.room].room_type for d in scn.departures]
    for lv in range(1, len(C.ROOM_TYPES)):
        if sum(C.TYPE_RANK[a.room_type] >= lv for a in scn.arrivals) > sum(C.TYPE_RANK[t] >= lv for t in free):
            return False
    return True


def test_st1_no_day_books_more_rooms_of_a_type_than_it_has():
    assert all(_supply_meets_bookings(scenario.generate_day(s)) for s in range(1, 201))


@pytest.mark.parametrize("seed", [16, 116, 2, 42])
def test_st2_every_guest_gets_a_room_and_upgrades_do_not_strand_bookings(seed):
    scn = scenario.generate_day(seed)
    for mode in ("before", "after"):
        res = simulation.run(scn, MODEL, mode)
        assert all(a.room is not None for a in res.arrivals), mode
        for a in res.arrivals:
            assert C.TYPE_RANK[res.rooms[a.room].room_type] >= C.TYPE_RANK[a.arrival.room_type]


def test_st3_early_checkin_promises_are_kept():
    sold = missed = 0
    for s in range(1, 31):
        res = simulation.run(scenario.generate_day(s), MODEL, "after")
        offers = [a.offer_room for a in res.arrivals if a.early_accepted]
        assert len(offers) == len(set(offers)), "two guests promised the same room"
        sold += len(offers)
        missed += sum(a.wait > 15 for a in res.arrivals if a.early_accepted)
    assert sold > 50 and missed / sold < 0.03


@pytest.mark.parametrize("text, room", [("AC not working in room 101.", 101), ("in 215.", 215),
                                        ("room 304, please", 304), ("wait 120 minutes", None), ("costs 101.5", None)])
def test_st4_room_number_at_end_of_sentence(text, room):
    assert tagger.extract_room(text) == room


@pytest.mark.parametrize("native", [{"x": b"bytes"}, {"x": {1, 2}}, None, [1, 2], "text"])
def test_st5_safe_ingest_never_raises(native):
    for ad in integration.ADAPTERS.values():
        assert integration.safe_ingest(native, ad, 600).type == "INGEST_ERROR"


@pytest.mark.parametrize("native", [
    {"line": "CO,101,25:10,x"}, {"line": "CO,999999,09:00,x"}, {"Action": 3, "RoomNo": -1, "Time": "10:00"},
    {"Action": 3, "RoomNo": 101, "Time": "23:99"}, {"Action": 3, "RoomNo": 131, "Time": "10:00"}])
def test_st6_adapters_reject_impossible_times_and_rooms(native):
    ad = integration.ADAPTERS["IDS Next (illustrative)" if "line" in native else "eZee (illustrative)"]
    assert integration.safe_ingest(native, ad, 600).type == "INGEST_ERROR"


def test_st7_odd_configs_fail_clearly(monkeypatch):
    monkeypatch.setattr(C, "HOUSEKEEPERS", [])
    simulation.run(scenario.generate_day(1), MODEL, "after")  # no crash; rooms just never get cleaned
    monkeypatch.setattr(C, "FLOORS", [1])
    with pytest.raises(ValueError, match="at least 60 rooms"):
        scenario.generate_day(1)


def test_st8_event_log_closes_its_database(tmp_path):
    with integration.EventLog(tmp_path / "log.sqlite") as log:
        log.append(integration.Event(400, "X", 101))
    with pytest.raises(Exception, match="closed"):
        log.count()


@pytest.mark.parametrize("staff", [0, 1])
def test_st9_no_early_checkin_sale_takes_a_room_a_group_needs(monkeypatch, staff):
    hk = [C.Housekeeper(f"HK{i + 1}", f"H{i + 1}", 7 * 60, 1.0, 1 + i % 4) for i in range(staff)]
    monkeypatch.setattr(C, "HOUSEKEEPERS", hk)
    wait = {"before": 0.0, "after": 0.0}
    for s in range(1, 11):
        scn = scenario.generate_day(s)
        for mode in wait:
            wait[mode] += simulation.run(scn, MODEL, mode).kpis["avg_wait_min"]
    assert wait["after"] <= wait["before"]


def test_st10_sensitivity_chart_labels_fit():
    import re
    svg = (Path(__file__).resolve().parent.parent / "docs" / "diagrams" / "sensitivity.svg").read_text(encoding="utf-8")
    width = int(re.search(r'width="(\d+)"', svg).group(1))
    starts = [float(x) for x in re.findall(r'<text x="([\d.]+)"[^>]*text-anchor="start"', svg)]
    assert max(starts) < width - 40

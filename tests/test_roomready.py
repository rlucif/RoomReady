"""Tests for the RoomReady prototype. Run with:  python -m pytest -q"""

import sys
from collections import Counter
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roomready import allocation, config as C, forecast, integration, projections, ready_model, scenario, simulation, tagger  # noqa: E402


@pytest.fixture(scope="module")
def model():
    return ready_model.train()


@pytest.fixture(scope="module")
def day(model):
    scn = scenario.generate_day(7)
    return scn, simulation.run(scn, model, "before"), simulation.run(scn, model, "after")


# ---- Tagger ---------------------------------------------------------------------------

def test_tagger_department_accuracy_on_message_bank():
    bank = scenario.MESSAGE_BANK
    correct = sum(tagger.tag_rules(text).department == dept for text, dept, _, _ in bank)
    assert correct / len(bank) >= 0.9


@pytest.mark.parametrize("text,lang", [
    ("ฮีตเตอร์เสีย หนาวมาก", "Thai"),
    ("गीज़र काम नहीं कर रहा", "Hindi"),
    ("Máy sưởi bị hỏng", "Vietnamese"),
    ("Heater kaam nahi kar raha hai", "Hinglish"),
    ("Please send towels", "English"),
])
def test_language_detection(text, lang):
    assert tagger.detect_language(text) == lang


def test_room_extraction_and_urgency():
    r = tagger.tag_rules("Heater not working in room 304, very cold, please jaldi")
    assert r.room == 304 and r.department == "Maintenance" and r.urgency == "High"
    assert tagger.tag_rules("Need veg breakfast for 20 people at 6 am").room is None


def test_tagger_falls_back_to_rules_when_llm_unreachable(monkeypatch):
    monkeypatch.setenv("ROOMREADY_LLM_MODEL", "nonexistent")
    monkeypatch.setenv("OLLAMA_HOST", "http://127.0.0.1:9")
    assert tagger.tag("Please send 2 extra towels").method == "rules"


# ---- Integration layer -------------------------------------------------------------------

@pytest.mark.parametrize("name", list(integration.ADAPTERS))
def test_adapters_round_trip(name):
    ad = integration.ADAPTERS[name]
    for typ in ("CHECKED_OUT", "CHECKED_IN"):
        ev = integration.Event(10 * 60 + 7, typ, 304, "pms", {"guest": "Mr Lee"})
        native, canon = integration.ingest_pms_event(ev, ad)
        assert (canon.minute, canon.type, canon.room) == (ev.minute, ev.type, ev.room)
        assert canon.payload["guest"] == "Mr Lee"


def test_event_log_query(tmp_path):
    log = integration.EventLog(tmp_path / "log.sqlite")
    log.extend([integration.Event(m, "X", 101) for m in (400, 500, 600)])
    assert log.count() == 3
    assert [e.minute for e in log.events(until=500)] == [400, 500]


def test_event_log_is_idempotent_and_streams_are_isolated(tmp_path):
    base = integration.EventLog(tmp_path / "log.sqlite", "day1")
    evs = [integration.Event(400, "CHECKED_OUT", 101), integration.Event(410, "HK_ASSIGNED", 101)]
    assert base.extend(evs) == 2
    assert base.extend(evs) == 0                      # a retried webhook is ignored
    other = base.for_stream("day2")
    other.append(integration.Event(400, "CHECKED_OUT", 202))
    other.clear()
    assert base.count() == 2 and other.count() == 0   # clearing one day never touches another


def test_malformed_pms_message_becomes_ingest_error():
    ad = next(iter(integration.ADAPTERS.values()))
    ev = integration.safe_ingest({"garbage": True}, ad, 600)
    assert ev.type == "INGEST_ERROR" and "raw" in ev.payload


def test_board_and_kpis_rebuilt_from_log_match_simulator(day):
    _, _, after = day
    log = integration.EventLog(":memory:", "check")
    log.extend(after.events)
    evs = log.events()
    for t in range(C.DAY_START, C.DAY_END + 1, 15):
        b = projections.board(evs, t)
        assert all(b[n] == simulation.room_status(r, t) for n, r in after.rooms.items())
    k = projections.kpis(evs)
    assert round(k["avg_turnaround_min"], 6) == round(after.kpis["avg_turnaround_min"], 6)
    assert k["rooms_ready_by_1400"] == after.kpis["rooms_ready_by_1400"]
    assert abs(k["ooo_room_hours"] - after.kpis["ooo_room_hours"]) < 1e-9


def test_every_emitted_event_type_is_known(day):
    for res in day[1:]:
        assert {e.type for e in res.events} <= integration.EVENT_TYPES


# ---- Allocation ----------------------------------------------------------------------------

def test_allocation_never_downgrades_and_prefers_on_time_rooms():
    cands = [
        allocation.Candidate(101, 1, "Standard", 600),
        allocation.Candidate(102, 1, "Standard", 700),
        allocation.Candidate(201, 2, "Deluxe", 600),
        allocation.Candidate(301, 3, "Standard", 600),
    ]
    plan = allocation.allocate_group(["Deluxe", "Standard"], cands, eta=630)
    assert plan[0].room == 201                          # only Deluxe available for the Deluxe slot
    assert plan[1].room in (101, 301) and plan[1].late_min == 0


def test_allocation_keeps_group_together():
    cands = [allocation.Candidate(100 * f + i, f, "Standard", 600) for f in (1, 2, 3) for i in range(1, 4)]
    plan = allocation.allocate_group(["Standard"] * 3, cands, eta=630, target_floor=2)
    assert {s.floor for s in plan} == {2}


# ---- Simulation ----------------------------------------------------------------------------

def test_simulation_is_deterministic(model):
    scn = scenario.generate_day(3)
    a = simulation.run(scn, model, "after").kpis
    b = simulation.run(scn, model, "after").kpis
    assert a == b


def test_every_guest_gets_one_room_and_only_when_ready(day):
    _, before, after = day
    for res in (before, after):
        rooms = [a.room for a in res.arrivals]
        assert None not in rooms
        assert max(Counter(rooms).values()) == 1
        for a in res.arrivals:
            r = res.rooms[a.room]
            assert r.ready_known <= a.assigned_at
            assert a.assigned_at >= a.arrival.eta
            assert C.TYPE_RANK[r.room_type] >= C.TYPE_RANK[a.arrival.room_type]


def test_roomready_beats_manual_over_several_days(model):
    for seed in range(1, 6):
        scn = scenario.generate_day(seed)
        b = simulation.run(scn, model, "before").kpis
        a = simulation.run(scn, model, "after").kpis
        assert a["avg_wait_min"] <= b["avg_wait_min"]
        assert a["avg_turnaround_min"] < b["avg_turnaround_min"]
        assert a["pct_requests_in_sla"] >= b["pct_requests_in_sla"]


def test_ready_model_beats_simple_average(model):
    assert model.mae < model.baseline_mae * 0.8


def test_forecast_one_hour_ahead_is_useful(day):
    acc = simulation.prediction_accuracy(day[2])
    assert acc["n_1h"] > 20 and acc["mae_1h_ahead"] < 25


# ---- Real-data forecast ----------------------------------------------------------------------

def test_cancellation_model_on_real_data():
    df = forecast.load()
    assert len(df) > 100_000
    cm = forecast.train(df)
    assert cm.auc > 0.8
    seg = forecast.segment_table(df).set_index("market_segment")
    assert seg.loc["Groups", "cancel_rate"] > seg.loc["Direct", "cancel_rate"]

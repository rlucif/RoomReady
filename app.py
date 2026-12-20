"""RoomReady: room-ready prediction and guest-request routing for pilgrim-town hotels."""

from __future__ import annotations

from html import escape
from pathlib import Path

import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from roomready import allocation, evidence, forecast, integration, projections, ready_model, scenario, simulation, tagger
from roomready import config as C
from roomready.config import fmt_time
from roomready.simulation import STATUS_COLORS, STATUS_ORDER, room_status

ROOT = Path(__file__).resolve().parent
LOG_PATH = ROOT / "data" / "event_log.sqlite"

st.set_page_config(page_title="RoomReady", page_icon="🛎️", layout="wide")

st.markdown("""
<style>
.block-container {padding-top: 1.6rem;}
.rr-grid {display:grid; grid-template-columns: 70px repeat(30, minmax(30px, 1fr)); gap:3px; align-items:stretch;}
.rr-floor {font-size:0.8rem; font-weight:600; display:flex; align-items:center;}
.rr-room {border-radius:5px; padding:3px 0; text-align:center; font-size:0.6rem; line-height:1.2; letter-spacing:-0.3px;
          white-space:nowrap; overflow:hidden;
          color:#111; min-height:38px; border:1px solid rgba(0,0,0,0.08);}
.rr-room b {font-size:0.72rem;}
.rr-legend span {display:inline-block; padding:2px 8px; margin:2px 4px 2px 0; border-radius:4px; font-size:0.78rem;}
.rr-card {border:1px solid rgba(128,128,128,0.35); border-radius:10px; padding:12px 16px; margin-bottom:8px;}
.rr-muted {color:#777; font-size:0.85rem;}
</style>
""", unsafe_allow_html=True)


@st.cache_resource(show_spinner="Training the room-ready model on 60 days of housekeeping logs...")
def get_ready_model():
    return ready_model.train()


@st.cache_resource(show_spinner="Training the arrival forecast on 1.19 lakh real bookings...")
def get_cancel_model():
    df = forecast.load()
    return df, forecast.train(df)


@st.cache_data
def get_reviews():
    return evidence.load(), evidence.search_log()


@st.cache_resource(max_entries=12, show_spinner="Simulating the hotel day...")
def get_day(seed: int, adapter: str):
    scn = scenario.generate_day(seed)
    m = get_ready_model()
    return scn, simulation.run(scn, m, "before", adapter), simulation.run(scn, m, "after", adapter)


@st.cache_data(show_spinner="Running 10 simulated days in both modes...")
def multi_day(seeds: tuple[int, ...]) -> pd.DataFrame:
    rows = []
    m = get_ready_model()
    for s in seeds:
        scn = scenario.generate_day(s)
        for mode in ("before", "after"):
            k = dict(simulation.run(scn, m, mode).kpis)
            k.pop("groups")
            k.update(seed=s, mode=mode)
            rows.append(k)
    return pd.DataFrame(rows)


@st.cache_resource
def get_log():
    LOG_PATH.parent.mkdir(exist_ok=True)
    return integration.EventLog(LOG_PATH)


TIMES = list(range(C.DAY_START, C.DAY_END + 1, 15))
if "clock" not in st.session_state:
    st.session_state.clock = 12 * 60
if "tickets" not in st.session_state:
    st.session_state.tickets = []


def _step(delta):
    st.session_state.clock = min(C.DAY_END, max(C.DAY_START, st.session_state.clock + delta))
    st.session_state.clock_label = fmt_time(st.session_state.clock)


def _from_slider():
    h, m = st.session_state.clock_label.split(":")
    st.session_state.clock = int(h) * 60 + int(m)


with st.sidebar:
    st.title("🛎️ RoomReady")
    st.caption("Room-ready prediction and guest-request routing for pilgrim-town hotels. "
               "Simulated 120-room hotel in Bodh Gaya, peak season.")
    seed = st.number_input("Simulated day #", 1, 50, 7, help="Each number is a different simulated day.")
    adapter_name = st.selectbox("Hotel booking system (PMS)", list(integration.ADAPTERS),
                                help="RoomReady sits on top of the existing PMS. Only the adapter changes.")
    view = st.radio("Process", ["With RoomReady", "Today (manual, WhatsApp)"], index=0)
    st.divider()
    st.markdown("**Clock**")
    c1, c2, c3 = st.columns(3)
    c1.button("◀ 15m", on_click=_step, args=(-15,), width="stretch")
    c2.button("Start", on_click=lambda: (st.session_state.update(clock=C.DAY_START, clock_label=fmt_time(C.DAY_START))),
              width="stretch")
    c3.button("15m ▶", on_click=_step, args=(15,), width="stretch")
    if "clock_label" not in st.session_state:
        st.session_state.clock_label = fmt_time(st.session_state.clock)
    st.select_slider("Time of day", options=[fmt_time(x) for x in TIMES], key="clock_label", on_change=_from_slider)
    st.divider()
    st.caption("All hotel data is simulated. The arrival forecast tab uses a real public dataset. "
               "Built for the DT&ET group project, IIM Bodh Gaya.")

t = st.session_state.clock
scn, res_before, res_after = get_day(int(seed), adapter_name)
after = view.startswith("With")
res = res_after if after else res_before

# One stream per day and PMS, so tabs don't overwrite each other.
stream = f"v{integration.SCHEMA_VERSION}/day{int(seed)}/{adapter_name.split()[0]}"
log = get_log().for_stream(stream)
if st.session_state.get("log_key") != stream:
    log.extend(res_after.events)  # idempotent
    st.session_state.log_key = stream
    st.session_state.tickets = []


if after:
    # RoomReady: board rebuilt from the event log
    statuses = projections.board(log.events(until=t), t)
else:
    # Manual: no log, use simulator state
    statuses = {n: room_status(r, t) for n, r in res.rooms.items()}
sellable = [n for n, s in statuses.items() if s == "Ready"]
hidden = [n for n, s in statuses.items() if s == "Clean, not released"]
waiting = [a for a in res.arrivals if a.arrival.eta <= t and (a.assigned_at is None or a.assigned_at > t)]
open_req = [rr for rr in res.requests if rr.created <= t and (rr.closed is None or rr.closed > t)]
next_group = next((g for g in scn.groups if g.eta > t), None)

st.markdown(f"### {fmt_time(t)} · {'With RoomReady' if after else 'Today: manual process'}")
k1, k2, k3, k4, k5 = st.columns(5)
k1.metric("Rooms the desk can sell", len(sellable))
k2.metric("Clean but desk doesn't know", len(hidden),
          help="Rooms that are actually clean but not yet released to the front desk "
               "(waiting for the supervisor's round or a WhatsApp message).")
k3.metric("Guests waiting for a room", len(waiting))
k4.metric("Open guest requests", len(open_req))
if next_group:
    fc = simulation.forecast_at(res_after, t)
    earlier = sum(1 for a in res.arrivals if a.room is not None and a.assigned_at > t
                  and a.arrival.group != next_group.name and a.assigned_at < next_group.eta)
    ready_by_eta = (len(sellable) + sum(1 for p in fc.values() if p <= next_group.eta) - earlier) if after else len(sellable)
    ready_by_eta = max(0, ready_by_eta)
    k5.metric(f"Next bus {fmt_time(next_group.eta)}", f"{min(ready_by_eta, 99)} / {next_group.rooms} rooms",
              help=f"{next_group.name}, {next_group.operator}. "
                   + ("Rooms ready now plus rooms predicted ready by the bus ETA." if after
                      else "Without prediction the desk only knows rooms already released."))
else:
    k5.metric("Next bus", "none today")

tabs = st.tabs(["🧹 Housekeeping board", "🛎️ Front desk & bus planner", "💬 Guest requests",
                "📊 Before vs after", "📈 Arrival forecast (real data)", "🔌 Integration & event log",
                "🗣️ Guest evidence (real reviews)", "ℹ️ About"])

with tabs[0]:
    fc = simulation.forecast_at(res_after, t) if after else {}
    legend = "".join(
        f"<span style='background:{STATUS_COLORS[s]};color:{'#fff' if s in ('Out of order',) else '#111'}'>{s}</span>"
        for s in STATUS_ORDER)
    st.markdown(f"<div class='rr-legend'>{legend}</div>", unsafe_allow_html=True)
    if after:
        st.caption("Under each room: S / D / Suite type, or for rooms being turned over, RoomReady's predicted "
                   "ready time (refreshed every 15 minutes). Hover a room for details.")
    else:
        st.caption("Manual process: the front desk only sees a room once the supervisor's hourly round "
                   "and a WhatsApp message release it. Yellow rooms are clean, but nobody can sell them yet.")
    html = ["<div class='rr-grid'>"]
    for f in reversed(C.FLOORS):
        html.append(f"<div class='rr-floor'>Floor {f}</div>")
        for p in range(1, C.ROOMS_PER_FLOOR + 1):
            n = f * 100 + p
            r = res.rooms[n]
            s = statuses[n]
            sub = r.room_type[0]
            if s in ("Dirty", "Cleaning", "Out of order", "Clean, not released", "Due out") and n in fc:
                sub = fmt_time(fc[n])
            elif s == "Cleaning" and r.hk_id:
                sub = next(h.name for h in C.HOUSEKEEPERS if h.hk_id == r.hk_id)[:4]
            fg = "#fff" if s == "Out of order" else "#111"
            tip = f"{n} {r.room_type}: {s}"
            if r.fault and s == "Out of order":
                tip += f" ({r.fault})"
            html.append(f"<div class='rr-room' title='{escape(tip, quote=True)}' style='background:{STATUS_COLORS[s]};color:{fg}'>"
                        f"<b>{n}</b><br>{sub}</div>")
    html.append("</div>")
    st.markdown("".join(html), unsafe_allow_html=True)

    st.write("")
    c1, c2 = st.columns([1.2, 1])
    with c1:
        counts = pd.Series(statuses).value_counts().reindex(STATUS_ORDER, fill_value=0)
        fig = go.Figure(go.Bar(x=counts.values, y=counts.index, orientation="h",
                               marker_color=[STATUS_COLORS[s] for s in counts.index], text=counts.values,
                               textposition="outside"))
        fig.update_layout(height=280, margin=dict(l=10, r=10, t=30, b=10), title="Rooms by status",
                          yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with c2:
        rows = []
        for h in C.HOUSEKEEPERS:
            done = [r for r in res.rooms.values() if r.hk_id == h.hk_id and r.clean_end is not None and r.clean_end <= t]
            cur = [r for r in res.rooms.values() if r.hk_id == h.hk_id and r.clean_start is not None
                   and r.clean_start <= t < r.clean_end]
            rows.append({"Housekeeper": h.name, "Shift from": fmt_time(h.shift_start),
                         "Now": f"Cleaning {cur[0].room}" if cur else ("Off shift" if t < h.shift_start else "Free"),
                         "Rooms done": len(done)})
        st.markdown("**Housekeepers**")
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

with tabs[1]:
    c1, c2 = st.columns([1.1, 1])
    with c1:
        st.markdown("**Today's arrivals**")
        rows = []
        for a in res.arrivals:
            ar = a.arrival
            if ar.eta > t:
                status = "Expected"
            elif a.assigned_at is not None and a.assigned_at <= t:
                status = f"Roomed in {a.room} at {fmt_time(a.assigned_at)}"
            else:
                status = f"Waiting {t - ar.eta} min"
            rows.append({"Guest": ar.guest, "ETA": fmt_time(ar.eta), "Room type": ar.room_type,
                         "Promised by": fmt_time(a.promise), "Status": status,
                         "Waited (min)": str(round(a.wait)) if a.assigned_at is not None and a.assigned_at <= t else "",
                         "Early check-in": (f"Sold ₹{C.EARLY_CHECKIN_FEE}" if a.early_accepted else "Offered" if a.early_offer else "")})
        df_arr = pd.DataFrame(rows)
        only_groups = st.toggle("Show group rooms", value=False)
        if not only_groups:
            df_arr = df_arr[~df_arr.Guest.str.contains("pilgrims")]
        st.dataframe(df_arr, hide_index=True, width="stretch", height=420)
    with c2:
        st.markdown("**Bus planner: which rooms go to the group?**")
        st.caption("Assignment model (Hungarian method, as in the Session 6 matching numericals): "
                   "minimise lateness, upgrades and floors used.")
        gnames = [g.name for g in scn.groups]
        default_g = next((i for i, g in enumerate(scn.groups) if g.eta > t), len(gnames) - 1)
        gname = st.selectbox("Group", gnames, index=default_g, key=f"grp_{t}")
        g = next(x for x in scn.groups if x.name == gname)
        eta_opts = [x for x in TIMES if x > t] or [C.DAY_END]
        eta_default = min(eta_opts, key=lambda x: abs(x - g.eta))
        eta_label = st.select_slider("Bus ETA (drag to test a late or early bus)", [fmt_time(x) for x in eta_opts],
                                     value=fmt_time(eta_default), key=f"eta_{gname}_{t}")
        eta = int(eta_label[:2]) * 60 + int(eta_label[3:])
        st.caption(f"Booked ETA {fmt_time(g.eta)} · operator {g.operator} · planning at {fmt_time(t)}")
        if g.eta <= t:
            done = [a for a in res.arrivals if a.arrival.group == g.name and a.assigned_at is not None and a.assigned_at <= t]
            st.info(f"This bus arrived at {fmt_time(g.eta)}. {len(done)} of {g.rooms} rooms handed over by {fmt_time(t)}. "
                    "The plan below shows what could still be allocated now.")
        needs = [a.arrival.room_type for a in res_after.arrivals if a.arrival.group == g.name]
        # CR1: rooms from the mode shown
        cands = simulation.planner_candidates(res, t, use_forecast=after)
        plan = allocation.allocate_group(needs, cands, eta)
        got = [s for s in plan if s.room is not None]
        on_time = [s for s in got if s.late_min <= 0]
        st.markdown(f"<div class='rr-card'><b>{len(on_time)} of {len(needs)}</b> rooms ready by "
                    f"{fmt_time(eta)}; floors used: {len({s.floor for s in got})}; "
                    f"last room ready ~{fmt_time(max((s.ready_at for s in got), default=eta))}</div>",
                    unsafe_allow_html=True)
        if not after:
            st.info("Manual process: no forecast, so the desk can only count rooms already released. "
                    "Switch to 'With RoomReady' in the sidebar to plan with predicted ready times.")
        pdf = pd.DataFrame([{"Slot": s.slot + 1, "Booked": s.need_type, "Room": s.room, "Floor": s.floor,
                             "Type": s.room_type,
                             "Ready ~": fmt_time(s.ready_at) if s.ready_at is not None else "-",
                             "Late (min)": round(s.late_min)} for s in plan])
        st.dataframe(pdf, hide_index=True, width="stretch", height=300)
        if after and any(s.late_min > 0 for s in got):
            st.warning("Some rooms will be late: offer the group breakfast or a temple visit first, "
                       "and message the tour leader the expected time.")

    if after:
        st.markdown("**Early check-in offers sent today**")
        offers = [{"Guest": a.arrival.guest, "ETA": fmt_time(a.arrival.eta),
                   "Room ready by (predicted)": fmt_time(max(a.offer_ready_at, a.arrival.eta)),
                   "Accepted": f"Yes, ₹{C.EARLY_CHECKIN_FEE}" if a.early_accepted else "No",
                   "Roomed at": fmt_time(a.assigned_at) if a.assigned_at else "-"}
                  for a in res_after.arrivals if a.early_offer]
        st.dataframe(pd.DataFrame(offers), hide_index=True, width="stretch")

with tabs[2]:
    c1, c2 = st.columns([1, 1.2])
    with c1:
        st.markdown("**Guest chat simulator**")
        samples = [
            "Heater not working in room 304, very cold, please jaldi",
            "ฮีตเตอร์เสีย ห้อง 212 หนาวมาก ช่วยด่วน",
            "Máy sưởi phòng 118 bị hỏng, giúp tôi gấp",
            "Room 207 mein geyser kaam nahi kar raha",
            "Please send 2 extra towels to 115",
            "Need pure veg breakfast for 20 people at 6 am",
            "Can we get a taxi to Mahabodhi Temple at 4 am?",
        ]
        pick = st.selectbox("Example messages", samples)
        text = st.text_area("Guest message (any language)", value=pick, height=80)
        if st.button("Send message", type="primary"):
            tg = tagger.tag(text)
            sla = C.SLA_MIN[tg.urgency]
            staff = {"Maintenance": "Technician (Ravi / Imran)", "Housekeeping": "Floor attendant",
                     "Front desk": "Front desk", "F&B": "Kitchen"}[tg.department]
            ticket = {"time": fmt_time(t), "room": tg.room, "text": text, "lang": tg.language,
                      "dept": tg.department, "urgency": tg.urgency, "sla": sla, "staff": staff,
                      "due": fmt_time(t + sla), "matched": ", ".join(tg.matched[:6]), "method": tg.method,
                      "conf": tg.confidence, "risk": None}
            req_id = f"LIVE{len(st.session_state.tickets) + 1:02d}-{fmt_time(t)}"
            log.append(integration.Event(t, "REQUEST_CREATED", tg.room, "guest-chat",
                                         {"req_id": req_id, "text": text, "dept": tg.department,
                                          "urgency": tg.urgency, "lang": tg.language}))
            if tg.room and tg.department == "Maintenance" and tg.room in res.rooms:
                r = res.rooms[tg.room]
                s = room_status(r, t)
                upcoming = next((a for a in res.arrivals if a.room == tg.room and (a.assigned_at or 0) > t), None)
                if s in ("Ready", "Clean, not released", "Cleaning", "Dirty") or upcoming:
                    alt = [n for n, x in res.rooms.items() if room_status(x, t) == "Ready" and n != tg.room
                           and x.room_type == r.room_type]
                    ticket["risk"] = (f"Room {tg.room} is now blocked for sale until fixed. "
                                      + (f"Suggested swap for the next guest: room {alt[0]} ({r.room_type}, ready)."
                                         if alt else "No same-type room ready: front desk alerted."))
                    log.append(integration.Event(t, "ROOM_BLOCKED", tg.room, "roomready", {"reason": text}))
            st.session_state.tickets.insert(0, ticket)
        for tk in st.session_state.tickets[:4]:
            colour = {"High": "#ef6f6c", "Medium": "#f7a541", "Low": "#4caf6e"}[tk["urgency"]]
            st.markdown(
                f"<div class='rr-card'><b>{escape(tk['dept'])}</b> · <span style='color:{colour}'><b>{escape(tk['urgency'])}</b></span>"
                f" · {escape(str(tk['lang']))} · room {escape(str(tk['room'] or '?'))}<br>"
                f"Assigned to {escape(tk['staff'])} · SLA {tk['sla']} min · due {tk['due']}"
                f"<div class='rr-muted'>Matched: {escape(tk['matched'] or '-')} · method: {escape(tk['method'])} · confidence {tk['conf']}</div>"
                + (f"<div style='margin-top:6px'>⚠️ {escape(tk['risk'])}</div>" if tk["risk"] else "") + "</div>",
                unsafe_allow_html=True)
    with c2:
        st.markdown(f"**Today's guest messages up to {fmt_time(t)}**")
        rows = []
        for rr in res.requests:
            if rr.created > t:
                continue
            if rr.closed is not None and rr.closed <= t:
                status = f"Closed in {rr.closed - rr.created} min" + (" ✓" if rr.within_sla else " (late)")
            elif after and rr.escalated is not None and rr.escalated <= t:
                status = "Escalated to duty manager"
            else:
                status = "Open" + (" (lost in WhatsApp)" if rr.lost else "")
            rows.append({"Time": fmt_time(rr.created), "Room": rr.msg.room, "Message": rr.msg.text,
                         "Language": rr.tag.language,
                         "Department": rr.tag.department if after else "(unsorted)",
                         "Urgency": rr.tag.urgency if after else "-", "Status": status})
        st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch", height=380)
        bank = scenario.MESSAGE_BANK
        tags = [tagger.tag_rules(x[0]) for x in bank]
        d_acc = 100 * sum(tg.department == x[1] for tg, x in zip(tags, bank)) / len(bank)
        u_acc = 100 * sum(tg.urgency == x[2] for tg, x in zip(tags, bank)) / len(bank)
        st.caption(f"Rule-based tagger on the {len(bank)} test messages: department correct {d_acc:.0f}%, "
                   f"urgency correct {u_acc:.0f}%. Messages in English, Hindi, Hinglish, Thai and Vietnamese.")

with tabs[3]:
    kb, ka = res_before.kpis, res_after.kpis
    metrics = [
        ("Average check-in wait beyond promise (min)", "avg_wait_min", "{:.1f}", False),
        ("Group rooms: average wait after bus arrives (min)", "group_avg_wait_min", "{:.1f}", False),
        ("Guests roomed within 10 min of promise (%)", "pct_roomed_within_10", "{:.0f}", True),
        ("Departure rooms sellable by 14:00", "rooms_ready_by_1400", "{:.0f}", True),
        ("Turnaround: checkout to sellable (min)", "avg_turnaround_min", "{:.0f}", False),
        ("Out-of-order room-hours", "ooo_room_hours", "{:.1f}", False),
        ("Guest requests closed within SLA (%)", "pct_requests_in_sla", "{:.0f}", True),
        ("Requests lost in chat", "lost_requests", "{:.0f}", False),
        ("Early check-in revenue (₹)", "early_checkin_revenue", "{:,.0f}", True),
    ]
    st.markdown(f"**Simulated day #{seed}: same checkouts, same faults, same guests; only the process differs**")
    rows = []
    for label, key, fmt, higher in metrics:
        b, a = kb[key], ka[key]
        better = (a > b) if higher else (a < b)
        rows.append({"KPI": label, "Today (manual)": fmt.format(b), "With RoomReady": fmt.format(a),
                     "Change": ("✓ better" if better else "✗ worse" if a != b else "same")})
    st.dataframe(pd.DataFrame(rows), hide_index=True, width="stretch")

    c1, c2 = st.columns(2)
    with c1:
        def sellable_curve(r_):
            xs = TIMES
            return [sum(1 for x in r_.rooms.values() if x.ready_known is not None and x.ready_known <= m) for m in xs]
        demand = [sum(1 for a in res_after.arrivals if a.promise <= m) for m in TIMES]
        fig = go.Figure()
        fig.add_scatter(x=[fmt_time(m) for m in TIMES], y=sellable_curve(res_before), name="Sellable rooms: manual",
                        line=dict(color="#ef6f6c", width=3))
        fig.add_scatter(x=[fmt_time(m) for m in TIMES], y=sellable_curve(res_after), name="Sellable rooms: RoomReady",
                        line=dict(color="#4caf6e", width=3))
        fig.add_scatter(x=[fmt_time(m) for m in TIMES], y=demand, name="Rooms promised to guests",
                        line=dict(color="#4a90d9", dash="dot", width=2))
        fig.update_layout(title="Rooms released to the front desk vs rooms promised", height=360,
                          margin=dict(l=10, r=10, t=40, b=10), legend=dict(orientation="h", y=-0.2))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
    with c2:
        gb, ga = kb["groups"], ka["groups"]
        gdf = pd.DataFrame([{"Group": n.split(" (")[0], "Process": p, "Minutes until whole group roomed": d[n]["fully_roomed_after_eta"]}
                            for n in gb for p, d in (("Manual", gb), ("RoomReady", ga))])
        fig = px.bar(gdf, x="Group", y="Minutes until whole group roomed", color="Process", barmode="group",
                     color_discrete_map={"Manual": "#ef6f6c", "RoomReady": "#4caf6e"},
                     title="Bus arrives: how long until the last room is handed over?")
        fig.update_layout(height=360, margin=dict(l=10, r=10, t=40, b=10))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})

    st.markdown("**Is it just a lucky day? Average over 10 simulated days**")
    md = multi_day(tuple(range(1, 11)))
    keys = [m[1] for m in metrics]
    agg = md.groupby("mode")[keys].mean().T
    agg.index = [m[0] for m in metrics]
    agg = agg[["before", "after"]].rename(columns={"before": "Today (manual)", "after": "With RoomReady"}).round(1)
    st.dataframe(agg, width="stretch")
    acc = simulation.prediction_accuracy(res_after)
    st.caption(f"Ready-time model: clean-time error {get_ready_model().mae:.1f} min vs {get_ready_model().baseline_mae:.1f} min "
               f"for a simple average. Live room-ready forecast ~1 hour ahead: average error {acc['mae_1h_ahead']:.0f} min, "
               f"{acc['pct_1h_within_15']:.0f}% within 15 min. All numbers come from simulated data with stated assumptions.")

with tabs[4]:
    df, cm = get_cancel_model()
    st.markdown("**Will tomorrow's bookings actually show up?**  Real public data: Hotel Booking Demand "
                "(Antonio, Almeida & Nunes, 2019), 1.19 lakh bookings from two hotels in Portugal.")
    c1, c2, c3 = st.columns(3)
    c1.metric("Bookings in dataset", f"{len(df):,}")
    c2.metric("Overall cancellation rate", f"{100 * cm.base_rate:.0f}%")
    c3.metric("Model quality (AUC, held-out)", f"{cm.auc:.2f}")
    c1, c2 = st.columns([1, 1.3])
    with c1:
        seg = forecast.segment_table(df)
        fig = px.bar(seg, x="cancel_rate", y="market_segment", orientation="h", text="cancel_rate",
                     title="Cancellation rate by booking segment (%)", labels={"cancel_rate": "Cancelled (%)", "market_segment": ""},
                     color=seg.market_segment.eq("Groups").map({True: "Groups", False: "Other"}),
                     color_discrete_map={"Groups": "#ef6f6c", "Other": "#9aa5b1"})
        fig.update_layout(height=340, showlegend=False, margin=dict(l=10, r=10, t=40, b=10),
                          yaxis=dict(autorange="reversed"))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.caption("Group blocks cancel far more often. For a pilgrim hotel that lives on tour groups, "
                   "planning housekeeping on 'booked' rooms over-staffs some days and under-staffs others.")
    with c2:
        day = forecast.tomorrow(cm, 60, seed=int(seed))
        exp_arr = float((1 - day.p_cancel).sum())
        risky = day[(day.market_segment == "Groups") & (day.p_cancel > 0.5)]
        st.markdown(f"<div class='rr-card'>Tomorrow: <b>{len(day)}</b> rooms booked → <b>{exp_arr:.0f}</b> expected to arrive. "
                    f"Housekeepers needed for arrivals: <b>{forecast.staffing(exp_arr):.1f}</b> "
                    f"(vs {forecast.staffing(len(day)):.1f} if we plan on bookings). "
                    f"<b>{len(risky)}</b> group bookings flagged: reconfirm with the tour operator 48 hours ahead.</div>",
                    unsafe_allow_html=True)
        show = day[["booking", "market_segment", "lead_time", "adults", "previous_cancellations", "p_cancel"]].copy()
        show["p_cancel"] = (100 * show.p_cancel).round(0)
        show = show.rename(columns={"booking": "Booking", "p_cancel": "Cancel risk %", "market_segment": "Segment",
                                    "lead_time": "Lead time (days)", "adults": "Adults",
                                    "previous_cancellations": "Past cancellations"})
        st.dataframe(show.sort_values("Cancel risk %", ascending=False), hide_index=True,
                     width="stretch", height=300)
    st.caption("Honest note: this is non-Indian data used to show the method. The deposit-type field is left out "
               "because of a known quirk in this dataset. A pilot would retrain on the hotel's own PMS history.")

with tabs[5]:
    st.markdown("**Architecture: a thin layer over the existing PMS (strangler pattern)**")
    st.image(str(ROOT / "docs" / "diagrams" / "roomready_architecture_prototype.png"), width="stretch")
    st.caption("Same diagram as ARCHITECTURE.md (generated by docs/diagrams/make_diagrams.py).")
    c1, c2 = st.columns(2)
    with c1:
        st.markdown(f"**Adapter in action: {adapter_name}**")
        st.caption("A raw PMS message (left) becomes one canonical RoomReady event (right). "
                   "Formats are simplified illustrations, not the vendor's real API schema.")
        if res_after.native_samples:
            i = st.slider("Sample message", 1, len(res_after.native_samples), 1)
            native, canon = res_after.native_samples[i - 1]
            a1, a2 = st.columns(2)
            a1.json(native)
            a2.json(integration.event_dict(canon))
    with c2:
        st.markdown(f"**Event log** · `{LOG_PATH.name}` · stream `{stream}` · {log.count()} events stored")
        types = sorted({e.type for e in res_after.events} | {"ROOM_BLOCKED"})
        chosen = st.multiselect("Event types", types, default=["CHECKED_OUT", "HK_ASSIGNED", "ROOM_READY",
                                                                 "FAULT_REPORTED", "REQUEST_ESCALATED", "ROOM_BLOCKED"])
        evs = log.events(until=t, types=set(chosen))
        edf = pd.DataFrame([{"Time": fmt_time(e.minute), "Event": e.type, "Room": e.room, "Source": e.source,
                             "Details": ", ".join(f"{k}: {v}" for k, v in e.payload.items() if v)} for e in evs[-200:][::-1]])
        st.dataframe(edf, hide_index=True, width="stretch", height=330)

    st.markdown("**Log health checks**")
    h1, h2, h3 = st.columns(3)
    with h1:
        lk = projections.kpis(log.events())
        sk = res_after.kpis
        same = (round(lk["avg_turnaround_min"], 1) == round(sk["avg_turnaround_min"], 1)
                and lk["rooms_ready_by_1400"] == sk["rooms_ready_by_1400"])
        st.markdown(f"<div class='rr-card'>{'✅' if same else '⚠️'} KPIs rebuilt from the log alone: turnaround "
                    f"{lk['avg_turnaround_min']:.0f} min, {lk['rooms_ready_by_1400']} rooms sellable by 14:00, "
                    f"{lk['pct_requests_in_sla_tagged']:.0f}% requests in SLA. "
                    f"{'Matches' if same else 'Does not match'} the simulator.</div>", unsafe_allow_html=True)
    with h2:
        if st.button("Replay all of today's events again"):
            added = log.extend(res_after.events)
            st.success(f"{len(res_after.events)} events re-sent, {added} stored: duplicates are ignored.")
        st.caption("Shows idempotency: a PMS that retries a webhook can't create a second checkout.")
    with h3:
        if st.button("Send a malformed PMS message"):
            bad = {"eventName": "UPDATE_RESERVATION", "reservation": {"reservationStatus": "NO SHOW??"}}
            ev = integration.safe_ingest(bad, integration.ADAPTERS[adapter_name], t)
            log.append(ev)
            st.warning(f"Stored as {ev.type}: {ev.payload.get('error', '')[:80]}. The app keeps running.")
        if st.button("Reset this day's log (clears live demo events)"):
            log.clear()
            log.extend(res_after.events)
            st.session_state.tickets = []
            st.rerun()

with tabs[6]:
    rv, slog = get_reviews()
    sm = evidence.summary(rv)
    st.markdown("**Do guests really meet rooms that are not ready?**  Real Google Maps, Tripadvisor and Trip.com "
                "reviews of Bodh Gaya hotels, searched by hand on 20 Dec 2026.")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("Hotels searched", len(slog))
    c2.metric("Google reviews at those hotels", f"{int(slog.google_reviews.sum()):,}")
    c3.metric("Check-in complaints found", f"{sm['search_checkin']} of {sm['search']}")
    c4.metric("Hotels with one or more", f"{sm['hotels_with_checkin']} of {len(slog)}")
    c1, c2 = st.columns([1, 1.3])
    with c1:
        bc = pd.DataFrame({"Complaint": list(sm["by_complaint"]), "Reviews": list(sm["by_complaint"].values())})
        fig = px.bar(bc, x="Reviews", y="Complaint", orientation="h", text="Reviews",
                     title="Check-in complaints by type", color_discrete_sequence=["#ef6f6c"])
        fig.update_layout(height=300, margin=dict(l=10, r=10, t=40, b=10), yaxis=dict(autorange="reversed", title=""))
        st.plotly_chart(fig, width="stretch", config={"displayModeBar": False})
        st.dataframe(pd.DataFrame({"Complaint": list(evidence.FEATURE), "RoomReady answer": list(evidence.FEATURE.values())}),
                     hide_index=True, width="stretch")
    with c2:
        pick = st.multiselect("Show complaints", evidence.COMPLAINTS, default=evidence.CHECKIN)
        show = rv[rv.complaint.isin(pick)].sort_values("month", ascending=False)
        st.dataframe(show.rename(columns={"hotel": "Hotel", "site": "Site", "month": "Month", "stars": "Stars",
                                          "complaint": "Complaint", "quote": "Quote", "sample": "Found by"}),
                     hide_index=True, width="stretch", height=380)
    st.caption(f"Honest note: reviews were found by keyword search (check-in, group, wait, ready, lobby), so these "
               f"are counts, not a rate. The newest {sm['newest']} Hyatt Place reviews, read unfiltered, had "
               f"{sm['newest_checkin']} check-in complaints. Google showed at most 5 results per search without "
               f"sign-in, so the counts are lower bounds. Data: data/review_scan.csv, data/review_search_log.csv.")

with tabs[7]:
    st.markdown(f"""
**Problem.** In Bodh Gaya's peak season, pilgrim groups check out early and new groups arrive by bus around
midday. Housekeeping, maintenance and the front desk coordinate by phone and WhatsApp, so clean rooms sit
unsold, faulty rooms are found late, and a bus of 20 rooms waits in the lobby. Real reviews show it happens:
{sm['search_checkin']} check-in complaints at {sm['hotels_with_checkin']} Bodh Gaya hotels (*Guest evidence* tab).

**What RoomReady does.** It reads events from the hotel's existing booking system through an adapter, keeps
one shared event log, tells housekeepers which room to clean next, predicts when each room will be ready,
plans group room allocation, tags guest messages in five languages and routes them with time limits, and
offers paid early check-in when a room is predicted ready.

**AI vs plain automation.** AI: clean-time prediction, message tagging, arrival (no-show) forecast.
Rules: syncing status, assignment, SLA timers, escalation. Most of the value comes from clean data flow and
automation; AI adds prediction and language on top.

**Demo script (3 minutes).** Press *Start*, step to 10:30: the Thai bus arrives. Compare *Today (manual)* and
*With RoomReady* on the board (yellow rooms are clean but unsellable). Open the bus planner. Send
"Heater not working in room 304" in the chat. End on *Before vs after*.

**Honest limits.** Hotel data is simulated with stated assumptions (see `roomready/config.py`). No real PMS
access, so adapters use illustrative formats. The arrival forecast uses real but non-Indian data.
""")

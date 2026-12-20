"""Re-run seeds 1-10 under kinder/harsher assumptions. Usage: python scripts/sensitivity.py"""

from __future__ import annotations

import copy
import dataclasses
import math
import sys
from contextlib import contextmanager
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

import pandas as pd  # noqa: E402

from roomready import config as C, ready_model, scenario, simulation  # noqa: E402

SEEDS = range(1, 11)


def _scale_pair(pair, f):
    return (max(1, round(pair[0] * f)), max(1, round(pair[1] * f)))


def manual(f_relay: float, lost: float, round_min: int) -> dict:
    """Manual-process settings; f_relay scales hand-off delays."""
    return {
        "MANUAL_CHECKOUT_RELAY": _scale_pair(C.MANUAL_CHECKOUT_RELAY, f_relay),
        "MANUAL_READY_RELAY": _scale_pair(C.MANUAL_READY_RELAY, f_relay),
        "MANUAL_FAULT_RELAY": _scale_pair(C.MANUAL_FAULT_RELAY, f_relay),
        "MANUAL_REQUEST_ACK": _scale_pair(C.MANUAL_REQUEST_ACK, f_relay),
        "MANUAL_REQUEST_LOST_RATE": lost,
        "MANUAL_INSPECTION_ROUND": round_min,
    }


def clean(f: float) -> dict:
    return {"BASE_CLEAN": {k: round(v * f) for k, v in C.BASE_CLEAN.items()}}


def staff(n: int) -> dict:
    hks = list(C.HOUSEKEEPERS)
    if n < len(hks):
        hks = hks[:n]
    while len(hks) < n:
        i = len(hks) + 1
        hks.append(C.Housekeeper(f"HK{i}", f"Extra {i}", 8 * 60, 1.0, 1 + (i % 4)))
    return {"HOUSEKEEPERS": hks}


# name, group, change, config overrides, bus shift (min)
SCENARIOS = [
    ("Base case", "Base", "Values in config.py", {}, 0),
    ("Manual process a bit better", "Manual process", "Hand-offs 25% faster, 8% of requests lost, floor check every 45 min",
     manual(0.75, 0.08, 45), 0),
    ("Manual process twice as good", "Manual process", "Hand-offs twice as fast, 6% lost, floor check every 30 min",
     manual(0.5, 0.06, 30), 0),
    ("Manual process very good", "Manual process", "Hand-offs 4x faster, 3% lost, floor check every 20 min",
     manual(0.25, 0.03, 20), 0),
    ("Manual process worse", "Manual process", "Hand-offs 50% slower, 18% lost, floor check every 90 min",
     manual(1.5, 0.18, 90), 0),
    ("4 housekeepers", "Staffing", "One housekeeper fewer", staff(4), 0),
    ("6 housekeepers", "Staffing", "One housekeeper more", staff(6), 0),
    ("Cleaning 20% slower", "Cleaning time", "Every room takes 20% longer", clean(1.2), 0),
    ("Cleaning 15% faster", "Cleaning time", "Every room takes 15% less", clean(0.85), 0),
    ("Buses 30 min earlier", "Bus timing", "Both tour buses arrive 30 min earlier", {}, -30),
    ("Buses 30 min later", "Bus timing", "Both tour buses arrive 30 min later", {}, 30),
    ("Least favourable to RoomReady", "Combined", "Manual process twice as good + 6 housekeepers + cleaning 15% faster + buses 30 min later",
     {**manual(0.5, 0.06, 30), **staff(6), **clean(0.85)}, 30),
]

METRICS = {
    "avg_wait_min": "Avg wait for a room (min)",
    "group_full_min": "Bus group fully roomed (min after arrival)",
    "pct_roomed_within_10": "Guests roomed within 10 min (%)",
    "pct_requests_in_sla": "Guest requests within SLA (%)",
    "early_checkin_revenue": "Early check-in revenue (INR/day)",
}


@contextmanager
def patched(overrides: dict):
    saved = {k: copy.deepcopy(getattr(C, k)) for k in overrides}
    try:
        for k, v in overrides.items():
            setattr(C, k, v)
        yield
    finally:
        for k, v in saved.items():
            setattr(C, k, v)


def shift_buses(scn, minutes: int):
    if not minutes:
        return scn
    scn.groups = [dataclasses.replace(g, eta=g.eta + minutes) for g in scn.groups]
    scn.arrivals = sorted(
        [dataclasses.replace(a, eta=a.eta + minutes) if a.group else a for a in scn.arrivals],
        key=lambda a: (a.eta, a.arrival_id))
    return scn


def run_one(overrides: dict, bus_shift: int) -> pd.DataFrame:
    rows = []
    with patched(overrides):
        model = ready_model.train()
        for s in SEEDS:
            scn = shift_buses(scenario.generate_day(s), bus_shift)
            for mode in ("before", "after"):
                k = simulation.run(scn, model, mode).kpis
                grp = [g["fully_roomed_after_eta"] for g in k["groups"].values()]
                rows.append({"seed": s, "mode": mode, "group_full_min": sum(grp) / len(grp),
                             **{m: k[m] for m in METRICS if m in k}})
    return pd.DataFrame(rows)


def main() -> pd.DataFrame:
    out = []
    for name, group, change, ov, shift in SCENARIOS:
        df = run_one(ov, shift).groupby("mode")[list(METRICS)].mean()
        row = {"scenario": name, "group": group, "change": change}
        for m in METRICS:
            row[f"{m}_before"] = df.loc["before", m]
            row[f"{m}_after"] = df.loc["after", m]
        out.append(row)
        print(f"{name:32s} wait {row['avg_wait_min_before']:5.1f} -> {row['avg_wait_min_after']:4.1f} | "
              f"group {row['group_full_min_before']:5.1f} -> {row['group_full_min_after']:4.1f} | "
              f"SLA {row['pct_requests_in_sla_before']:4.0f} -> {row['pct_requests_in_sla_after']:3.0f}")
    res = pd.DataFrame(out)
    (ROOT / "data").mkdir(exist_ok=True)
    res.to_csv(ROOT / "data" / "sensitivity.csv", index=False, float_format="%.2f")
    write_markdown(res)
    write_svg(res)
    return res


def outcome(res) -> tuple[int, int]:
    """(scenarios where RoomReady cuts the wait by 0.1 min or more, scenarios where both waits are under 0.1)."""
    b, a = res["avg_wait_min_before"], res["avg_wait_min_after"]
    return int((a <= b - 0.1).sum()), int(((a < 0.1) & (b < 0.1)).sum())


def write_svg(res: pd.DataFrame):
    """Dumbbell chart, before (grey) vs after (blue), as plain SVG."""
    from html import escape
    W, top, rh, lab = 1600, 190, 52, 400
    H = top + rh * len(res) + 60
    def axis(key):
        # leave room after the largest value for its label
        hi = max(res[f"{key}_before"].max(), res[f"{key}_after"].max())
        step = 15 if hi < 50 else 30
        return int(step * math.ceil((hi + 0.4 * step) / step)), step

    panels = [("avg_wait_min", "Average wait for a room (min)", *axis("avg_wait_min")),
              ("group_full_min", "Bus group fully roomed (min after arrival)", *axis("group_full_min"))]
    pw, gap = (W - lab - 80 - 60) / 2, 60
    ink, mut, grey, blue = "#1f2933", "#52606d", "#9aa5b1", "#2f6fb8"
    o = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" '
         f'font-family="Segoe UI, Inter, Arial, sans-serif"><rect width="{W}" height="{H}" fill="#fff"/>']
    t = lambda x, y, s, sz=18, w="normal", a="start", f=ink: o.append(  # noqa: E731
        f'<text x="{x:.0f}" y="{y:.0f}" font-size="{sz}" font-weight="{w}" text-anchor="{a}" fill="{f}">{escape(s)}</text>')
    wins, ties = outcome(res)
    title = f"RoomReady cuts the wait in {wins} of {len(res)} scenarios" + (f", equal in {ties}" if ties else "")
    t(40, 64, title, 38, "600")
    t(40, 102, "Same 10 simulated days per scenario, one assumption changed at a time. All numbers simulated.", 20, f=mut)
    o.append(f'<circle cx="48" cy="138" r="9" fill="{grey}"/>')
    t(64, 145, "Today: manual WhatsApp process", 19)
    o.append(f'<circle cx="388" cy="138" r="9" fill="{blue}"/>')
    t(404, 145, "With RoomReady", 19)
    for i, (key, title, mx, step) in enumerate(panels):
        x0 = lab + 40 + i * (pw + gap)
        t(x0, top - 16, title, 19, "600")
        for v in range(0, mx + 1, step):
            xx = x0 + v / mx * pw
            o.append(f'<line x1="{xx:.0f}" y1="{top}" x2="{xx:.0f}" y2="{top + rh * len(res)}" stroke="#e4e7eb"/>')
            t(xx, top + rh * len(res) + 26, str(v), 16, a="middle", f=mut)
    for r_i, (_, r) in enumerate(res.iterrows()):
        y = top + r_i * rh + rh / 2
        if r_i == 0:
            o.append(f'<rect x="20" y="{y - rh / 2:.0f}" width="{W - 40}" height="{rh}" fill="#f3f6f9"/>')
        if r_i > 0 and r["group"] != res.iloc[r_i - 1]["group"]:
            o.append(f'<line x1="40" y1="{y - rh / 2:.0f}" x2="{W - 40}" y2="{y - rh / 2:.0f}" stroke="#cbd2d9"/>')
        t(40, y + 6, r["scenario"], 19, "600" if r_i in (0, len(res) - 1) else "normal")
        for i, (key, _, mx, _) in enumerate(panels):
            x0 = lab + 40 + i * (pw + gap)
            b, a = r[f"{key}_before"], r[f"{key}_after"]
            xb, xa = x0 + min(b, mx) / mx * pw, x0 + min(a, mx) / mx * pw
            o.append(f'<line x1="{xa:.0f}" y1="{y:.0f}" x2="{xb:.0f}" y2="{y:.0f}" stroke="#cbd2d9" stroke-width="6"/>')
            o.append(f'<circle cx="{xb:.0f}" cy="{y:.0f}" r="10" fill="{grey}"/>')
            o.append(f'<circle cx="{xa:.0f}" cy="{y:.0f}" r="10" fill="{blue}"/>')
            t(xb + 16, y + 6, f"{b:.0f}", 16, f=mut)
            if xb - xa > 44:
                t(xa - 16, y + 6, f"{a:.0f}", 16, "600", "end", blue)
    o.append("</svg>")
    (ROOT / "docs" / "diagrams" / "sensitivity.svg").write_text("\n".join(o), encoding="utf-8")


def write_markdown(res: pd.DataFrame):
    base = res.iloc[0]
    worst = res.iloc[-1]
    lines = [
        "# Sensitivity test",
        "",
        "The hotel-operations numbers in `roomready/config.py` are simulated, not measured. "
        "This test asks: if those guesses are wrong, does RoomReady still help? "
        "Each row re-runs the same 10 simulated days (seeds 1 to 10) in both modes, "
        "with one setting changed. Before = today's manual WhatsApp process, after = RoomReady. "
        "Generated by `scripts/sensitivity.py`; raw numbers in `data/sensitivity.csv`.",
        "",
        "| Scenario | What changes | Avg wait, min (before → after) | Bus group fully roomed, min | Requests in SLA, % |",
        "|---|---|---|---|---|",
    ]
    for _, r in res.iterrows():
        lines.append(
            f"| {r['scenario']} | {r['change']} | {r['avg_wait_min_before']:.1f} → {r['avg_wait_min_after']:.1f} "
            f"| {r['group_full_min_before']:.0f} → {r['group_full_min_after']:.0f} "
            f"| {r['pct_requests_in_sla_before']:.0f} → {r['pct_requests_in_sla_after']:.0f} |")
    wins, ties = outcome(res)
    lines += [
        "",
        "## What it shows",
        "",
        f"- RoomReady lowers the average wait in {wins} of {len(res)} scenarios"
        + (f"; in {ties} neither process has a real wait (both under 0.1 min)." if ties else "."),
        f"- Base case: wait {base['avg_wait_min_before']:.1f} → {base['avg_wait_min_after']:.1f} min, "
        f"bus group fully roomed {base['group_full_min_before']:.0f} → {base['group_full_min_after']:.0f} min.",
        f"- Least favourable case (manual process twice as good, more staff, faster cleaning, later buses): "
        f"wait {worst['avg_wait_min_before']:.1f} → {worst['avg_wait_min_after']:.1f} min, "
        f"requests in SLA {worst['pct_requests_in_sla_before']:.0f} → {worst['pct_requests_in_sla_after']:.0f}%.",
        "- All numbers are simulated. The pilot's first phase measures the real values at one hotel "
        "(see `docs/assumptions.md`).",
        "",
    ]
    (ROOT / "docs" / "sensitivity.md").write_text("\n".join(lines), encoding="utf-8")


if __name__ == "__main__":
    main()

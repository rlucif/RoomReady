"""Generate RoomReady architecture diagrams (prototype and pilot) as SVG.

Usage (from this folder):  python make_diagrams.py .
This writes roomready_architecture_prototype.svg and roomready_architecture_pilot.svg.
For PNGs (slides), open an SVG in a browser and take a full-size screenshot, or use any SVG-to-PNG
converter at 1600x900 (2x for sharp slides). Keep the boxes in step with docs/modules.md.
"""
import sys
from html import escape

W, H = 1600, 900
INK = "#1f2933"
MUTED = "#52606d"
KIND = {  # fill, stroke
    "existing": ("#eef0f3", "#9aa5b1"),
    "integration": ("#e3eefc", "#4a7fc1"),
    "log": ("#fff4c2", "#c9a227"),
    "rules": ("#e3f4e8", "#3f9b5e"),
    "ai": ("#fdebd7", "#d9822b"),
    "screen": ("#efe8fb", "#7d5bbe"),
}
COLS = {1: (40, 225), 2: (325, 210), 3: (595, 190), 4: (875, 270), 5: (1235, 325)}

out = []


def text(x, y, s, size=13, weight="normal", anchor="start", fill=INK, style=""):
    out.append(f'<text x="{x}" y="{y}" font-size="{size}" font-weight="{weight}" text-anchor="{anchor}" '
               f'fill="{fill}" {style}>{escape(s)}</text>')


def box(col, y, h, kind, title, lines=(), tag=None, title_size=16):
    x, w = COLS[col]
    fill, stroke = KIND[kind]
    out.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" rx="12" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
    text(x + 14, y + 27, title, title_size, "bold")
    yy = y + 49
    for ln in lines:
        text(x + 14, yy, ln, 13, fill=MUTED)
        yy += 18
    if tag:
        tw = 7.0 * len(tag) + 14
        out.append(f'<rect x="{x + w - tw - 10}" y="{y + h - 28}" width="{tw}" height="20" rx="10" fill="#fff" stroke="{stroke}" stroke-width="1"/>')
        text(x + w - tw / 2 - 10, y + h - 14, tag, 11.5, "600", "middle", stroke)
    return x, y, w, h


def arrow(points, label=None, lx=None, ly=None, anchor="middle", dashed=False):
    d = " ".join(f"{px},{py}" for px, py in points)
    dash = ' stroke-dasharray="7 6"' if dashed else ""
    out.append(f'<polyline points="{d}" fill="none" stroke="{INK}" stroke-width="2"{dash} marker-end="url(#arr)"/>')
    if label:
        if lx is None:
            (x1, y1), (x2, y2) = points[0], points[1]
            lx, ly = (x1 + x2) / 2, min(y1, y2) - 8
        out.append(f'<text x="{lx}" y="{ly}" font-size="12.5" text-anchor="{anchor}" fill="{INK}" '
                   f'stroke="#ffffff" stroke-width="5" paint-order="stroke" font-style="italic">{escape(label)}</text>')


def column_header(col, label, y=150):
    x, w = COLS[col]
    text(x + w / 2, y, label.upper(), 12.5, "bold", "middle", MUTED, 'letter-spacing="1.2"')


def legend(y, items):
    x = 40
    for kind, label in items:
        fill, stroke = KIND[kind]
        out.append(f'<rect x="{x}" y="{y - 13}" width="18" height="18" rx="4" fill="{fill}" stroke="{stroke}" stroke-width="2"/>')
        text(x + 26, y + 1, label, 13)
        x += 26 + 7.2 * len(label) + 30


def build(mode):
    out.clear()
    P = mode == "prototype"
    title = "RoomReady: prototype architecture" if P else "RoomReady: pilot architecture (one real hotel)"
    sub = ("A thin layer over the hotel's existing systems. Every update goes into one event log; "
           "the board and KPIs are rebuilt from it." if P else
           "Same layers and data flow as the prototype; each module becomes a managed service. "
           "If RoomReady is down, the hotel falls back to today's process.")
    out.append(f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" role="img" '
               f'aria-label="{escape(title)}. {escape(sub)}" font-family="Segoe UI, Helvetica Neue, Arial, sans-serif">')
    out.append('<defs><marker id="arr" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" '
               f'orient="auto-start-reverse"><path d="M0,0 L10,5 L0,10 z" fill="{INK}"/></marker></defs>')
    out.append(f'<rect width="{W}" height="{H}" fill="#ffffff"/>')
    text(40, 52, title, 28, "bold")
    text(40, 84, sub, 15.5, fill=MUTED)

    # group frame around the RoomReady layer
    out.append('<rect x="303" y="118" width="874" height="612" rx="16" fill="none" stroke="#3f9b5e" '
               'stroke-width="1.5" stroke-dasharray="4 5"/>')
    text(1163, 136, "RoomReady layer", 13, "bold", "end", "#3f9b5e")
    column_header(1, "Existing systems")
    column_header(2, "Integration")
    column_header(3, "Shared data")
    column_header(4, "Decide")
    column_header(5, "Screens for staff")

    # Column 1: existing systems (unchanged)
    if P:
        box(1, 190, 120, "existing", "Hotel PMS", ["OPERA / eZee / IDS Next", "bookings, check-in/out"], "simulated")
        box(1, 425, 120, "existing", "Guest messages", ["WhatsApp, chat, phone", "En · Hi · Hinglish · Thai · Vi"], "simulated")
        box(1, 610, 100, "existing", "Booking history", ["1.19 lakh past bookings"], "real public data")
    else:
        box(1, 190, 120, "existing", "Hotel PMS", ["OPERA Cloud via Oracle OHIP,", "or eZee / IDS Next API"], "vendor API")
        box(1, 425, 120, "existing", "Guest messages", ["WhatsApp Business API,", "in-room QR chat"], "Meta API")
        box(1, 610, 100, "existing", "Booking history", ["the hotel's own PMS history"], "own data")

    # Column 2: integration
    if P:
        box(2, 190, 130, "integration", "PMS adapters", ["one small class per vendor;", "native message → one", "canonical event"], "Python")
        box(2, 425, 120, "integration", "Message tagger", ["language, department,", "urgency, room number"], "rules + opt. LLM")
    else:
        box(2, 190, 130, "integration", "Integration service", ["one adapter per PMS;", "retries, de-duplication,", "audit trail"], "Azure Functions")
        box(2, 425, 120, "integration", "Language service", ["multilingual tagging,", "Hindi voice notes"], "Azure AI")

    # Column 3: event log
    x3, w3 = COLS[3]
    lt = "Event log" if P else "Event store + queue"
    box(3, 190, 370, "log", lt, [], "SQLite" if P else "Azure SQL + Service Bus")
    evs = ["CHECKED_OUT", "HK_ASSIGNED", "CLEAN_DONE", "FAULT_REPORTED", "FAULT_FIXED", "ROOM_READY",
           "CHECKED_IN", "REQUEST_CREATED", "REQUEST_ESCALATED"]
    text(x3 + 14, 245, "append-only, de-duplicated:", 12.5, fill=MUTED)
    for i, e in enumerate(evs):
        out.append(f'<rect x="{x3 + 14}" y="{258 + i * 28}" width="{w3 - 28}" height="22" rx="5" fill="#ffffff" stroke="#e2c86a"/>')
        text(x3 + 24, 274 + i * 28, e, 11.5, "600", style='font-family="Consolas, Menlo, monospace"')

    # Column 4: decide
    if P:
        box(4, 190, 180, "rules", "Rules engine", ["which room to clean next", "(the one the next guest needs);",
                                                   "assign requests, SLA timers,", "escalate, block faulty rooms"], "automation")
        box(4, 392, 78, "ai", "Ready-time model", ["clean time per room"], "scikit-learn")
        box(4, 495, 70, "ai", "Group allocation", ["rooms for each bus"], "SciPy Hungarian")
        box(4, 610, 100, "ai", "No-show forecast", ["which bookings will", "really arrive"], "scikit-learn")
    else:
        box(4, 190, 180, "rules", "Rules service", ["cleaning priority, assignment,", "SLA timers, escalation;",
                                                    "rules editable by managers"], "Azure Functions")
        box(4, 392, 78, "ai", "Ready-time model", ["retrained weekly"], "Azure ML")
        box(4, 495, 70, "ai", "Group allocation", ["same solver, as an API"], "Python API")
        box(4, 610, 100, "ai", "No-show forecast", ["trained on own history;", "flags group blocks"], "Azure ML")

    # Column 5: screens
    if P:
        box(5, 190, 85, "screen", "Housekeeping board", ["room status + predicted ready time"], "Streamlit")
        box(5, 290, 80, "screen", "Guest chat", ["tagged, routed, timed requests"], "Streamlit")
        box(5, 420, 100, "screen", "Front desk & bus planner", ["sell ready rooms, plan the bus,", "offer paid early check-in"], "Streamlit")
        box(5, 610, 100, "screen", "Manager KPIs", ["before vs after, staffing,", "groups to reconfirm"], "Streamlit")
    else:
        box(5, 190, 85, "screen", "Housekeeper app", ["one tap / Hindi voice; works offline"], "PWA")
        box(5, 290, 80, "screen", "Request inbox", ["staff queue, WhatsApp replies"], "web app")
        box(5, 420, 100, "screen", "Front desk & bus planner", ["web panel next to the PMS", "screen; operator alerts"], "web app")
        box(5, 610, 100, "screen", "Manager dashboard", ["KPIs across shifts", "and properties"], "Power BI")

    # Arrows (x positions derived from the column layout)
    r = {c: COLS[c][0] + COLS[c][1] for c in COLS}   # right edge
    l = {c: COLS[c][0] for c in COLS}                # left edge
    mid = lambda a, b: (r[a] + l[b]) / 2
    arrow([(r[1], 250), (l[2] - 4, 250)], "events", mid(1, 2), 240)
    arrow([(r[1], 485), (l[2] - 4, 485)], "text", mid(1, 2), 475)
    arrow([(r[2], 255), (l[3] - 4, 255)], "unified", mid(2, 3), 245)
    arrow([(r[2], 485), (l[3] - 4, 485)], "tags", mid(2, 3), 475)
    arrow([(r[3], 280), (l[4] - 4, 280)], "live state", mid(3, 4), 270)
    arrow([(r[3], 432), (l[4] - 4, 432)], "turnover", mid(3, 4), 422)
    cx4 = l[4] + COLS[4][1] / 2
    arrow([(cx4, 470), (cx4, 491)], "predicted ready times", cx4 + 12, 486, "start")
    arrow([(r[4], 232), (l[5] - 4, 232)], "next room", mid(4, 5), 222)
    arrow([(r[4], 330), (l[5] - 4, 330)], "owner + timer", mid(4, 5), 320)
    arrow([(r[4], 430), (l[5] - 4, 452)], "ready ~12:40", mid(4, 5), 428)
    arrow([(r[4], 530), (l[5] - 4, 498)], "room plan", mid(4, 5), 540)
    cx3 = l[3] + COLS[3][1] / 2
    cx5 = l[5] + COLS[5][1] / 2
    arrow([(cx3, 560), (cx3, 588), (cx5, 588), (cx5, 606)], "every event → before-vs-after KPIs", 1010, 580)
    arrow([(r[1], 660), (l[4] - 4, 660)], "past bookings (train)", (r[1] + l[3]) / 2 + 60, 650)
    arrow([(r[4], 660), (l[5] - 4, 660)], "expected", mid(4, 5), 650)
    # write-back to the PMS, routed around the whole figure
    arrow([(r[5], 470), (1582, 470), (1582, 770), (20, 770), (20, 250), (l[1] - 4, 250)],
          "check-in posted back to the PMS through the adapter (the PMS stays the system of record)",
          800, 762, dashed=True)

    legend(830, [("existing", "Existing systems (unchanged)"), ("integration", "Integration"),
                 ("log", "Shared event log"), ("rules", "Automation (rules)"), ("ai", "AI / optimisation"),
                 ("screen", "Screens")])
    foot = ("Prototype: runs offline on one laptop; hotel operations are simulated, booking history is real "
            "(Hotel Booking Demand, CC BY 4.0)." if P else
            "Product names are suggestions for a pilot; Ignite 2026 announcements are added only after checking "
            "Microsoft's Book of News.")
    text(40, 875, foot, 13, fill=MUTED)
    out.append("</svg>")
    return "\n".join(out)


if __name__ == "__main__":
    dest = sys.argv[1]
    for mode in ("prototype", "pilot"):
        with open(f"{dest}/roomready_architecture_{mode}.svg", "w", encoding="utf-8") as f:
            f.write(build(mode))
    print("ok")

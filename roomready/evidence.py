"""Guest evidence: hotel reviews scanned by hand (data/review_scan.csv)."""

from pathlib import Path

import pandas as pd

DATA = Path(__file__).resolve().parent.parent / "data"

CHECKIN = ["Room not ready", "Long check-in wait", "Group arrival chaos", "Request ignored"]
COMPLAINTS = CHECKIN + ["Location / access", "Other", "None"]

# Which RoomReady feature answers each complaint
FEATURE = {
    "Room not ready": "Ready-time prediction and cleaning priority",
    "Long check-in wait": "Bus planner: rooms allocated before the bus arrives",
    "Group arrival chaos": "Group room allocation and no-show forecast",
    "Request ignored": "Message tagging, SLA timers and escalation",
}


def load() -> pd.DataFrame:
    # keep_default_na=False: the complaint "None" must stay text
    df = pd.read_csv(DATA / "review_scan.csv", keep_default_na=False)
    df["stars"] = pd.to_numeric(df["stars"])
    return df


def search_log() -> pd.DataFrame:
    return pd.read_csv(DATA / "review_search_log.csv", keep_default_na=False)


def summary(df: pd.DataFrame) -> dict:
    s = df[df["sample"] == "Search"]
    n = df[df["sample"] == "Newest"]
    hit = s[s.complaint.isin(CHECKIN)]
    return {
        "search": len(s),
        "search_checkin": len(hit),
        "newest": len(n),
        "newest_checkin": int(n.complaint.isin(CHECKIN).sum()),
        "hotels": df.hotel.nunique(),
        "hotels_with_checkin": hit.hotel.nunique(),
        "by_complaint": hit.complaint.value_counts().reindex(CHECKIN, fill_value=0).to_dict(),
    }

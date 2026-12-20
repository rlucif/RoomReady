"""Review scan data is clean and the docs quote its numbers."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from roomready import evidence as E  # noqa: E402

ROOT = Path(__file__).resolve().parent.parent


def test_review_data_is_clean():
    df = E.load()
    assert set(df.complaint) <= set(E.COMPLAINTS)
    assert set(df["sample"]) <= {"Newest", "Search"}
    assert df.stars.between(1, 5).all()
    assert set(df.hotel) <= set(E.search_log().hotel)
    assert set(E.FEATURE) == set(E.CHECKIN)


def test_review_scan_doc_matches_data():
    sm = E.summary(E.load())
    log = E.search_log()
    doc = (ROOT / "docs" / "review-scan.md").read_text(encoding="utf-8")
    assert f"**{sm['search_checkin']} of {sm['search']}**" in doc
    assert f"**{sm['hotels_with_checkin']} of {len(log)}**" in doc
    assert f"{int(log.google_reviews.sum()):,} Google" in doc
    for complaint, n in sm["by_complaint"].items():
        assert f"| {complaint} | {n} |" in doc

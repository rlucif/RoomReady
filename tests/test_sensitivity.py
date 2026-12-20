"""The sensitivity script must restore config.py values and keep RoomReady ahead under kinder assumptions."""

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "scripts"))

import sensitivity as S  # noqa: E402
from roomready import config as C  # noqa: E402


def test_patched_restores_config():
    before = (C.MANUAL_REQUEST_LOST_RATE, dict(C.BASE_CLEAN), len(C.HOUSEKEEPERS))
    with S.patched({**S.manual(0.5, 0.06, 30), **S.clean(0.85), **S.staff(6)}):
        assert C.MANUAL_REQUEST_LOST_RATE == 0.06 and len(C.HOUSEKEEPERS) == 6
    assert (C.MANUAL_REQUEST_LOST_RATE, dict(C.BASE_CLEAN), len(C.HOUSEKEEPERS)) == before


def test_roomready_still_ahead_with_a_much_better_manual_process():
    S.SEEDS = range(1, 4)
    df = S.run_one(S.manual(0.5, 0.06, 30), 0).groupby("mode").mean(numeric_only=True)
    assert df.loc["after", "avg_wait_min"] < df.loc["before", "avg_wait_min"]
    assert df.loc["after", "pct_requests_in_sla"] > df.loc["before", "pct_requests_in_sla"]

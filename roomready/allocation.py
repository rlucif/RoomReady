"""Group room allocation as an assignment (matching) problem.

A tour group needs K rooms of given types. Each candidate room has a type, a
floor and a predicted ready time. We build a cost matrix (group slot x room)
and solve it with the Hungarian algorithm (scipy's linear_sum_assignment), the
same assignment method as the platform-matching numericals in Session 6.

Cost of giving room r to slot s:
    lateness   minutes the room is predicted to be ready after the bus ETA (x1)
    upgrade    room type above what was booked (x15 per step; lost upsell)
    spread     floors away from the group's target floor (x8; tour leaders want
               the group together)
A room below the booked type is not allowed.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass

import numpy as np
from scipy.optimize import linear_sum_assignment

from .config import TYPE_RANK

BIG = 1e6
W_LATE, W_UPGRADE, W_FLOOR = 1.0, 15.0, 8.0


@dataclass
class Candidate:
    room: int
    floor: int
    room_type: str
    ready_at: float          # predicted (or actual) minute the room is ready


@dataclass
class SlotAssignment:
    slot: int
    need_type: str
    room: int | None
    floor: int | None
    room_type: str | None
    ready_at: float | None
    late_min: float


def pick_target_floor(cands: list[Candidate], eta: int) -> int:
    on_time = Counter(c.floor for c in cands if c.ready_at <= eta)
    if not on_time:
        on_time = Counter(c.floor for c in cands)
    return on_time.most_common(1)[0][0] if on_time else 1


def allocate_group(needs: list[str], cands: list[Candidate], eta: int,
                   target_floor: int | None = None) -> list[SlotAssignment]:
    if not needs:
        return []
    if not cands:
        return [SlotAssignment(i, t, None, None, None, None, 0) for i, t in enumerate(needs)]
    tf = target_floor if target_floor is not None else pick_target_floor(cands, eta)
    cost = np.full((len(needs), len(cands)), BIG)
    for i, need in enumerate(needs):
        for j, c in enumerate(cands):
            up = TYPE_RANK[c.room_type] - TYPE_RANK[need]
            if up < 0:
                continue
            cost[i, j] = (W_LATE * max(0.0, c.ready_at - eta) + W_UPGRADE * up
                          + W_FLOOR * abs(c.floor - tf))
    rows, cols = linear_sum_assignment(cost)
    out = {i: SlotAssignment(i, needs[i], None, None, None, None, 0) for i in range(len(needs))}
    for i, j in zip(rows, cols):
        if cost[i, j] >= BIG:
            continue
        c = cands[j]
        out[i] = SlotAssignment(i, needs[i], c.room, c.floor, c.room_type, c.ready_at,
                                max(0.0, c.ready_at - eta))
    return [out[i] for i in range(len(needs))]

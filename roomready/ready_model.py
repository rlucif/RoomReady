"""Room-ready time model.

Predicts how long a departure room takes to clean, from the facts the system
knows when the guest checks out. It is trained on simulated housekeeping logs
(60 past days), because no public dataset records hotel cleaning times. In a
real pilot the same code would train on the hotel's own event log.
"""

from __future__ import annotations

import random
from dataclasses import dataclass

import numpy as np
import pandas as pd
from sklearn.ensemble import GradientBoostingRegressor
from sklearn.metrics import mean_absolute_error

from . import config as C

FEATURES = ["is_deluxe", "is_suite", "nights", "group", "full_linen", "hk_speed", "afternoon"]


def true_clean_minutes(room_type: str, nights: int, group: bool, full_linen: bool,
                       hk_speed: float, minute: int, noise: float) -> float:
    """The 'real world' clean time used by the simulator (hidden from the model)."""
    base = C.BASE_CLEAN[room_type]
    base += C.PER_EXTRA_NIGHT * min(max(nights - 1, 0), 4)
    if group:
        base += C.GROUP_CHECKOUT_EXTRA
    if full_linen:
        base += C.FULL_LINEN_EXTRA
    fatigue = 1.08 if minute >= 13 * 60 else 1.0
    return base * hk_speed * fatigue * noise


def featurize(room_type: str, nights: int, group: bool, full_linen: bool,
              hk_speed: float, minute: int) -> dict:
    return {
        "is_deluxe": int(room_type == "Deluxe"),
        "is_suite": int(room_type == "Suite"),
        "nights": nights,
        "group": int(group),
        "full_linen": int(full_linen),
        "hk_speed": hk_speed,
        "afternoon": int(minute >= 13 * 60),
    }


def simulate_history(days: int = 60, seed: int = 11) -> pd.DataFrame:
    """Past cleaning tasks as the hotel's event log would record them."""
    rng = random.Random(seed)
    rows = []
    for d in range(days):
        for _ in range(rng.randint(30, 55)):
            rt = rng.choices(C.ROOM_TYPES, weights=[0.6, 0.33, 0.07])[0]
            group = rng.random() < 0.35
            nights = 2 if group else rng.choice([1, 1, 2, 2, 3, 4, 5])
            linen = group or nights >= 3 or rng.random() < 0.3
            hk = rng.choice(C.HOUSEKEEPERS)
            minute = rng.randint(7 * 60, 17 * 60)
            noise = min(1.6, max(0.7, rng.lognormvariate(0, 0.15)))
            row = featurize(rt, nights, group, linen, hk.speed, minute)
            row["day"] = d
            row["minutes"] = true_clean_minutes(rt, nights, group, linen, hk.speed, minute, noise)
            rows.append(row)
    return pd.DataFrame(rows)


@dataclass
class ReadyModel:
    model: GradientBoostingRegressor
    mae: float
    baseline_mae: float
    n_train: int

    def predict(self, room_type: str, nights: int, group: bool, full_linen: bool,
                hk_speed: float, minute: int) -> float:
        f = featurize(room_type, nights, group, full_linen, hk_speed, minute)
        key = tuple(f[k] for k in FEATURES)
        cache = self.__dict__.setdefault("_cache", {})
        if key not in cache:
            cache[key] = float(self.model.predict(pd.DataFrame([f])[FEATURES])[0])
        return cache[key]

    def predict_many(self, rows: list[dict]) -> np.ndarray:
        return self.model.predict(pd.DataFrame(rows)[FEATURES])


def train(days: int = 60, seed: int = 11) -> ReadyModel:
    df = simulate_history(days, seed)
    train_df = df[df.day < int(days * 0.8)]
    test_df = df[df.day >= int(days * 0.8)]
    m = GradientBoostingRegressor(n_estimators=200, max_depth=3, learning_rate=0.05, random_state=0)
    m.fit(train_df[FEATURES], train_df.minutes)
    mae = mean_absolute_error(test_df.minutes, m.predict(test_df[FEATURES]))
    baseline = mean_absolute_error(test_df.minutes, np.full(len(test_df), train_df.minutes.mean()))
    m.fit(df[FEATURES], df.minutes)   # refit on all history for use
    return ReadyModel(m, float(mae), float(baseline), len(df))

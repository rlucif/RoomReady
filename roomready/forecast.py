"""Arrival forecast on REAL public data: which bookings will actually show up?

Dataset: Hotel Booking Demand (Antonio, Almeida & Nunes, 2019, Data in Brief,
CC BY 4.0), about 1.19 lakh bookings from two hotels in Portugal, 2015-2017.
It is not Indian data, so we use it to prove the method, not to make claims
about Bodh Gaya. In a pilot, the same model would train on the hotel's own PMS
history.

Why it matters for RoomReady: tour-group blocks cancel far more often than
individual bookings, so the housekeeping plan should be built on expected
arrivals, and the hotel should reconfirm risky group blocks with the operator.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import train_test_split

DATA = Path(__file__).resolve().parent.parent / "data" / "hotel_bookings.csv.gz"

# deposit_type is left out on purpose: in this dataset "Non Refund" bookings cancel ~99% of the time,
# a known quirk that would dominate the model without being plausible for an Indian hotel.
FEATURES = ["lead_time", "market_segment", "distribution_channel", "customer_type",
            "previous_cancellations", "booking_changes", "total_of_special_requests", "adults",
            "is_repeated_guest", "days_in_waiting_list", "stays_in_week_nights", "stays_in_weekend_nights"]
CATEGORICAL = ["market_segment", "distribution_channel", "customer_type"]


def load() -> pd.DataFrame:
    df = pd.read_csv(DATA)
    df = df[df.market_segment != "Undefined"].reset_index(drop=True)
    return df


def _X(df: pd.DataFrame) -> pd.DataFrame:
    X = df[FEATURES].copy()
    for c in CATEGORICAL:
        X[c] = X[c].astype("category")
    return X


@dataclass
class CancelModel:
    model: HistGradientBoostingClassifier
    auc: float
    base_rate: float
    test: pd.DataFrame
    categories: dict

    def predict(self, df: pd.DataFrame) -> np.ndarray:
        X = df[FEATURES].copy()
        for c in CATEGORICAL:
            X[c] = pd.Categorical(X[c], categories=self.categories[c])
        return self.model.predict_proba(X)[:, 1]


def train(df: pd.DataFrame | None = None) -> CancelModel:
    df = load() if df is None else df
    tr, te = train_test_split(df, test_size=0.25, random_state=1, stratify=df.is_canceled)
    Xtr = _X(tr)
    cats = {c: Xtr[c].cat.categories for c in CATEGORICAL}
    m = HistGradientBoostingClassifier(categorical_features="from_dtype", random_state=1, max_iter=200)
    m.fit(Xtr, tr.is_canceled)
    cm = CancelModel(m, 0.0, float(df.is_canceled.mean()), te.reset_index(drop=True), cats)
    cm.auc = float(roc_auc_score(te.is_canceled, cm.predict(te)))
    return cm


def segment_table(df: pd.DataFrame) -> pd.DataFrame:
    t = df.groupby("market_segment").agg(bookings=("is_canceled", "size"),
                                         cancel_rate=("is_canceled", "mean")).reset_index()
    t["cancel_rate"] = (100 * t.cancel_rate).round(1)
    return t.sort_values("cancel_rate", ascending=False)


def tomorrow(cm: CancelModel, n: int = 60, seed: int = 3) -> pd.DataFrame:
    """Draw a realistic 'tomorrow' booking list from held-out bookings (40% group-segment)."""
    rng = np.random.default_rng(seed)
    te = cm.test
    groups = te[te.market_segment == "Groups"]
    others = te[te.market_segment != "Groups"]
    g = groups.sample(int(n * 0.4), random_state=int(rng.integers(1e6)))
    o = others.sample(n - len(g), random_state=int(rng.integers(1e6)))
    day = pd.concat([g, o]).reset_index(drop=True)
    day["p_cancel"] = cm.predict(day)
    day["booking"] = [f"BK{1000 + i}" for i in range(len(day))]
    return day


def staffing(expected_rooms: float, minutes_per_room: float = 36, shift_min: int = 7 * 60) -> float:
    return expected_rooms * minutes_per_room / shift_min

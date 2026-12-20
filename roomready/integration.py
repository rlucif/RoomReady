"""Integration layer: PMS adapters and the shared event log (the 'Sync' in RoomReady)."""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from . import config as C
from .config import fmt_time

PMS_EVENT_TYPES = {"CHECKED_OUT", "CHECKED_IN"}
SCHEMA_VERSION = 2

# Each type must be in docs/data-dictionary.md (tests/test_docs.py).
EVENT_TYPES = {
    "ROOM_SNAPSHOT", "CHECKED_OUT", "HK_ASSIGNED", "CLEAN_DONE", "FAULT_REPORTED", "FAULT_FIXED",
    "ROOM_READY", "CHECKED_IN", "EARLY_CHECKIN_OFFER", "REQUEST_CREATED", "REQUEST_CLOSED",
    "REQUEST_ESCALATED", "ROOM_BLOCKED", "INGEST_ERROR",
}


@dataclass
class Event:
    minute: int
    type: str
    room: int | None = None
    source: str = "roomready"
    payload: dict = field(default_factory=dict)
    event_id: str | None = None  # duplicates are ignored

    def key(self) -> str:
        if self.event_id:
            return self.event_id
        raw = json.dumps([self.minute, self.type, self.room, self.source, self.payload],
                         sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(raw.encode()).hexdigest()[:16]


def _minute(hh: str, mm: str) -> int:
    h, m = int(hh), int(mm)
    if not (0 <= h <= 24 and 0 <= m < 60 and h * 60 + m <= 24 * 60):  # 24:00 = end of the business day
        raise ValueError(f"impossible time {hh}:{mm}")
    return h * 60 + m


def _room(x) -> int:
    n = int(x)
    if n // 100 not in C.FLOORS or not 1 <= n % 100 <= C.ROOMS_PER_FLOOR:
        raise ValueError(f"unknown room {x}")
    return n


class PMSAdapter:
    name = "base"

    def to_native(self, ev: Event) -> dict:
        raise NotImplementedError

    def from_native(self, native: dict) -> Event:
        raise NotImplementedError


class OperaStyleAdapter(PMSAdapter):
    """OPERA-style: reservation status changes with room id and business date."""
    name = "OPERA (illustrative)"
    _status = {"CHECKED_OUT": "CHECKED OUT", "CHECKED_IN": "CHECKED IN"}

    def to_native(self, ev):
        return {
            "eventName": "UPDATE_RESERVATION",
            "reservation": {"reservationStatus": self._status[ev.type], "roomId": str(ev.room),
                            "guestName": ev.payload.get("guest", "")},
            "eventTime": f"2026-12-19T{fmt_time(ev.minute)}:00+05:30",
        }

    def from_native(self, native):
        res = native["reservation"]
        t = native["eventTime"][11:16]
        status = {v: k for k, v in self._status.items()}[res["reservationStatus"]]
        return Event(_minute(t[:2], t[3:]), status, _room(res["roomId"]), "pms:opera",
                     {"guest": res.get("guestName", "")})


class EzeeStyleAdapter(PMSAdapter):
    """eZee-style: flat key/value webhook with a numeric action code."""
    name = "eZee (illustrative)"
    _codes = {"CHECKED_OUT": 3, "CHECKED_IN": 2}

    def to_native(self, ev):
        return {"Action": self._codes[ev.type], "RoomNo": ev.room, "Time": fmt_time(ev.minute),
                "GuestName": ev.payload.get("guest", "")}

    def from_native(self, native):
        status = {v: k for k, v in self._codes.items()}[native["Action"]]
        h, m = native["Time"].split(":")
        return Event(_minute(h, m), status, _room(native["RoomNo"]), "pms:ezee",
                     {"guest": native.get("GuestName", "")})


class IDSStyleAdapter(PMSAdapter):
    """IDS Next-style: CSV line exported on each front-office transaction."""
    name = "IDS Next (illustrative)"
    _codes = {"CHECKED_OUT": "CO", "CHECKED_IN": "CI"}

    def to_native(self, ev):
        return {"line": f"{self._codes[ev.type]},{ev.room},{fmt_time(ev.minute)},{ev.payload.get('guest', '')}"}

    def from_native(self, native):
        code, room, t, guest = native["line"].split(",", 3)
        status = {v: k for k, v in self._codes.items()}[code]
        h, m = t.split(":")
        return Event(_minute(h, m), status, _room(room), "pms:idsnext", {"guest": guest})


ADAPTERS = {a.name: a for a in (OperaStyleAdapter(), EzeeStyleAdapter(), IDSStyleAdapter())}


class EventLog:
    """Append-only event store on SQLite, split into streams."""

    def __init__(self, path: str | Path = ":memory:", stream: str = "default"):
        self.stream = stream
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        if str(path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(events)")}
        if cols and "stream" not in cols:  # old schema: keep it, start fresh
            self.conn.execute(f"ALTER TABLE events RENAME TO events_old_{int(time.time())}")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, stream TEXT NOT NULL,"
            " event_key TEXT NOT NULL, minute INTEGER NOT NULL, type TEXT NOT NULL, room INTEGER,"
            " source TEXT, payload TEXT, recorded_at REAL, schema_version INTEGER,"
            " UNIQUE(stream, event_key))")
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_stream_minute ON events(stream, minute)")
        self.conn.commit()

    def close(self):
        self.conn.close()

    def __enter__(self) -> "EventLog":
        return self

    def __exit__(self, *exc):
        self.close()

    def for_stream(self, stream: str) -> "EventLog":
        # shares the connection: close only the original log
        other = object.__new__(EventLog)
        other.__dict__.update(self.__dict__)
        other.stream = stream
        return other

    def clear(self):
        with self._lock:
            self.conn.execute("DELETE FROM events WHERE stream = ?", (self.stream,))
            self.conn.commit()

    def _insert(self, ev: Event) -> bool:
        cur = self.conn.execute(
            "INSERT OR IGNORE INTO events (stream, event_key, minute, type, room, source, payload, recorded_at,"
            " schema_version) VALUES (?,?,?,?,?,?,?,?,?)",
            (self.stream, ev.key(), ev.minute, ev.type, ev.room, ev.source,
             json.dumps(ev.payload, ensure_ascii=False), time.time(), SCHEMA_VERSION))
        return cur.rowcount == 1

    def append(self, ev: Event) -> bool:
        """Store one event. Returns False if it was a duplicate."""
        with self._lock:
            added = self._insert(ev)
            self.conn.commit()
        return added

    def extend(self, events) -> int:
        with self._lock:
            n = sum(self._insert(ev) for ev in events)
            self.conn.commit()
        return n

    def events(self, until: int | None = None, types: set[str] | None = None) -> list[Event]:
        sql = "SELECT minute, type, room, source, payload, event_key FROM events WHERE stream = ?"
        args: list = [self.stream]
        if until is not None:
            sql += " AND minute <= ?"
            args.append(until)
        sql += " ORDER BY minute, id"
        with self._lock:  # shared connection
            rows = self.conn.execute(sql, args).fetchall()
        out = []
        for m, t, r, s, p, k in rows:
            if types and t not in types:
                continue
            out.append(Event(m, t, r, s, json.loads(p), k))
        return out

    def count(self) -> int:
        with self._lock:
            return self.conn.execute("SELECT COUNT(*) FROM events WHERE stream = ?", (self.stream,)).fetchone()[0]


def ingest_pms_event(ev: Event, adapter: PMSAdapter) -> tuple[dict, Event]:
    """Round-trip a PMS event through its native format, as a live feed would arrive."""
    native = adapter.to_native(ev)
    canonical = adapter.from_native(native)
    canonical.payload = {**ev.payload, **canonical.payload}
    return native, canonical


def safe_ingest(native: dict, adapter: PMSAdapter, minute: int) -> Event:
    """Parse a native PMS message without ever crashing the pipeline."""
    try:
        return adapter.from_native(native)
    except Exception as exc:  # noqa: BLE001
        return Event(minute, "INGEST_ERROR", None, f"adapter:{adapter.name}",
                     {"error": f"{type(exc).__name__}: {exc}", "raw": json.dumps(native, ensure_ascii=False, default=str)[:500]})


def event_dict(ev: Event) -> dict:
    d = asdict(ev)
    d["time"] = fmt_time(ev.minute)
    return d

"""Integration layer: PMS adapters and the shared event log (the 'Sync' in RoomReady).

The hotel's booking system (PMS) stays the system of record. Each adapter turns
that PMS's own messages into one canonical event format, and every event goes
into a single append-only log. All RoomReady features read from that log, so a
hotel on OPERA, eZee or IDS Next uses the same app: only the adapter changes.

The native payload formats below are simplified illustrations written for this
prototype. They are not the vendors' real API schemas; a live integration would
use the vendor's published API (for OPERA Cloud, Oracle's OHIP platform).
"""

from __future__ import annotations

import hashlib
import json
import sqlite3
import threading
import time
from dataclasses import asdict, dataclass, field
from pathlib import Path

from .config import fmt_time

PMS_EVENT_TYPES = {"CHECKED_OUT", "CHECKED_IN"}
SCHEMA_VERSION = 2

# Every event type the prototype writes. docs/data-dictionary.md documents each one,
# and tests/test_docs.py fails if a type is added here without documenting it.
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
    event_id: str | None = None      # stable id; re-delivering the same event is ignored

    def key(self) -> str:
        if self.event_id:
            return self.event_id
        raw = json.dumps([self.minute, self.type, self.room, self.source, self.payload],
                         sort_keys=True, ensure_ascii=False)
        return hashlib.sha1(raw.encode()).hexdigest()[:16]


# ---- Adapters --------------------------------------------------------------------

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
        return Event(int(t[:2]) * 60 + int(t[3:]), status, int(res["roomId"]), "pms:opera",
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
        return Event(int(h) * 60 + int(m), status, int(native["RoomNo"]), "pms:ezee",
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
        return Event(int(h) * 60 + int(m), status, int(room), "pms:idsnext", {"guest": guest})


ADAPTERS = {a.name: a for a in (OperaStyleAdapter(), EzeeStyleAdapter(), IDSStyleAdapter())}


# ---- Event log -------------------------------------------------------------------------

class EventLog:
    """Append-only event store on SQLite, split into streams.

    A stream is one hotel's business day (in the prototype: one simulated day
    and PMS choice, e.g. "day7/OPERA"), so two browser tabs on different days
    never overwrite each other. Events are idempotent: each has a key, and a
    re-delivered event with the same key is ignored (a PMS webhook that retries
    must not create a second checkout). Writes are serialised with a lock, and
    the file uses SQLite's WAL mode so reads don't block writes.
    """

    def __init__(self, path: str | Path = ":memory:", stream: str = "default"):
        self.stream = stream
        self._lock = threading.Lock()
        self.conn = sqlite3.connect(str(path), check_same_thread=False)
        if str(path) != ":memory:":
            self.conn.execute("PRAGMA journal_mode=WAL")
        cols = {r[1] for r in self.conn.execute("PRAGMA table_info(events)")}
        if cols and "stream" not in cols:            # file from an older prototype version
            self.conn.execute("DROP TABLE events")
        self.conn.execute(
            "CREATE TABLE IF NOT EXISTS events (id INTEGER PRIMARY KEY AUTOINCREMENT, stream TEXT NOT NULL,"
            " event_key TEXT NOT NULL, minute INTEGER NOT NULL, type TEXT NOT NULL, room INTEGER,"
            " source TEXT, payload TEXT, recorded_at REAL, schema_version INTEGER,"
            " UNIQUE(stream, event_key))")
        self.conn.execute("CREATE INDEX IF NOT EXISTS ix_stream_minute ON events(stream, minute)")
        self.conn.commit()

    def for_stream(self, stream: str) -> "EventLog":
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
        out = []
        for m, t, r, s, p, k in self.conn.execute(sql, args):
            if types and t not in types:
                continue
            out.append(Event(m, t, r, s, json.loads(p), k))
        return out

    def count(self) -> int:
        return self.conn.execute("SELECT COUNT(*) FROM events WHERE stream = ?", (self.stream,)).fetchone()[0]


def ingest_pms_event(ev: Event, adapter: PMSAdapter) -> tuple[dict, Event]:
    """Round-trip a PMS event through its native format, as a live feed would arrive."""
    native = adapter.to_native(ev)
    canonical = adapter.from_native(native)
    canonical.payload = {**ev.payload, **canonical.payload}
    return native, canonical


def safe_ingest(native: dict, adapter: PMSAdapter, minute: int) -> Event:
    """Parse a native PMS message without ever crashing the pipeline.

    A message the adapter can't read becomes an INGEST_ERROR event that keeps the
    raw payload (a 'dead-letter' entry), so staff can fix and replay it later.
    """
    try:
        return adapter.from_native(native)
    except Exception as exc:  # noqa: BLE001 - any parse failure must be captured, not raised
        return Event(minute, "INGEST_ERROR", None, f"adapter:{adapter.name}",
                     {"error": f"{type(exc).__name__}: {exc}", "raw": json.dumps(native, ensure_ascii=False)[:500]})


def event_dict(ev: Event) -> dict:
    d = asdict(ev)
    d["time"] = fmt_time(ev.minute)
    return d

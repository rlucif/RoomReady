"""Generate one simulated hotel day: rooms, departures, arrivals and guest messages."""

from __future__ import annotations

import random
from dataclasses import dataclass, field

from . import config as C


@dataclass
class Room:
    number: int
    floor: int
    room_type: str


@dataclass
class Departure:
    room: int
    checkout: int
    expected_checkout: int
    nights: int
    group: str | None
    full_linen: bool
    fault: str | None  # found while cleaning
    fault_fix: int
    noise: float  # hidden clean-time noise


@dataclass
class Arrival:
    arrival_id: str
    guest: str
    eta: int
    room_type: str
    group: str | None
    party: int


@dataclass
class GuestMessage:
    msg_id: str
    minute: int
    room: int
    text: str
    true_dept: str
    true_urgency: str
    work_min: int


@dataclass
class Group:
    name: str
    country: str
    eta: int
    rooms: int
    operator: str


@dataclass
class Scenario:
    seed: int
    rooms: list[Room]
    vacant_ready: list[int]
    stayovers: list[int]
    departures: list[Departure]
    arrivals: list[Arrival]
    groups: list[Group]
    messages: list[GuestMessage] = field(default_factory=list)

    def room(self, number: int) -> Room:
        return self._index[number]

    def __post_init__(self):
        self._index = {r.number: r for r in self.rooms}


def build_rooms() -> list[Room]:
    rooms = []
    for f in C.FLOORS:
        for p in range(1, C.ROOMS_PER_FLOOR + 1):
            rooms.append(Room(f * 100 + p, f, C.room_type_for(p)))
    return rooms


MESSAGE_BANK = [
    # (text, dept, urgency, work minutes)
    ("Room heater not working, very cold, please jaldi", "Maintenance", "High", 35),
    ("Heater kaam nahi kar raha, bahut thand hai", "Maintenance", "High", 35),
    ("ฮีตเตอร์เสีย หนาวมาก ช่วยด่วน", "Maintenance", "High", 35),
    ("Máy sưởi bị hỏng, lạnh quá, giúp tôi gấp", "Maintenance", "High", 35),
    ("No hot water in bathroom", "Maintenance", "Medium", 30),
    ("गीज़र काम नहीं कर रहा", "Maintenance", "Medium", 30),
    ("ไม่มีน้ำร้อน", "Maintenance", "Medium", 30),
    ("Light in bathroom is not working", "Maintenance", "Medium", 20),
    ("Please send 2 extra towels", "Housekeeping", "Low", 10),
    ("ขอผ้าเช็ดตัวเพิ่ม 2 ผืน", "Housekeeping", "Low", 10),
    ("Cho tôi thêm khăn tắm", "Housekeeping", "Low", 10),
    ("Room cleaning chahiye abhi", "Housekeeping", "Medium", 20),
    ("Need an extra bed for our monk", "Housekeeping", "Medium", 20),
    ("bedsheet ganda hai, change kar do", "Housekeeping", "Medium", 15),
    ("Can we get a taxi to Mahabodhi Temple at 4 am?", "Front desk", "Low", 5),
    ("Late checkout possible tomorrow?", "Front desk", "Low", 5),
    ("ขอเช็คเอาท์ช้าได้ไหม", "Front desk", "Low", 5),
    ("Wi-fi password kya hai?", "Front desk", "Low", 3),
    ("Need pure veg breakfast for 20 people at 6 am", "F&B", "Medium", 15),
    ("ขออาหารมังสวิรัติ", "F&B", "Medium", 15),
    ("Please send hot water flask and tea", "F&B", "Low", 10),
    ("Water leaking from ceiling, urgent!", "Maintenance", "High", 40),
    ("Smell of smoke near the corridor, help", "Maintenance", "High", 15),
    ("Door lock not opening, we are stuck outside", "Maintenance", "High", 15),
]

FIT_NAMES = [
    "Mr Sharma", "Ms Iyer", "Dr Banerjee", "Mr Tanaka", "Ms Wangmo", "Mr Lee",
    "Mrs Gupta", "Mr Perera", "Ms Nguyen", "Mr Dorji", "Mrs Singh", "Mr Kumar",
    "Ms Sato", "Mr Fernando", "Mrs Das", "Mr Rao", "Ms Kim", "Mr Verma",
]


def _clip(x, lo, hi):
    return max(lo, min(hi, x))


def _bookable(want: str, booked: dict[str, int], supply: dict[str, int]) -> str:
    # best type at or below `want` that today's free rooms can still honour (no overbooking)
    for rank in range(C.TYPE_RANK[want], 0, -1):
        if all(sum(booked[t] for t in C.ROOM_TYPES[lv:]) < sum(supply[t] for t in C.ROOM_TYPES[lv:])
               for lv in range(1, rank + 1)):
            return C.ROOM_TYPES[rank]
    return C.ROOM_TYPES[0]


def generate_day(seed: int = 7) -> Scenario:
    rng = random.Random(seed)
    rooms = build_rooms()
    if len(rooms) < 60:
        raise ValueError(f"The simulated day needs at least 60 rooms; config.py gives {len(rooms)}. "
                         "Edit scenario.generate_day for a smaller hotel.")
    by_number = {r.number: r for r in rooms}
    numbers = [r.number for r in rooms]
    rng.shuffle(numbers)

    vacant_ready = sorted(numbers[:5])
    departure_rooms = numbers[5:50]
    stayovers = sorted(numbers[50:])

    # Vietnamese group checks out after prayers
    group_out = [n for n in departure_rooms if by_number[n].room_type == "Standard"][:16]
    group_out += [n for n in departure_rooms if by_number[n].room_type == "Deluxe"][:2]
    group_out_set = set(group_out)

    departures = []
    for n in departure_rooms:
        in_group = n in group_out_set
        if in_group:
            checkout = rng.randint(7 * 60 + 15, 8 * 60 + 15)
            nights = 2
        else:
            # FIT: mostly 08:30-11:00
            checkout = int(_clip(rng.gauss(10 * 60, 55), 8 * 60 + 15, 12 * 60 + 30))
            nights = rng.choice([1, 1, 2, 2, 3, 4])
        fault = None
        fix = 0
        if rng.random() < C.FAULT_RATE:
            fault = rng.choices(list(C.FAULT_TYPES), weights=list(C.FAULT_TYPES.values()))[0]
            fix = int(_clip(rng.gauss(C.FAULT_FIX_MEAN, 15), 20, 90))
        departures.append(Departure(
            room=n, checkout=checkout, nights=nights,
            expected_checkout=7 * 60 + 45 if in_group else C.STANDARD_CHECKOUT,
            group="Saigon Dharma Tours" if in_group else None,
            full_linen=in_group or nights >= 3 or rng.random() < 0.3,
            fault=fault, fault_fix=fix,
            noise=_clip(rng.lognormvariate(0, 0.15), 0.7, 1.6),
        ))

    groups = [
        Group("Thai pilgrims (Bangkok)", "Thailand", 10 * 60 + 30, 20, "Siam Buddhist Travel"),
        Group("Sri Lankan pilgrims (Kandy)", "Sri Lanka", 12 * 60 + 30, 14, "Lanka Dhamma Yatra"),
    ]
    supply = {t: 0 for t in C.ROOM_TYPES}
    for n in vacant_ready + departure_rooms:
        supply[by_number[n].room_type] += 1
    booked = {t: 0 for t in C.ROOM_TYPES}
    arrivals = []
    for g in groups:
        for i in range(g.rooms):
            rt = "Deluxe" if i < (3 if g.rooms > 15 else 2) else "Standard"
            booked[rt] += 1
            arrivals.append(Arrival(f"{g.country[:2].upper()}{i + 1:02d}", f"{g.name} room {i + 1}",
                                    g.eta, rt, g.name, 2))
    # 16 FIT guests, 6 arrive early
    for i in range(16):
        if i < 6:
            eta = rng.randint(9 * 60, 13 * 60 + 15)
        else:
            eta = rng.randint(14 * 60, 19 * 60)
        rt = _bookable(rng.choices(C.ROOM_TYPES, weights=[0.55, 0.38, 0.07])[0], booked, supply)
        booked[rt] += 1
        arrivals.append(Arrival(f"FIT{i + 1:02d}", FIT_NAMES[i], eta, rt, None, rng.choice([1, 2, 2, 3])))
    arrivals.sort(key=lambda a: (a.eta, a.arrival_id))

    messages = []
    occupied_rooms = stayovers + departure_rooms
    for i in range(28):
        text, dept, urg, work = rng.choice(MESSAGE_BANK)
        minute = rng.randint(6 * 60 + 30, 19 * 60 + 30)
        room = rng.choice(occupied_rooms)
        messages.append(GuestMessage(f"M{i + 1:02d}", minute, room, text, dept, urg, work))
    messages.sort(key=lambda m: m.minute)

    return Scenario(seed, rooms, vacant_ready, stayovers, departures, arrivals, groups, messages)

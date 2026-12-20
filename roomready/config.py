"""Hotel set-up and simulation constants for the RoomReady prototype."""

from dataclasses import dataclass

DAY_START = 6 * 60   # 06:00
DAY_END = 20 * 60    # 20:00
STANDARD_CHECKOUT = 11 * 60
STANDARD_CHECKIN = 14 * 60

FLOORS = [1, 2, 3, 4]
ROOMS_PER_FLOOR = 30
# Per floor: 1-18 Standard, 19-28 Deluxe, 29-30 Suite
ROOM_TYPES = ["Standard", "Deluxe", "Suite"]
TYPE_RANK = {"Standard": 0, "Deluxe": 1, "Suite": 2}


def room_type_for(position: int) -> str:
    if position <= 18:
        return "Standard"
    if position <= 28:
        return "Deluxe"
    return "Suite"


@dataclass(frozen=True)
class Housekeeper:
    hk_id: str
    name: str
    shift_start: int
    speed: float  # clean-time multiplier
    home_floor: int


HOUSEKEEPERS = [
    Housekeeper("HK1", "Sunita", 7 * 60, 0.90, 1),
    Housekeeper("HK2", "Ramesh", 7 * 60, 1.00, 2),
    Housekeeper("HK3", "Pooja", 7 * 60, 1.10, 3),
    Housekeeper("HK4", "Arjun", 8 * 60, 1.25, 4),
    Housekeeper("HK5", "Meena", 8 * 60, 0.95, 2),
]

TECHNICIANS = 2

BASE_CLEAN = {"Standard": 28, "Deluxe": 35, "Suite": 50}
PER_EXTRA_NIGHT = 2.5       # min per extra night
GROUP_CHECKOUT_EXTRA = 5    # min, group rooms
FULL_LINEN_EXTRA = 5
FLOOR_CHANGE_MIN = 3
INSPECT_MIN = 5

FAULT_RATE = 0.07
FAULT_TYPES = {"AC / heater fault": 0.5, "Plumbing / geyser": 0.3, "Electrical": 0.2}
FAULT_FIX_MEAN = 45

MANUAL_CHECKOUT_RELAY = (5, 30)     # desk -> housekeeping
MANUAL_INSPECTION_ROUND = 60
MANUAL_READY_RELAY = (5, 20)        # supervisor -> desk
MANUAL_FAULT_RELAY = (20, 60)       # via WhatsApp
MANUAL_REQUEST_ACK = (5, 40)
MANUAL_REQUEST_LOST_RATE = 0.12
MANUAL_REQUEST_LOST_PENALTY = 60

EARLY_CHECKIN_FEE = 500             # INR
EARLY_CHECKIN_ACCEPT = 0.6
SLA_MIN = {"High": 20, "Medium": 45, "Low": 120}


def fmt_time(minute: float) -> str:
    minute = int(round(minute))
    return f"{minute // 60:02d}:{minute % 60:02d}"

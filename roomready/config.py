"""Hotel set-up and simulation constants for the RoomReady prototype.

Everything here is simulated. The numbers are illustrative assumptions for a
120-room mid-scale pilgrim hotel in Bodh Gaya during peak season, chosen so the
demo is realistic, not measured values from a real property.
"""

from dataclasses import dataclass

# ---- Time (minutes after midnight) -------------------------------------------
DAY_START = 6 * 60          # 06:00, simulation starts
DAY_END = 20 * 60           # 20:00, simulation ends
STANDARD_CHECKOUT = 11 * 60
STANDARD_CHECKIN = 14 * 60

# ---- Inventory -----------------------------------------------------------------
FLOORS = [1, 2, 3, 4]
ROOMS_PER_FLOOR = 30
# Room-type layout on every floor: positions 1-18 Standard, 19-28 Deluxe, 29-30 Suite
ROOM_TYPES = ["Standard", "Deluxe", "Suite"]
TYPE_RANK = {"Standard": 0, "Deluxe": 1, "Suite": 2}


def room_type_for(position: int) -> str:
    if position <= 18:
        return "Standard"
    if position <= 28:
        return "Deluxe"
    return "Suite"


# ---- Staff ---------------------------------------------------------------------
@dataclass(frozen=True)
class Housekeeper:
    hk_id: str
    name: str
    shift_start: int
    speed: float          # multiplier on clean time (lower is faster)
    home_floor: int


HOUSEKEEPERS = [
    Housekeeper("HK1", "Sunita", 7 * 60, 0.90, 1),
    Housekeeper("HK2", "Ramesh", 7 * 60, 1.00, 2),
    Housekeeper("HK3", "Pooja", 7 * 60, 1.10, 3),
    Housekeeper("HK4", "Arjun", 8 * 60, 1.25, 4),   # joined last month
    Housekeeper("HK5", "Meena", 8 * 60, 0.95, 2),
]

TECHNICIANS = 2

# ---- Clean-time drivers (minutes) -----------------------------------------------
BASE_CLEAN = {"Standard": 28, "Deluxe": 35, "Suite": 50}
PER_EXTRA_NIGHT = 2.5       # extra minutes per night stayed beyond the first (capped)
GROUP_CHECKOUT_EXTRA = 5    # pilgrim group rooms: extra beds, puja items, more linen
FULL_LINEN_EXTRA = 5
FLOOR_CHANGE_MIN = 3        # walking / lift time when a housekeeper changes floor
INSPECT_MIN = 5

# ---- Faults found while cleaning --------------------------------------------------
FAULT_RATE = 0.07
FAULT_TYPES = {"AC / heater fault": 0.5, "Plumbing / geyser": 0.3, "Electrical": 0.2}
FAULT_FIX_MEAN = 45

# ---- Before (manual WhatsApp process) ----------------------------------------------
MANUAL_CHECKOUT_RELAY = (5, 30)     # front desk tells housekeeping a room is vacated
MANUAL_INSPECTION_ROUND = 60        # supervisor walks the floors once an hour
MANUAL_READY_RELAY = (5, 20)        # supervisor tells front desk a room is ready
MANUAL_FAULT_RELAY = (20, 60)       # fault reaches the technician via WhatsApp
MANUAL_REQUEST_ACK = (5, 40)
MANUAL_REQUEST_LOST_RATE = 0.12     # message buried in the group chat
MANUAL_REQUEST_LOST_PENALTY = 60

# ---- Commercial -----------------------------------------------------------------------
EARLY_CHECKIN_FEE = 500             # INR
EARLY_CHECKIN_ACCEPT = 0.6
SLA_MIN = {"High": 20, "Medium": 45, "Low": 120}


def fmt_time(minute: float) -> str:
    minute = int(round(minute))
    return f"{minute // 60:02d}:{minute % 60:02d}"

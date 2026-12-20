# Assumptions behind the simulation

RoomReady uses two kinds of data. Say which is which on every slide.

- **Real public data.** The no-show and demand model is trained on the Hotel Booking Demand dataset (about 119,000 real bookings from two Portuguese hotels, 2015-17). See `data-dictionary.md`.
- **Simulated data.** The hotel's day (rooms, housekeepers, cleaning times, buses, the manual WhatsApp process) is simulated from the values in `roomready/config.py` and `roomready/scenario.py`. We did not get numbers from a hotel. The brief allows public or simulated data.

The table gives each simulated input, why the value is reasonable, and how the pilot would replace it with a measured one. "Tested" means `sensitivity.md` re-runs the 10 days with that value changed.

| Input | Value used | Why it is reasonable | How the pilot measures it | Tested |
|---|---|---|---|---|
| Hotel size | 120 rooms on 4 floors (Standard, Deluxe, Suite) | A mid-scale pilgrim hotel; judgement | Room list from the PMS | No |
| Check-out / check-in | 11:00 / 14:00 | Hyatt Place Bodh Gaya uses 12:00 / 14:00 [1]. An earlier check-out frees rooms sooner, so 11:00 is kind to today's process | PMS settings | No |
| Clean time per room | 28 / 35 / 50 min (Standard / Deluxe / Suite), plus extra for groups, long stays and full linen | Industry rules of thumb: 20-30 min per room [2]; 40-50 min for a check-out clean [3]. Our Standard figure is on the fast side, which is kind to today's process | Start and finish taps in the housekeeping app | Yes, 15% faster and 20% slower |
| Housekeepers | 5 (3 from 07:00, 2 from 08:00), speeds 0.90-1.25 | 14-17 rooms per 8-hour shift [3]; 45 check-outs plus stay-overs need about 5 people | Duty roster | Yes, 4 and 6 |
| Departures | 45 rooms, including an 18-room Vietnamese group leaving 07:15-08:15 | Groups leave early after morning prayers; Vietnam is a major source of pilgrims [4] | PMS departures list | Partly (via bus timing) |
| Arriving groups | Thai bus 10:30 (20 rooms), Sri Lankan bus 12:30 (14 rooms) | Sri Lanka, Thailand and Vietnam are the largest pilgrim inflows in season, and Bangkok-Gaya direct flights started in Oct 2025 [4]. A 40-seat bus at twin sharing is about 20 rooms | Tour operator manifests | Yes, 30 min earlier and later |
| Walk-in / individual guests | 16 a day, 6 before 14:00 | Judgement | PMS arrivals | No |
| Faults found while cleaning | 7% of rooms, about 45 min to fix | Judgement (AC/heater, plumbing, electrical) | Maintenance log | No |
| Front desk tells housekeeping a room is vacated | 5-30 min | Judgement: a WhatsApp message or phone call in a busy lobby | Time-and-motion study (timestamp each hand-off) | Yes, 4x faster to 1.5x slower |
| Supervisor floor check | Once an hour | Judgement: rooms are only confirmed ready on a walk-round | Time-and-motion study | Yes, every 20 to 90 min |
| Supervisor tells front desk a room is ready | 5-20 min | Judgement | Time-and-motion study | Yes, with the hand-offs |
| Fault reaches the technician | 20-60 min | Judgement | Maintenance log timestamps | Yes, with the hand-offs |
| Guest request acknowledged | 5-40 min | Judgement | Request log | Yes, with the hand-offs |
| Requests lost in the group chat | 12% (each adds 60 min) | No public benchmark found; judgement | Count requests that never get a reply in the 2 weeks | Yes, 3% to 18% |
| Early check-in fee | ₹500, 60% of offered guests accept | Hyatt Place Bodh Gaya charges 50% of the room rate for arrivals between 09:00 and 14:00 [1], so ₹500 is conservative | Rate card and offer log | No |
| Service targets (SLA) | High 20 min, Medium 45, Low 120 | A policy choice, not a measurement | Agreed with the hotel | No |

**Guest evidence:** a hand scan of hotel reviews: 17 of 38 logged reviews at 11 Bodh Gaya hotels describe a check-in problem (5 of them a room not ready). Keyword search gives counts, not a rate. See [review-scan.md](review-scan.md).

**Context, not a simulation input:** Bodh Gaya had about 0.27 million foreign tourist visits in 2018 [5].

## What the sensitivity test says

RoomReady lowers the average wait in 11 of 12 scenarios. The gain is largest on crunch days (fewer staff, slower cleaning, early buses) and small when there is no crunch. In the least favourable case (manual process twice as good, an extra housekeeper, faster cleaning, later buses) nobody waits in either process (0.0 min); RoomReady still keeps more requests within SLA (66% to 78%). So the value is concentrated in the peak pilgrim season, which is the problem we target. Full table: `sensitivity.md`; chart: `diagrams/sensitivity.png`.

## How the pilot replaces these numbers

Phase 1 of the pilot is a 2-week measurement at one Bodh Gaya hotel, before RoomReady goes live: timestamp every hand-off, count lost requests, record clean times and bus arrivals. Then re-run `scripts/sensitivity.py` with the measured values in `config.py`.

## Sources

1. Hyatt Place Bodh Gaya, hotel policies: https://www.hyatt.com/hyatt-place/en-US/gayzb-hyatt-place-bodh-gaya/policies
2. Hospitality Net, "Evaluating Housekeeping in Minutes per Room": https://www.hospitalitynet.org/opinion/4092044.html
3. Climb the Ladder, "How Many Rooms Does a Housekeeper Clean Per Day": https://climbtheladder.com/how-many-rooms-does-a-housekeeper-clean-per-day-quotas-factors/
4. Bodhgaya Temple Management Committee, "Record inflow of Sri Lankan pilgrims at Mahabodhi Mahavihara": https://bodhgayatemple.com/record-inflow-of-sri-lankan-pilgrims-at-mahabodhi-mahavihara/
5. NITI Aayog, "Promoting Spiritual Tourism in the Land of Buddha" (2022): https://niti.gov.in/sites/default/files/2023-07/Promoting-Spiritual-Tourism-in-the-Land-of-Buddha-19th-Jan-2022.pdf

Sources 2 and 3 are general industry write-ups, not studies. Use them as rules of thumb.

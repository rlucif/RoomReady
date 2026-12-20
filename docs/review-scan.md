# Review scan: do guests meet rooms that are not ready?

Task V of the deadline plan. Guest reviews are our only outside evidence, since no hotel gave us numbers.
The data is in `data/review_scan.csv` (each review) and `data/review_search_log.csv` (each hotel searched),
copied from the group's *Reviews* sheet. The app shows it in the *Guest evidence* tab.

## Method (20 Dec 2026)

- **Hotels:** 11 mid-size and branded Bodh Gaya hotels that pilgrim and tour groups use, with 17,706 Google
  reviews between them.
- **Searches:** each hotel's reviews searched for `check-in`, `group`, `wait`, `ready` and `lobby`. Each
  result that touched check-in, groups or service was logged with its hotel, site, month, stars, a short
  quote and a complaint type.
- **Unfiltered check:** the newest 6 Hyatt Place reviews were read without a keyword filter.
- Google Maps showed at most 5 results per search without sign-in, so every count is a lower bound.

## Result

**17 of 38** logged reviews describe a check-in problem, at **6 of 11** hotels. The newest 6 Hyatt Place
reviews, read unfiltered, had none.

| Complaint | Reviews | Hotels | What RoomReady does about it |
|---|---|---|---|
| Room not ready | 5 | Bodhi Palace (3), Taj Darbar, Hyatt Place | Ready-time prediction and cleaning priority |
| Long check-in wait | 2 | Hyatt Place, Lotus Nikko | Bus planner: rooms allocated before the bus arrives |
| Group arrival chaos | 5 | Bodhi Palace (2), Oaks, Anand International, Hyatt Place | Group room allocation and no-show forecast |
| Request ignored | 5 | Bodhi Palace, Taj Darbar (2), Hyatt Place (2) | Message tagging, SLA timers and escalation |

The other 21 logged reviews are praise (12) or about something else (9), such as food or location.

## Quotes for the problem slide

- "Rooms not ready at check in time, staff ignores guest request on face." (The Bodhi Palace Resort, Google, 1 star, Dec 2026, during a wedding at the hotel)
- "Despite our arrival at about 1800 hrs, the rooms weren't ready." (Hotel Taj Darbar, Google, 1 star, 2022)
- "Room was not ready on time, wait for hours to get a clean room." (The Bodhi Palace Resort, Google, 1 star, 2023)
- "The check-in process was chaotic and unprofessional." (Oaks Bodhgaya, Tripadvisor, 1 star, Dec 2025)
- "Group visitors made it a little inconvenient for individual visitors." (Hyatt Place, Google, 4 stars, Dec 2025)

## What this does and does not show

It shows that rooms not ready at check-in, slow group check-ins and ignored requests happen at Bodh Gaya
hotels, recently, and that guests remember them. The mix of complaints matches RoomReady's four features
one to one. It does not show how often they happen: keyword search finds complaints, not a rate, and the
one unfiltered sample found none. Groups also praise several hotels (a group of 60 Korean pilgrims rated The
Royal Residency 5 stars), so the problem is concentrated on crunch days, which matches the
[sensitivity test](sensitivity.md). The pilot's 2-week time-and-motion study (see [assumptions](assumptions.md))
is what measures the rate.

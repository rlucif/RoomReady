# RoomReady documentation

Start with what you need:

| I want to… | Read |
|---|---|
| Run the app or demo it | [README](../README.md), then the [runbook](runbook.md) |
| Understand the architecture in 2 minutes | [ARCHITECTURE.md](../ARCHITECTURE.md) and the [diagrams](diagrams/) |
| Know why it is built this way | [ADR-0001](adr/0001-prototype-architecture.md) (prototype), [ADR-0002](adr/0002-event-log-source-of-truth.md) (event log), [ADR-0003](adr/0003-pilot-platform.md) (pilot) |
| See what a reviewer would challenge, and what was fixed | [System design review](system-design-review.md) (architecture) and [code review](code-review.md) (code) |
| Change or extend the code | [Module guide](modules.md) |
| Know what an event or KPI means | [Data dictionary](data-dictionary.md) |
| Know which numbers are simulated, and whether the result holds if they are wrong | [Assumptions](assumptions.md) and the [sensitivity test](sensitivity.md) |
| See guest evidence that check-in problems happen | [Review scan](review-scan.md) |
| Know what breaks under heavy or odd use, and what was fixed | [Stress test](stress-test.md) |
| See what changed | [CHANGELOG](../CHANGELOG.md) |

## How these docs stay current

- **One fact, one place.** Assumptions live in `roomready/config.py`, event types in the data dictionary,
  and decisions in ADRs. Other pages link to them instead of copying.
- **Tests guard the docs.** `tests/test_docs.py` fails when:
  - an event type, module, adapter or SLA target exists in code but not in the docs;
  - the schema version differs between the code, the data dictionary and the changelog;
  - a relative link in any doc is broken.
- **Decisions are never edited away.** A changed decision gets a new ADR that marks the old one *Superseded*.
- **Every change gets a CHANGELOG line**, with the date and the reason.
- **Diagrams are generated, not drawn by hand.** Edit `diagrams/make_diagrams.py`, then re-render (see the comment at its top).

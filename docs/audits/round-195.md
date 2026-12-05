# Round 195 - the ledger readers and the /proc scan: UX-1581, 1582, 1583, 1584, 1585, 1586, 1720 closed; UX-1721..UX-1723 filed

Run on 2026-12-05 on `claude/project-thread-tpp1ec` (head `469bd63d`, base `origin/main` `02686548f`). Two tracks in one round:
track A is the `/proc` namespace scan, track B the jobserver's ledger readers. The gate (`make push-check`) and the push are
the session's; this document is written before them.

```text
closed        UX-1581 UX-1582 UX-1720 (track A)  UX-1583 UX-1584 UX-1585 UX-1586 (track B)
filed         UX-1721 (Medium, an exit refund cannot attribute an untagged namespaced hold)
              UX-1722 (Low, _Pairing ignores a wrapper audit's shortfall)
              UX-1723 (Medium, a stop audit that cannot read the ledger lets the controller book a dead holder live)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

Figures are each task's Outcome; the Outcome is the record.

- `UX-1581` (track A): under `hidepid`, a /proc that hides another euid's process vouched for no namespace, so a live
  holder of another euid was refunded.
- `UX-1582` (track A): an other-euid host entry was read twice by the scan. An other-euid entry now costs one stat once a
  scan has read it.
- `UX-1720` (track A, found by the round-195 verifier of `UX-1581`): a process whose name is not UTF-8 stopped the
  namespace scan.
- `UX-1583` (track B): a release on a reused key closed the newest hold in the tail and the oldest in the summary. The
  summary now closes the newest hold too.
- `UX-1584` (track B): a relay row cost every hold open on its key, in both readers. A release now costs O(1) whatever
  the elements on its key hold.
- `UX-1585` (track B, found by the round-185 breaker's differential): the harness never compared its ledger readers. The
  walk now ends by comparing its three readers.
- `UX-1586` (track B, found by the round-185 breaker): a reused key's final row booked an exit-paid hold as outstanding.

## What is open

- Nothing from this round's rows. The three filed rows are open and are listed below.

## Verifier holds and their answers

- Track A (opus verifier, high). Holds answered: the hidepid mount is found by its mount id; exemptions come only from the
  initial user namespace; non-UTF-8 reads are handled. The mount-id and exemption answers are `UX-1581`'s review fix
  (`1ea1b3c9`); the non-UTF-8 answer is `UX-1720` (`1d59245b`).
- Track B (opus verifier, high). Holds answered: the balanced check moved from ceiling to pool (`UX-1586`, `6cdf0101`);
  the per-row cost was O(E) and is O(1) per release (`UX-1584`, `53a04edc`); `_Open.drop` matches the whole hold; a guard pins
  `_restore`'s malformed input.

## Breaker

The breaker ran once on the round (opus, medium). It filed `UX-1723` from its finding 2: a stop audit whose ledger
read fails lets the controller book a dead holder as outstanding and read balanced (walk seed 12444, schedule
`brk/test_zz_brk_eio.py`). The controller is not touched by this round; `UX-1723` is pre-existing.

Breaker finding 1 was UX-1586's own gap: `balanced` compared vault + outstanding with the ceiling, so a 1-token paid hold, or a pool seeded below its ceiling, still read balanced. Answered in `6cdf0101` (the verdict compares with the pool), the same hold the track-B verifier raised.

## Filed

- `UX-1721`: an exit refund cannot attribute an untagged namespaced hold (seeds 390, 2540, 3443, 1312 and the `UX-1552`
  F1 schedule; found by the round-195 `UX-1586` track).
- `UX-1722`: `_Pairing` ignores a wrapper audit's shortfall, which the tail keeps open (Low; found by the round-195
  verifier, F2).
- `UX-1723`: a stop audit that cannot read the ledger lets the controller book a dead holder live (Medium; breaker
  finding 2).

## Walk

Known reds not from this round: seed 2356 (`UX-1650`) and seed 4808 (`UX-1656`). Seeds 7362, 10808 and 7468 are
attributed to `UX-1656`'s class and noted in `UX-1656`.

## CI

Not run at this close. The gate is the session's (fixing guide §7a, step 7).

## Deviations

- Round 192 has a ledger row (a researcher, architecture review 44) and no round document; once 195 is the
  newest, `tests/unit/test_a_run_is_priced.py` reads 192 as owed one. Waived in `NO_DOCUMENT_WAIVER` until its owner writes it.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, seven rows for round 195, written by hand: `dev_track_cost.py --list` found no
transcripts under its root, as in rounds 184 and 191, so `--append` had no transcript to price. Token figures are the
session's own; tool calls, wall clock and cost are `unknown`.

| role | model | effort | task | outcome | tokens |
|---|---|---|---|---|---|
| implementer | opus | high | track A: `UX-1581`, `UX-1582`, `UX-1720` (two sittings) | complete; holds answered | 238,896; 327,333 |
| verifier | opus | high | track A: `UX-1581`, `UX-1582`, `UX-1720` | HOLD, answered | 117,380 |
| implementer | opus | high | track B: `UX-1583`, `UX-1584`, `UX-1585`, `UX-1586` (three sittings) | complete; holds answered | 325,534; 374,685; 205,821 |
| verifier | opus | high | track B: `UX-1583`..`UX-1586` | HOLD, answered | 202,434 |
| breaker | opus | medium | the round; `UX-1723` filed | finding 1 answered in `6cdf0101`; finding 2 filed | 141,676 |
| closer | haiku | medium | round 195 close | rows moved, ledger rows, this document | unmetered |

# Round 202 - the jobserver pool lane: twelve rows closed (one as a duplicate), nineteen filed

Run on 2026-12-05 on `claude/project-thread-nvfim2` (base `main` at `973fd4d6`, HEAD `4b6343574` before the close commit).
The tracks ran in their own worktrees and the integrator merged them. `make push-check` and the push are the session's;
the gate has not run on this commit.

```text
closed        UX-1494 UX-1590 UX-1591 UX-1649 UX-1663 UX-1665 UX-1700 UX-1701 UX-1721 UX-1722 UX-1723 (eleven)
              UX-1730 (closed as a duplicate of UX-1650, its Outcome in 71be76396)
open          none of this lane's
filed         UX-1820 .. UX-1838 (nineteen rows; UX-1831 from the breaker on the Codex review fix, UX-1832..1835 from the steward's breaker, UX-1836 from the breaker on the UX-1590 review fix, UX-1837 from the CI red's diagnosis, UX-1838 from the breaker on UX-1663 review 2); UX-1839 unused
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

Each line: the row, the premise its Outcome measured, the commit on `main`.

- `UX-1494` - held for item 1; item 5 held for a burst and was falsified for one EIO; item 6 falsified. An unreadable
  FIFO is never read as an empty one in the pool's tail (`5dd6e5995`).
- `UX-1590` - held: a second SIGINT in the tracer's status write or copy-out lost the books (72 and 4 and 6 of 1000
  on this host). The teardown runs under one guard; only the raw log's copy is cuttable (`f4f0815c9`).
- `UX-1591` - falsified: a signal storm does not empty the seed. The empty seed was the harness's fd reuse (`e0302d7ae`).
- `UX-1649` - held: a Python-level mask-back a raise can cut leaves the mask blocked (11 and 7 of 20000 on main). The
  mask comes back in a C call's `finally` (`9d12e0b3b`).
- `UX-1663` - held: after a decisions restart a twin's exit closed the live primary's holder. An exit closes no holder
  whose sandbox may still be live (`c2af04215`, `5ed1a136f` with the fifo fix below).
- `UX-1665` - held: the ledger and its count truncated together read `balanced False` with no reason. A cut acquires
  count still names the erased acquire rows (`c7b3248e4`).
- `UX-1700` - held: the restore stopped at the first raise (1939 of 50000 storm blocks on main ended with `_on` left).
  The teardown restores SIGINT last, retried, then closes (`f04beaa05`).
- `UX-1701` - held; the side is the pool's: a stranded `Event` lock. The pool sets each worker's stop `Event` outside
  the step (`78206986d`).
- `UX-1721` - held: no exit closed an untagged namespaced hold its refund paid. An audit attributes a deferred hold by
  its fifo (`5ed1a136f`; the breaker's double refund fixed in `3be7d56e7`).
- `UX-1722` - held: the pairing closes a shortfall's hold whole, and the tail now names the unpaid rest open
  (`1272e45a1`).
- `UX-1723` - held: a stop audit's failed open refunded nothing and the final row booked the dead holder live. A stop
  audit that read no ledger leaves the controller's books unknown (`ea4bb2644`).
- `UX-1730` - duplicate. Seed 2356 is `UX-1650`'s seed, fixed and pinned there; `17e292fc2` is the first green commit.

## Filed

- `UX-1820` a sandbox that cuts the ledger and its acquires count before any tail read leaves no witness
- `UX-1821` a zombie holder is judged alive
- `UX-1822` a holder killed between the stop audit and the final row reads live
- `UX-1823` a mint while tokens are owed undrained is absorbed
- `UX-1824` a three-signal storm cuts the teardown's entry swap with a second thread alive
- `UX-1825` a SIGHUP during the capture's teardown kills the run
- `UX-1826` an interrupt in pool stop is reported as nothing captured
- `UX-1827` a failed small copy skips the copies after it
- `UX-1828` the harness never runs a host pid client on a proxy
- `UX-1829` a held signal at a refunds exit drops its ledger row
- `UX-1830` `dev_env_check.py` reds in every worktree
- `UX-1831` one failed ledger read books a real give-back as surplus (the cost of `f3287b737`, the Codex P2 fix)
- `UX-1832` a claim after a deferred exit refunds an untagged host holder twice (steward breaker)
- `UX-1833` UX-1665's erased count returns to 0 once one acquire regrows the count (steward breaker)
- `UX-1834` one untagged key on two FIFOs is refunded twice (steward breaker)
- `UX-1835` a stale pid map outranks the acquire row's fifo (steward breaker)
- `UX-1836` a raw-log reader that fails to start skips the copies after it (breaker on the UX-1590 review fix)
- `UX-1837` an abandoned teardown guard re-sends a stale signal from a collection on any thread (CI red diagnosis)
- `UX-1838` a tagged acquire that read the vault shrinks the element's proxy room (breaker on UX-1663 review 2)

## Integration

Merges on this branch: pool tail `d1045142b` (UX-1591, UX-1494), readers B `9a7f66f7c` (UX-1722), teardown
`d6da7b90d` (UX-1649, UX-1700, UX-1701), tracer `989f364de` (UX-1590), readers A `c31454833` (UX-1723, UX-1665),
broker `1995116c8` (UX-1663, UX-1721). The breaker's fix `3be7d56e7` merged in `7049cb81a`.

Commits adopted at integration: tiers `546bbcd0c`, sizes `1e4d483a2` and `4b6343574`, filings `418a048be`.

## Breaker

On the integrated head `1e4d483a2`: a double refund when an untagged host holder dies during deferral. Fixed in
`3be7d56e7` (UX-1721: `Broker._fifo_owner` attributes a deferred hold by its fifo; the refund destination is unchanged,
so `test_359_973` and UX-1451 hold).

## Gates measured

On the integrated tree, measured by the session (not re-run by the closer):

- `make test`: 16613 passed, 201 skipped, 0 failed.
- harness seeds 0-2000: 0 red.

## Tiers and sizes adopted

Tiers at `546bbcd0c`: the ceiling file to large (18.75 s alone, `-n 0`); the pool-stop walk to medium (7.21 s, 5.02 s);
the mask and handler walk to medium (2.5 s). The integration note named the pool-stop walk large; the committed
`tests/tiers.py` and that commit say medium, and the commit is the record.

Size cells adopted, `UX-1372`, at `1e4d483a2` (13 cells):

| file | before | after | longest function |
|---|---|---|---|
| tracer | 12085 | 12094 | |
| jobserver/__init__.py | 116 | 118 | |
| _io | 637 | 660 | 34 to 35 |
| admission | 187 | 188 | |
| audit | 758 | 776 | |
| broker | 664 | 757 | 67 to 71 |
| controller | 534 | 540 | 90 to 92 |
| ledger | 1197 | 1221 | |
| shutdown | 262 | 265 | 24 to 25 |

At `4b6343574`: broker 757 to 764.

## Agents

`docs/audits/agent-runs.md`: twenty-five round 202 rows, one per agent, its legs summed (the transcript's fresh-token
measure, `UX-710`). Effort is the agent definition's where the definition names one; the rest is `unknown`.

| role | model | effort | rows | outcome | cost |
|---|---|---|---|---|---|
| architect | opus-5-5 | high | four: UX-1494 1590 1591; 1649 1700 1701; 1665 1722 1723; 1663 1721 | decisions written into the rows | in agent-runs.md |
| implementer | opus-5-5 (five), haiku-5-5 (one, readers B) | unknown | six tracks, merged | in agent-runs.md | in agent-runs.md |
| verifier | opus-5-5 (five), sonnet-5-5 (one), haiku-5-5 (five, blind or stopped) | unknown | eleven | one PASS on record; the rest in the track reports | in agent-runs.md |
| integrator | opus-5-5 | medium | round 202 tracks | six merges, sizes and tiers adopted | in agent-runs.md |
| breaker | opus-5-5 | high | integrated head 1e4d483a2 | one double refund, fixed in 3be7d56e7 | in agent-runs.md |
| session | unknown | unknown | briefs, merges, gates | unknown | unknown |
| closer | haiku-5-5 | medium | this close | unknown | unknown |

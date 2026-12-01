# Round 179 - the jobserver's corner cases: six defects reproduced and fixed, one guard added

Run on 2026-11-30 (Ruslan's thread "Harden jobserver with corner-case tests"). The inventory found about
400 jobserver tests across 55 files and none on signals, pipe capacity, foreign fds, PID namespaces or
token conservation. Probing those scenarios before writing guards reproduced five defects on `277bcd0c`;
the conservation walk found a sixth. Rounds 177 and 178 are another thread's, so this one takes 179.

```text
closed        UX-1450 UX-1451 UX-1452 UX-1453 UX-1454 UX-1455 UX-1456
index         dev_close_task.py --counts: 1364 scenarios, 10 open, 1354 closed
```

## What closed

- `UX-1450`: a SIGTERM, SIGINT or SIGHUP to a token-holding wrapper released twice (pool 3 -> 6) and exited 0.
  It now releases once and dies of the signal; bash runs the EXIT trap on a fatal signal, so both shells are guarded.
- `UX-1452`: the wrapper opened whatever fd the auth named. A closed one failed the build; a regular file had
  its first bytes rewritten to `+`. Only a FIFO is opened now; anything else runs on the implicit token, as make does.
- `UX-1453`: `open_jobserver(65538)` blocked forever in its seed write. The FIFO grows to fit or is refused.
- `UX-1454`: no code read vault + proxies + held = ceiling - 1. The broker returns only what it granted
  and logs a `surplus`; the controller names a vault above its pool. A seeded 400-step walk holds the sum.
- `UX-1455`: the broker's own `pid: null` leak row raised `TypeError` on the next tick and ended its thread.
- `UX-1456`: the host's GNU make 4.3 drives the wrappers: the summed thread peak stays under `-jN`, and
  make's own exit count (`INTERNAL: Exiting with N jobserver tokens`) is the leak witness.
- `UX-1451`: wrappers wrote `$$` from inside `--unshare-pid` and the audit asked the host's `kill(pid, 0)`:
  a live holder refilled, pool 6 of 3. Rows now carry the invocation and pid namespace (the owner's option b,
  2026-12-01); a namespaced holder is gone when its sandbox is, or when /proc shows its namespace without it.

## Deviations and holds recorded in the rows

- Both verifiers held `UX-1452` on a one-half pair check; two mixed-pair cases answer it.
- The blind verifier held `UX-1454` on "once per growth"; the row now says the controller's reading is a
  high-water lower bound, and the broker's exit-time count is the exact one.
- `tools/jobserver/pool.py` grew 40 lines, adopted in its own `sizes:` commit.

## Owner review of `0ced0dea`

Ruslan's review held six token-conservation findings, each measured on real FIFOs or shells. All six are
fixed with a guard reddened by its mutation; the tables are in the rows:

- `UX-1450`: a signal during the EXIT trap's own release paid twice.
- `UX-1451`: partial `/proc` visibility read as death, and a refund was routed by another sandbox's pid.
- `UX-1452`: two open, unrelated pipes passed as one pair.
- `UX-1453`: the pipe was fitted to the seed rather than the ceiling, and a grant past a proxy's 64 KiB was booked whole.
- `UX-1455`: a sandbox exit and the audit refunded one holder twice.

They land as one commit, not one per row: three of them share `Broker`'s refund path.

## Owner review of `8e7c1ce3`

Four more, two of them merge blockers, one commit for the same reason:

- `UX-1455`: a clean exit between the audit's snapshot and its liveness test minted the holder's tokens again,
  and 96 sandbox exits re-read the ledger 96 times (5.953 s to 0.078 s with one incremental tail).
- `UX-1451`: a sandbox with no `readlink` was joined on the pid map, and the report's per-element table joined
  on the bare pid.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, round 179. No implementer, architect or integrator ran: the
session wrote the six rows itself, since each fix was under 30 lines and the probing that found them was
the judgement. Costs are `—`: the notifications carry tokens and wall, not dollars.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| verifier | sonnet | medium | UX-1450, UX-1452..UX-1456 verifier | complete; 6 pass, one weak survivor | — |
| verifier | haiku | high | UX-1450, UX-1452..UX-1456 blind verifier | complete; 4 pass, 2 holds, answered | — |

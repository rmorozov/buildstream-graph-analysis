# Round 179 - the jobserver's corner cases: six defects reproduced, five fixed, one blocked on a key

Run on 2026-11-30 (Ruslan's thread "Harden jobserver with corner-case tests"). The inventory found about
400 jobserver tests across 55 files and none on signals, pipe capacity, foreign fds, PID namespaces or
token conservation. Probing those scenarios before writing guards reproduced five defects on `277bcd0c`;
the conservation walk found a sixth. Rounds 177 and 178 are another thread's, so this one takes 179.

```text
closed        UX-1450 UX-1452 UX-1453 UX-1454 UX-1455 UX-1456
open          UX-1451 (the leak audit's key: sandbox exit or invocation id - the owner's call)
index         dev_close_task.py --counts: 1358 scenarios, 10 open, 1348 closed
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

## Still open

- `UX-1451`: wrappers write `$$` from inside `--unshare-pid` and the audit asks the host's `kill(pid, 0)`.
  Measured: a live holder refilled, pool 6 of 3. `UX-1454`'s `surplus` row now names it; the fix waits on the key.

## Deviations and holds recorded in the rows

- Both verifiers held `UX-1452` on a one-half pair check; two mixed-pair cases answer it.
- The blind verifier held `UX-1454` on "once per growth"; the row now says the controller's reading is a
  high-water lower bound, and the broker's exit-time count is the exact one.
- `tools/jobserver/pool.py` grew 40 lines, adopted in its own `sizes:` commit.

## Agents

Ledger rows: `docs/audits/agent-runs.md`, round 179. No implementer, architect or integrator ran: the
session wrote the six rows itself, since each fix was under 30 lines and the probing that found them was
the judgement. Costs are `—`: the notifications carry tokens and wall, not dollars.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| verifier | sonnet | medium | UX-1450, UX-1452..UX-1456 verifier | complete; 6 pass, one weak survivor | — |
| verifier | haiku | high | UX-1450, UX-1452..UX-1456 blind verifier | complete; 4 pass, 2 holds, answered | — |

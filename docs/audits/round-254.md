# Round 254 - the broker's books under a failed read, a late give-back and a dead relay

Run on 2026-12-22 on `claude/project-thread-546gop`, base main `6ac0ecaca`. Ruslan asked for the next batch of robustness
fixes and chose lanes E and J to start (19:11Z); this is lane J. Every repro and fuzzer is in
`/mnt/project-files/laneJ-round-254/`, one directory per breaker pass.

```text
closed        UX-1831 (a failed ledger read decides no byte), UX-2083 (an exit pays no live holder's token), UX-2043 (a
              dead relay's tokens wait for its sandbox)
filed         UX-2730 (a close left pending by an outage takes the next sandbox's live hold, pre-existing), UX-2731 (the
              seeded walk never asks whether a dead holder's token came home)
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## The reading

| pool of 4, the first row's of 3 | main | here |
|---|---|---|
| a give-back whose ledger read failed once | surplus 2 | surplus 0 |
| a holder outlives its element's exit, then gives back | surplus 1 | surplus 0 |
| a relay SIGKILLed under a make's sub-makes, audited | running and free reach 7 | 4 |

The three were one mistake: the broker paid on what it had not read. Each now waits for a row and, for a death, for the
process table, so an uncertain token is out for a while where it used to be paid twice.

## The gates

- **Breaker**: a design pass and four on the built code, `UX-1831`'s `## Attacks`. Highs 2, 0, 1, 0, 0. Pass 3's was in an
  answer to pass 2, a rule that inferred a missing token from five busy looks: removed. The answer to pass 5 had no pass
  after it; it returns that one shape to main's behaviour.
- **Verifiers**: sonnet 5 holds, the blind one fewer, on weakened tests; all answered.
- **Guard-auditor**: 30 of 34 guards can fail; two kept as proxies on purpose, one echo fixed, one tally left.
- **Mutations**: 42 over `broker.py` and `audit.py`, each red.
- **Push gate**: one red once, `4.2.1-nested, 0,1 closed, the sub relay held`: its SIGSTOP at 0.4 s found no relay yet. Round
  242's timed kill, which waits for its target, is the fix, so nothing is filed.
- **Sizes**: `broker.py` and `audit.py` grew past their cells, adopted with `--force`.

## Breaker Lows

- low · `tools/jobserver/broker.py` · identity · wrong-element · one pid holds of two proxies and gives the older back first · `breaker-1/att.py two_wrong`
- low · `tools/jobserver/broker.py` · failed-write · wrong-figure · an EIO over both of the stop's drains, gone by its final read, books parked bytes as surplus · `breaker-1/att.py stop_eio6`
- low · `tools/jobserver/broker.py` · signal · wrong-figure · an interrupt inside `_move` at the stop drops a token · `breaker-1/att2.py int_stop`
- low · `tools/jobserver/broker.py` · ordering · over-pool · a holder whose row lands late is paid at the exit and may hold on · `breaker-2/p2.py late_dies`
- low · `tools/jobserver/audit.py` · identity · slow · a reused `inv` pid holds a dead relay's tokens until it ends · `breaker-2/p4.py inv_reuse`
- low · `tools/jobserver/audit.py` · identity · slow · a relay of another pid namespace that drew from the vault · `breaker-2/p3.py relay_vault_ns`
- low · `tools/jobserver/broker.py` · ordering · slow · after a cut ledger, a living holder that gave back three times hides a dead one with no row · `breaker-2/p3.py restart_flying`
- low · `tools/jobserver/broker.py` · scale · slow · 300 exited elements with a holder each cost 0.363 s a tick · `breaker-3/p8.py scale`
- low · `tools/jobserver/broker.py` · scale · slow · 200 deaths beside 400 released living processes cost one 1.7 s tick · `breaker-4/sc.py`
- low · `tools/jobserver/broker.py` · unrun-mode · slow · without a decisions file, a dead holder's tokens wait for the element's second exit · `breaker-4/q1.py nodec_running`

## Agents

| role | model | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|
| breaker | opus-5-6 | UX-1831 | design pass 1: 2 High, 6 Medium, 4 Low | 152k | 29 | 58.1 m | $1.94 |
| verifier | haiku-5-5 | UX-2043 | blind: acceptance tests pass, holds on weakened tests | 162k | 57 | 12.7 m | $0.39 |
| breaker | opus-5-6 | UX-1831 | pass 2: 0 High, 5 Medium, 5 Low | 159k | 25 | 14 m | $2.18 |
| verifier | sonnet-5-6 | UX-2083 | 5 holds, all answered | 243k | 79 | 37.2 m | $2.62 |
| guard-auditor | haiku-5-5 | UX-2083 | 34 guards: 30 can fail, 2 proxies kept, 2 echoes, 1 fixed | 831k | 62 | 53.4 m | $1.19 |
| breaker | opus-5-6 | UX-2083 | pass 3: 1 High, 6 Medium | 228k | 37 | 43.9 m | $3.08 |
| breaker | opus-5-6 | UX-2083 | pass 4: 0 High, 4 Medium, 1 of them pre-existing | 167k | 28 | 67.3 m | $1.95 |
| breaker | opus-5-6 | UX-2083 | pass 5: 0 High, 1 Medium | 110k | 16 | 3.8 m | $1.08 |
| session | opus-5-6 | UX-1831 | designed, built, answered five breaker passes and closed three rows | 1159k | 295 | 246.9 m | $23.54 |

# Round 308 - compiles go to the farm, and their tokens stay at work here

Run on 2026-12-25 (begun the day before) on `claude/project-thread-65p2b3`, base main `698d477bb`. Stage three of the recc design (rounds 287, 293, 297), as Ruslan
asked: single compiles, sent by recc to a farm.

```text
closed        UX-3182 (an element built here sends its compiles to a farm), UX-2278 (CI runs one such build)
filed         UX-3390 (a peak test reads 15 against 16 now and then); UX-3391..UX-3409 unused
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What it says

`bga capture run --bst-patch jobserver --jobserver-farm N` keeps an element on this host and sends its compiles away. A compile lends its make's token
while it is on the farm and has it back before it ends, so the host's cores stay in use and its pool stays the bound. `giant.bst` with a relayed and a
plain neighbour, 4 vCPUs, a stand-in farm on the same cores ([commands](data/round-297-recc/farm/commands.txt)):

```text
arm                                     reccs at once   compilers here   loans closed
24 farm tokens                                     28                3      386 / 386
the farm stops half way                            27                4      385 / 385     the rest compiled here
a client, then its make, KILLed                    33                4      262 / 262     5 owed, books balanced
the farm without the flag                          20                1      none          no element here
```

It is off by default. With no flag, or no farm in `buildstream.conf`, a build is what it was: the same exit, environment, report keys and ledger rows as main,
read on real builds ([off.txt](data/round-297-recc/farm/off.txt)).

## Checks

- **Breaker**, five passes: five Highs. A farm's fault was kept in the cache as the element's own; the other four were one question, when to let a
  finished compile end with no token. The rule let everyone go, then waited for ever under memory pressure, then beside another program, then added a job
  every 16 s for as long as long compiles ran. Now the wait doubles by each one let go, and every deadlock met ended.
- **Verifier**, three passes: the owner's condition held; guards that stayed green under mutation, a test file red under load, and a CI check that a build
  lending nothing could pass are fixed.
- **Not measured**: a farm on another machine, a speed-up (the farm's compilers shared these cores), and a host whose memory is really exhausted.

## Breaker Lows

- low · `tools/jobserver/lender.py` · ordering · over-pool · `extra` outlives the loans that raised it while one make takes each token back between ticks: 3 jobs over the pool for 3 minutes · `64 s compiles, then short ones, under one make -j4 on a busy host`
- low · `tools/jobserver/lender.py` · capacity · slow · beside a pool of 0 or 1 on a large host one unrelated busy core reads as strained, so six waiting compiles take 4 minutes, not 20 s · `Lender.tick(1.0, (64, 1), ...)`
- low · `tools/jobserver/lender.py` · identity · slow · a leftover `lend.sock.new`, or a second lender in one directory, ends the lending; no capture makes either · `touch lend.sock.new`

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| implementer | opus-5-6 | unknown | UX-3182 | built in four phases, the last three after an attack | 10212k | 361 | 829.2 m | $67.46 |
| implementer | sonnet-5-6 | unknown | UX-2278 | built as its Decision says | 277k | 37 | 31.3 m | $1.42 |
| architect | opus-5-6 | unknown | UX-2278 | shaped: mechanical, one CI step and one check | 102k | 15 | 1.7 m | $0.80 |
| breaker | opus-5-6 | unknown | UX-3182 passes 1, 2 | three Highs, five Mediums, all fixed | 486k | 65 | 205 m | $5.46 |
| breaker | opus-5-6 | unknown | UX-3182 passes 3, 4, 5 | two Highs in the wait of a finished compile, then none | 2134k | 81 | 584 m | $14.11 |
| verifier | opus-5-6 | unknown | UX-3182 | held the owner's condition; 18 of 22 of its mutations were green, all red now | 556k | 35 | 36.3 m | $3.78 |
| verifier | opus-5-6 | unknown | UX-3182 second pass | HOLD: a new test file red 3 of 3 under load, fixed | 227k | 46 | 242.3 m | $2.41 |
| verifier | sonnet-5-6 | unknown | UX-2278 | HOLD: its floor could be met with nothing lent, and nothing asked whether the farm failed; both fixed | 70k | 13 | 6.4 m | $0.37 |
| session | opus-5-6 | unknown | UX-3182, UX-2278 | both closed; the last rule for a waiting compile is the session's | 676k | 104 | 846.4 m | $8.70 |

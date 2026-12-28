# Round 306 - a gate that does not fail what only the host did

Run on 2026-12-24 on `claude/project-thread-70xekt`, base main `ed29a58e3`. Ruslan asked for the fix of `UX-3424`, which the advisor's review
of PR 531 had filed.

```text
closed        UX-3424 (a gate fails builds that changed nothing when the host was slower)
filed, open   UX-3560 (`--allow-cross-host` opens the gates on two hosts, and none of them runs); UX-3561..UX-3579 unused
left          UX-3425: a regression in a few elements still drowns in the total, and now in the gate at 1% too
index         derived: `dev_close_task.py --index` and `--counts` (printed, not committed)
```

## What a reader sees

`bga compare --fail-on-regression` takes out what five or more elements with an unchanged cache key show the machine did, without a
switch. Pairs that changed nothing, a threshold of 5%, failed of 100 (`docs/audits/data/round-298/gate_rates.py`):

```text
                              main     this round
host 15% slower               100      0
the same, =proven              29      0
```

- At the default threshold the gate fails what the verdict beside it calls `regressed`. It says on stderr when it passes a total that is over the limit alone.
- A regression that a faster host hid now fails.
- A rebuild of a project where no cache key moved passes; it failed on any slower host.
- **The price:** a small change passes more often. +25% on five elements of 35, equal hosts, default threshold: 76% failed, now 34%;
  unchanged builds failed in 24%, now in none.
- `--discount-shift=never` gates the total alone, as before.

## Budget raised, for the owner's veto

- The selector's p90 83 to 84 and max 289 to 290, one new guard that names `bga.cli` (`tests/unit/test_the_loop_stays_fast.py`).

## Checks

- **Rules compared**: five, over 72 cells of host, change and threshold (`docs/audits/data/round-306/gate_power.py`). The one taken fails no more
  unchanged builds than the row's own proposal and finds up to four times as many real changes.
- **Verifier**: held the row. A build of which nothing changed still failed, the line for a pass named the wrong number, five mutations survived
  and seven sentences said the old rule. All fixed.
- **Mutations**: 22, all red.
- **Not measured**: real captures from two speeds of one host; the pairs are simulated.

## Agents

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| verifier | sonnet-5-6 | high | UX-3424 | HOLD, all fixed | 146k | 42 | 28.9 m | $1.09 |
| session | opus-5-6 | unknown | UX-3424 | compared five rules, built one, on by default by the owner's choice | 299k | 54 | 34.3 m | $4.91 |

# UX-3040: the report does not say memory kept the pool narrow, or beside which job

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** `UX-2667`'s advisor (round 273) | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_report_says_memory_kept_the_pool_narrow.py`

## Motivation

`UX-2667`: after a lull the pool can stand at 5 of 31 tokens until one element ends, and builds wait. The ledger's row says
`"cause": "rss_over_width", "reason": "rss over width"`: no element, no size. A reader sees a slow build with memory free.

```text
$ python3 narrow.py <the lull case's ledger>
1600 s, widest 31, drained in lulls 26, narrow for 1579 s, longest 1579 s, down to 5
```

## Decomposition

surfaces: `tools/jobserver/controller.py` (the row's reason), `tools/bst_native_build_tracer.py` (the pool's block)
guards: the lull case's ledger gives one line with the element, its job's size, the width and the time; a build with no drain gives none
gap: the cost of the memory limit is in the ledger and in no sentence
track: judgement

## Decision

```text
Route:     The gate keeps, by cause, the element and job each tick's sum was made of. A control row whose cause is the gate's own sum carries
           it as `beside` and `job_bytes`, and `rss_over_width`'s reason names both; a booked ticket carries the pair it was posted with.
           The report sums, from the first withdraw memory made until the pool is that wide again, the ticks memory itself decided:
           `jobserver_pool.memory.narrowed`, and one line on stderr when it is a second or more.
Rejected:  All the time below the widest (`narrow.py`): a pool narrow since the build wants no more is not memory's doing. Builders as the
           bar: the ledger holds none, and stock bst's builders are no pool tokens. A line in `bga analyze`: a contract change for a figure
           the capture has already said.
Files:     tools/jobserver/memory.py, controller.py, ledger.py, bga/disclosure.py, docs/guides/jobserver.md, docs/design/jobserver-protocol.md
Guard:     tests/unit/test_the_report_says_memory_kept_the_pool_narrow.py: the lull on the real controller, stock and patched
Mutation:  every tick counted; the spell never ended; the pair left off the row; the gap uncapped; `memory_psi` left out
Class:     product
Invariant: No line without a token memory took; the time said is never more than memory's own ticks; no pool move changes
Proof:     40 recorded ledgers of round 249 read before the change: a figure where `rss_over_width` withdrew, none elsewhere
```

## Required Fix

The withdraw's reason names the element and the job size its sum used. The report says how long the pool stood under the
builders for it, and beside which element.

## Out of Scope

The gate's sums (`UX-2667`); the guide (`UX-2655`).

## Acceptance Test

The lull case's ledger yields that line, and a ledger with no such drain yields none (container).

## Attacks

The verifier on `22c8001ea` (2026-12-25). Pool behaviour: 1,200 random scripts of 60 ticks, stock, patched and with no gate: rows, gate byte,
tokens and posted cause equal the parent's.

| | attack | answer |
|---|---|---|
| High | a row a sandbox wrote with `job_bytes: 10**400` ends the capture with no report (`OverflowError`) | a count past `2**62` is no count; the row is skipped |
| Medium | `rss_unsettled small.bst` carried `beside: giant.bst` | the pair is kept by cause |
| Medium | "down to 2 from 15" where CPU pressure took 14 to 2, and where two spells were joined | the widths are the longest spell's, and the lowest is on memory's own rows |
| Low | a token taken for a remembered shortage named a small job beside it | the shortage keeps the job that ran in it |
| Low | an escape sequence in a name reached the terminal, in the farm's line too | escaped as the line is said |
| Low | five mutations stayed green | tests added; below |

Again on the fix (`f3da9e7d8`): no High or Medium, the pool's rows the same again. Three Lows, fixed: a refused add named the largest job seen where its
sum doubled the running one; a forged `pool: -5`; an empty name.

The breaker on `f7c5968e6`. Pool decisions: 2,100 random scripts of 80 ticks equal main's in every field but the reason's text; the gate costs at most
1 ms more a tick at 2,000 live elements.

| | attack | answer |
|---|---|---|
| High | 600 s of memory pressure read as 2 s: at pool 0 the row's cause is `pool_floor` | that row is memory's while `psi_mem10` is over the bound |
| Medium | a forged END line with a 4,300-digit peak made each patched tick raise | a peak of `2**62` or more is no peak |
| Low | a 1 MB element name in each row; "0.0 GiB"; widths read as the whole time's | 512 characters; MiB below 1 GiB; "before the longest stretch" |
| Low | the `withdraw` row that opens a stretch is lost with the disk full: no figure | not fixed; the guide says it |

The earlier pass over the farm and `UX-1849` joined filed `UX-3666`.

## Outcome

**Gap, on main.** The lull on the real controller (16 cores, 20 GB, a 6 GB job): each `rss_over_width` row says `rss over width`, and nothing in the
report or on stderr says for how long.

**Close.** The same script (`test_the_lull_gives_one_line...`), stock and patched:

```text
"reason": "rss over width: llvm/giant.bst job 6442450944", "beside": "llvm/giant.bst", "job_bytes": 6442450944
patched  bga: memory kept the pool narrow for 102 s: 15 tokens wide before the longest stretch, 4 at the lowest in it; the longest beside llvm/giant.bst (102 s), whose largest job held 6.0 GiB
stock    the same for 108 s, 1 at the lowest
```

`summarize_narrowed` over the 40 ledgers in `memory-limit-round-249`, 4 cores (recorded before this change, so no element):

```text
a withdraw with a memory cause   25 ledgers: a figure in each; 23 lines, 2 s to 60 s; 2 under a second and silent
none                             15 ledgers: no figure
```

| mutation, `test_the_report_says_memory_kept_the_pool_narrow.py`, 21 tests | failed |
|---|---|
| every tick counts / the spell never ends | 3 / 2 |
| the gap uncapped / time that runs back taken off | 2 / 1 |
| a refused add opens a spell / `memory_psi` opens none | 2 / 2 |
| a count unbounded / a name said raw / no one-second floor | 1 / 1 / 1 |
| the last spell's widths / the lowest of any row / the last row's width | 1 / 1 / 1 |
| the pair off the row / off the ticket / the reason bare | 5 / 1 / 2 |
| the pair kept from an earlier tick / the first element, not the largest | 1 / 2 |
| no pair for `rss_unsettled` / for a held token / for a refused add of a remembered shortage | 2 / 1 / 1 |
| the pair of the last unsettled element / no pair for a running job doubled | 2 / 1 |
| a width below zero / an empty name taken | 1 / 1 |
| `pool_floor` never memory's / always | 2 / 1 |
| peak uncapped / name uncut / no MiB | 1 / 1 / 1 |

**Deviations.** The Required Fix says "under the builders": the ledger holds no builder count, so the bar is the width memory first took from.
Pressure alone (`memory_psi`) names no element, since the kernel's figure is no sum over jobs.

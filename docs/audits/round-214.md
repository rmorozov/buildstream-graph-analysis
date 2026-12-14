# Round 214 - lane C of the jobserver batch: UX-1821, UX-1822, UX-1828, UX-1832, UX-1834, UX-1835, UX-1838 closed; UX-2080..UX-2086 filed

Run on 2026-12-11 on `claude/project-thread-uyx6y5`, base main `ca6573be`, merged in at `2b8da5392`; the lane's design commit is `7f9703678` on `a9a73860`. The closer (`UX-1039`) moved no rows: the seven were moved by their tracks with `--move --round 214` and checked before this step. The gate (`make push-check`) and the push are the session's; this document is written before them.

```text
closed        UX-1821 UX-1822 UX-1828 UX-1832 UX-1834 UX-1835 UX-1838 (seven rows, 🟢 Done in the closed rows)
filed         UX-2080 UX-2081 UX-2082 UX-2083 UX-2084 UX-2085 UX-2086 (the design passes' residuals and the breaker's)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1835`: a stale pid map outranked the acquire row's fifo.
- `UX-1838`: a tagged acquire that read the vault shrank the element's proxy room.
- `UX-1832`: a claim after a deferred exit refunded an untagged host holder twice.
- `UX-1834`: one untagged key on two fifos was refunded twice.
- `UX-1821`: a zombie holder was judged alive.
- `UX-1822`: a holder killed between the controller's stop audit and its final row read live.
- `UX-1828`: the harness never ran a host-pid client on a proxy fifo.

Each row's track notes are in its task file's Outcome; this document does not restate them.

## The design gate

The architect's first pass wrote seven Decisions for the lane, each with `Proof:` (`UX-1904`). The breaker's design passes were run on the Decisions, not on code:

- Pass 1: 11 found, 2 High. One High is new (`UX-1822`, `PoolController._write_final`: a holder that takes after the vault count is judged in two orders); one is pre-existing (main mints one key across two sandboxes into the vault). 7 Medium, 2 Low. Answered in the architect's v2.
- Pass 2 on v2: 0 new High, 4 Medium (P2-1 and P2-4 new; P2-2 and P2-3 pre-existing on main). Answered in v3, which the architect wrote as paste-ready.

The design artefacts are under `/mnt/project-files/laneC-round-214/`: `attacks.md`, `laneC-design-v2.md`, `laneC-protoA-v3.diff`, `laneC-protoBC-v3.diff`, and the breaker's repro folders.

## The cheap breaker

`brk214` ran a cheap pass (medium) on the built code at `2b8da5392`: 0 High, 1 Low new. A partial refund past `PIPE_BUF` whose rest was owed to a trailing zero-token hold kept that hold's FIFO. Fixed in `6a28e9e12` (`UX-1834`, a haiku review fix) with `47a905cc1`'s `_real_last`. Re-attacked on the fix: 0 High, no break; the repro now conserves.

## Verifier holds and their fixes

- Track B (`UX-1821`, `UX-1822`): sonnet verifier passed both rows and held on the sizes; the blind haiku verifier held on the sizes, an unguarded `_vouched` clause, and root cells that mutated the host.
- Track A (`UX-1835`, `UX-1838`, `UX-1832`, `UX-1834`): sonnet verifier passed the four rows with two guard gaps; the blind haiku code pass passed and its Outcome holds.
- Track D (`UX-1828`): sonnet verifier passed, with the seed-271 pin to move; the blind haiku verifier held on guard gaps and undisclosed oracle relaxations, the one hold on this track. Fixed by track D's commits `47e981e4e`, `947413b76` (guards for the vouch draw, the hosts-off walk and three oracle relaxations) and `76a0c9301` (the Outcome names the vouch fault and the oracle relaxations), merged in `82468d29f`. The seed-271 pin moved to 757 in `6cfee18ee` (the session's commit; the readers' skip names `UX-2084`).

The integrator's ten fix commits, between 12:16 and 12:39: `d1fda023a`, `31a83b559`, `180fcba0e`, `8f6dd372f`, `ab24091a8`, `c22ab7db2`, `34accffb9`, `9cc54ac34`, `b16c3ac89`, `7cf0426a0`. Tracks A and B merged in `a89864129` and `a5fa60e3f`.

## Size adoptions for the owner's veto (UX-1372)

From `git log -p --follow tests/quality_reference.json` since `7f9703678`. Each step is the commit that moved the reference.

| file | at `7f9703678` | after | commits |
|---|---|---|---|
| `tools/jobserver/audit.py` | 776 | 779 (`70ff4ebe1`), 832 (`31a83b559`), 841 (`47a905cc1`) | track A (UX-1832), integrator, haiku fix |
| `tools/jobserver/controller.py` | 553 | 561 (`31a83b559`) | integrator |
| `tools/jobserver/broker.py` | 764 | 790 (`54fbb70ae`), 782 (`70ff4ebe1`), 794 (`63eb2ae55`) | track A (UX-1835, UX-1832, UX-1834) |

`duplicate_blocks` and `longest_function` are unchanged on all three files.

## The session's calls

- The broker's final row was not widened.
- `_exited`'s safe-side cost is accepted.
- The pin flips at `359_973` and `359_873` are accepted.

## Guards

No guard-auditor ran separately on this round. Six verifiers (three sonnet, three blind haiku) mutated every new guard, and no second pass was run over them.

## Agents

Each row in `docs/audits/agent-runs.md` (`UX-1908`), priced by `dev_track_cost.py --ledger`. A transcript holds its resumed legs, so a row is one transcript and the task cell names its legs. The transcripts give 20 legs in 14 files; the brief names 21 runs, one more than the 20 legs it lists, and this closer is the one extra run here. The tokens column is the ledger's fresh tokens (input plus cache creation, `UX-710`). runs.md's token figures do not match the ledger's: for the blind track A verifier, runs.md's 196,152 is within 0.6% of the transcript's context high-water (197,243), where the ledger sum is 572,721. The closer and the session were priced before the close commit and read low. The two `<synthetic>` records (the 5-hour limit notice, zero usage) are excluded from their sums; they bill nothing, so the sums are exact.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| breaker | opus-5-5 | high | UX-1904 design passes 1 and 2 (two legs) | pass 1: 11 found, 2 High; pass 2: 0 new High, 4 Medium | 493k | 103 | 48.6 m | $8.67 |
| architect | opus-5-5 | high | lane C Decisions, three legs | 7 Decisions with `Proof:`; v3 paste-ready | 805k | 120 | 94.7 m | $11.82 |
| implementer | sonnet-5-5 | high | UX-1821, UX-1822 (track B) | built and moved Done | 446k | 91 | 45.6 m | $2.67 |
| implementer | sonnet-5-5 | high | UX-1835, UX-1838, UX-1832, UX-1834 (track A) | built and moved Done | 190k | 104 | 52.4 m | $2.49 |
| implementer | sonnet-5-5 | high | UX-1828 (track D), three legs | closed after the blind verifier's hold; review fixes `947413b76`, `76a0c9301` | 1325k | 182 | 192.8 m | $8.86 |
| verifier | sonnet-5-5 | high | UX-1821, UX-1822 | pass both rows; sizes red | 69k | 38 | 10.2 m | $0.56 |
| verifier | haiku-5-5 | high | UX-1821, UX-1822 blind | hold: sizes, unguarded `_vouched` clause, root cells mutate host | 158k | 49 | 12.6 m | $0.36 |
| verifier | sonnet-5-5 | high | UX-1835, UX-1838, UX-1832, UX-1834 | pass four rows; two guard gaps | 143k | 70 | 19.9 m | $1.57 |
| verifier | haiku-5-5 | high | UX-1835, UX-1838, UX-1832, UX-1834 blind | code pass; Outcome holds | 573k | 87 | 37.1 m | $0.84 |
| verifier | sonnet-5-5 | high | UX-1828 | pass; seed-271 pin to move | 81k | 40 | 10.6 m | $0.64 |
| verifier | haiku-5-5 | high | UX-1828 blind | hold: guard gaps, undisclosed oracle relaxations | 119k | 38 | 15.6 m | $0.16 |
| implementer | haiku-5-5 | medium | UX-1834 trailing-zero rest FIFO (review fix) | fixed in `6a28e9e12` | 58k | 24 | 10.2 m | $0.03 |
| integrator | opus-5-5 | high | merge tracks A and B | merged; ten fix commits | 228k | 100 | 34.6 m | $3.77 |
| breaker | opus-5-5 | medium | lane C code, cheap pass and its re-pass (two legs) | 0 High, 1 Low new; re-pass clean | 153k | 33 | 17.8 m | $1.71 |
| closer | haiku-5-5 | medium | round 214 close (`UX-1039`) | estimate; read before the commit | 82k | 27 | 5.6 m | $0.04 |
| session | opus-5-5 | unknown | lane C, design through close | seven closed, seven filed; read before the close commit | 515k | 152 | 386.1 m | $10.83 |

The fourteen transcripts price to $44.15; with the closer and the session, $55.02 at the time of pricing.

## Deviations

- Track D's wall clock includes a 5-hour limit: the notice at 13:43 ended the leg, and the coordinator resumed it at 15:00.
- The filed rows' `Found by:` fields name `lane C architect` and `breaker brk213`, not round 214, so the round-history trailer (`N closed, M filed`) is not written for this row; rounds 210 and 211 are the same.

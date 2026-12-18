# Round 206 - the below-make gate: UX-1853, 1854, 1855, 1857, 1862, 1799, 1912 closed; UX-1797..1798, UX-1853..1859, UX-1910..1911, UX-1914..1919, UX-1926 filed

Run on 2026-12-06 on `round-206`, base `main` `b05a49b2d`, HEAD `3cc4dcb26` at close. One lane of round 206: the
below-make gate, the wrappers lane, with its PR to follow. The steward sequences the merges: #392, then #380, then this
round. The gate (`make push-check`) and the push are the session's; this document is written before them.

Owner decision (Ruslan, via the steward, 2026-12-06 08:53Z): FIFO auth is the default for make >= 4.4 elements
(`UX-1862`), with `UX-1799`'s per-process translation in the make wrapper. Residual: a make before 4.4 exec'd by absolute
path skips the wrapper and stops on `fifo:` (rc 2); that is owned by `UX-1856` (jsgate's constructor rewriting
`MAKEFLAGS`). A static make is residual too.

```text
closed        UX-1853 UX-1854 UX-1855 UX-1857 UX-1862 UX-1799 UX-1912 (seven rows; moved by each task's own commit, in closed/0012.md)
filed         UX-1797 UX-1798 UX-1853..UX-1859 (UX-1856, UX-1858, UX-1859 still open); UX-1910 UX-1911 (breaker's run); UX-1914 (Codex on #392); UX-1915 (brk392g B1); UX-1916..1919 (brk392h, Codex on #392)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1862`: under `--jobserver-auth auto`, a make/autotools element whose make is >= 4.4 gets the FIFO path; a wrapped
  link in a plain recipe holds the pool (width 4, was 1).
- `UX-1799`: the make wrapper hands a make >= 4.4 `fifo:PATH`, and an older one the same FIFO as an fd pair, on every
  exec path; 4.2.1 and 4.3 join a fifo pool of 4 (12 of 25 cells failed before).
- `UX-1853`: `bga-token relay --attach POOL --ctl FD [--done FD]` runs relay_step on a pool make minted: width 1 plus ctl
  `+` bytes; a stop refills width-1 into that pool; ctl EOF sends the tokens home without it. Protocol Version 6.
- `UX-1854`: a make that mints its own pool is fed from ours. Review fix `3cc4dcb26`: a signal-killed make refills
  nothing its children read.
- `UX-1855`: a row names a token of the injected pool, never a copy. Review fix `f3b5c86a7`: the injected pool id reads
  the auth make reads.
- `UX-1857`: the minted pool's books hold under every fault (the seeded walk).
- `UX-1912`: a make that remakes its makefile under the make wrapper runs through the wrapper, not exit 127 (`1a9cd7d51`).

## Breaker

The breaker ran three passes on this lane's diff. Passes 1 and 2 found three issues, fixed in `f3b5c86a7` and
`3cc4dcb26`: an inherited child read taken as a signal, a hang with a crowded fd table, and a silently ungated path.

Pass 3, on `3cc4dcb26`, re-ran all of them and they hold. It found one Medium: a launcher that blocks a fatal signal
before exec fools jsgate's saved-mask rule. `BLOCK=SIGINT` gives running+free 11 under a pool of 4 (3 of 3 runs). `ec71b8fac`
saves the mask at the first seed swallow instead: 6 on 4.4.1 (the UX-1910 class), 4 on 4.3 and 4.2.1. Pass 4, on
`ec71b8fac`, re-ran every earlier hold and attacked the new save point (no swallow, a pool never read, a remade
makefile, a signal before the first swallow); nothing reproduced.

## Filed

- `UX-1797`: a relayed make's plain recipe line gets no pool.
- `UX-1798`: a relay that never answers holds make at close.
- `UX-1853`..`UX-1859`: the below-make gate's rows as designed; `UX-1856`, `UX-1858`, `UX-1859` are still open.
- `UX-1910`: an attached relay returns its tokens while orphans run on copies.
- `UX-1911`: a stopped relay gives its tokens back after the pool's refill.
- `UX-1914`: an unread MAKEFLAGS append leaves the earlier width in the classifier's fold (Codex on #392).
- `UX-1915`: a GNUMAKEFLAGS width is named on 4.2.1, and `-j+8` on 4.3, where make keeps the pool (brk392g B1).
- `UX-1916`..`UX-1919`: #392's second classifier attempt (`c4005670`) misread make's escapes (brk392h H1, M1), hid a
  width the argv resolves (M2), kept a fold an unread assignment replaces (B2, Codex), and missed a reference that
  expands into an option (Codex). #392 ships main's classifier; both attempts are in
  `/mnt/project-files/wrappers-lane-206/classifier-from-392/`. brk392h's L1 (`MAKEFLAGS:::=` on 4.3) is `UX-1913`'s shape.
- `UX-1926`: a relay that starts and exits at once leaves make serial with nothing said (brk398 on #398, Low).

## Note

CI's `ubuntu-latest` is now `ubuntu-26.04` (image 20261129.15.1), whose `/usr/bin/make` is 4.4.1: the three guards
that took the host's make as 4.3 (UX-1854, UX-1855, UX-1857) redded 23 tests and errored 58 on `8f686fa6`. They now
stage a pinned make 4.3 (`jobserver_peak.MAKE_43`, nixos-22.05, glibc 2.34) as they stage 4.2.1 and 4.4.1.

`make push-check`'s touching selector does not pick `tests/unit/test_no_round_number_is_in_code.py` for a
`tools/native_trace/pool_escapes.py` diff, so a round number in its comments reds only on CI (seen on #392).

## Agents

`docs/audits/agent-runs.md`: eighteen rows for round 206. Cells the brief did not give are `unknown`, not estimated.

| role | model | effort | task | outcome | tokens | tool calls | wall |
|---|---|---|---|---|---|---|---|
| verifier | unknown | unknown | `UX-1853` | see `UX-1853`'s Outcome | 115,702 | 45 | 1,308 s |
| implementer | unknown | unknown | `UX-1855` (two runs) | `UX-1855` closed | 145,201 / 176,726 | 82 / 28 | 1,490 s / 1,901 s |
| verifier | unknown | unknown | `UX-1855` | see `UX-1855`'s Outcome | 111,455 | 51 | 702 s |
| verifier | unknown | unknown | `UX-1799` | `UX-1799` closed | 86,797 | 49 | 1,472 s |
| implementer | unknown | unknown | `UX-1854` (four runs, brief's order) | `UX-1854` closed | 235,932 / 316,425 / 348,642 / 67,996 | 102 / 46 / 19 / 57 | 3,511 s / 2,563 s / 1,623 s / 1,921 s |
| verifier | unknown | unknown | `UX-1854` | see `UX-1854`'s Outcome | 144,117 | 58 | 1,668 s |
| implementer | unknown | unknown | `UX-1857` | `UX-1857` closed | 206,913 | 84 | 2,097 s |
| guard-auditor | unknown | unknown | round 206 guards | see the round's guard audit | 61,240 | 7 | 59 s |
| breaker | unknown | unknown | round 206, runs 1-4 | findings in `## Breaker` above | 176,966 / 209,543 / 230,136 / 247,138 | 74 / 20 / 11 / 11 | 1,507 s / 522 s / 381 s / 508 s |
| implementer | unknown | unknown | `UX-1854` pass-3 fix | `ec71b8fac` | 86,225 | 14 | 762 s |
| verifier | sonnet | high | `UX-1857` | pass | 42,263 | 14 | 247 s |

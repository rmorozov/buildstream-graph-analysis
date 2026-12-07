# Round 208 - the recc lane: UX-1808 and UX-1813 closed, UX-1970 closed, UX-1812 open on the owner's reading, UX-1971..UX-1976 filed

Run on 2026-12-06 on `claude/project-thread-pvnvtt`, head `d1c6638bf` when the close began. The lane's rows were
designed first (the architect's Decisions, then a breaker design pass), built by sonnet implementers in worktrees,
checked by verifiers, and attacked by two breaker code passes on UX-1808. The closer moved the rows and wrote the
bookkeeping; the session took the decisions. Nothing is pushed. The gate (`make push-check`) and the push are the
session's; this document is written before them.
The lane's commits were rebuilt on main `c2dfb202` before the push, the `UX-1808` code and its review
fixes squashed into `1f48430d7` (one task, one commit; the Verification Log credits it); shas here are
the pushed ones.

```text
closed        UX-1808 UX-1813 (moved in closed/0013.md); UX-1970 (closed by its own commit, also closed/0013.md)
open          UX-1812 (Not Started: its claim is the owner's reading on CodSpeed x86, Run A; the tool has no in-progress move)
filed         UX-1971 (the pairer, at the design pass); UX-1972..UX-1976 (breaker pass 2)
steward pass  UX-1977..UX-1979 closed, UX-1980..UX-1982 filed (2026-12-07, on the caught-up head 8766f8d6)
second pass   UX-1983..UX-1986 closed, UX-1987..UX-1988 filed (2026-12-07, on 0b57f2dd)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed

- `UX-1808`: the measured half of its Decision, read per element from recc's own tree and statsd file: invocations,
  hits, misses, `-M` and recc CPU, in `report["recc"]`. The potential column waits for `UX-1800` (owner's decision).
- `UX-1813`: a compile in casd's execution pool is flagged `recc-compiled-elsewhere`. The count is
  `metrics.execute_remote`, with `m_only - hits` printed beside it; with metrics off and `m_only > 0` the finding is a
  bound, never a count.
- `UX-1970`: examples/19 (recc cache-only beside casd's remote-apis-socket), closed in its own commit before this round's
  lane ran on it.

## Rule changes exercised

- Design before code (`UX-1904`): the breaker's design pass on `UX-1808` (opus, high) was pasted as `## Attacks` before
  any code was written.
- Pass budget (`UX-1905`): two breaker code passes on `UX-1808`, no more. Pass 1 found 5 Highs, fixed in `1f48430d7`;
  pass 2 (on `d20eb1aa8`) found 0 new Highs. No return to the architect. The breaker ran on `UX-1808` only.
- Models (`UX-1906`): `dev_track_model.py` reads sonnet high for all four Decisions (`UX-1808`, `UX-1812`, `UX-1813`,
  `UX-1970`), and the four implementers ran on it.
- Restores (`UX-1907`): each of `UX-1808`'s ten review fixes names the invariant it restores, in the table's `Restores`
  column.

## Measured facts

recc 1.4.7, from nix (x86_64 store path `/nix/store/7h05jis8vbm397r7nn5w2fs42fd3cp29-buildbox-1.4.7`). Readings in
`/mnt/project-files/recc-lane-2026-12-06/readings.md` §1-5.

1. The metrics file is statsd text that appends one block per invocation: a miss carries `recc.action_cache_miss:1|c`,
   a hit `recc.action_cache_hit:1|c`. Three invocations into one file make 25 lines (§1).
2. A hit's process tree is recc -> `gcc -M` -> `cc1 -E -M` with no compiler proper; a miss adds recc -> `gcc` -> `cc1`
   -> `as` (§2).
3. Without `RECC_CACHE_ONLY`, a compile runs in casd's runner, outside the tree, and the metrics name it
   `execute_remote_with_action_result` (§3, `UX-1813`). A relative casd cache path fails every Execute.
4. Eight parallel recc processes write one 368-369 byte block each, in one `write()`, so blocks do not interleave on a
   local file (§4).
5. Live, `examples/19` through `bga capture run` (verifier, lane head `1f48430d7`, 4 vCPUs, 257 units, `giant_lines` 1800):
   cold, 257 misses and 257 compile runs, compile CPU 28.35 s, recc CPU 11.68 s, deps CPU 3.16 s. Warm, 257 hits and no
   compile run, recc CPU 11.06 s, deps CPU 3.28 s. A full hit avoids about 28.3 s of compile CPU at about 14.3 s of
   cost. recc's own CPU is about 43 ms per invocation, more than the `-M` preprocess (about 13 ms) on these small units
   (§5).

## Decisions taken by the session

- `UX-1808` decoupled from `UX-1800` by the owner: the measured half ships, the potential column waits for `UX-1800`.
  Its closed row keeps the scenario's "potential" wording, as filed.
- The metrics redirect is opt-in: `--recc-metrics redirect`, default `off`, on `bga capture run` and `bga snapshot`.
  Redirecting `RECC_METRICS_FILE` into the bind breaks a build that reads its literal path, so the default leaves recc
  as it was.
- `UX-1813` reads `metrics.execute_remote`, not `m_only - hits`. The breaker's route that counted `m_only - hits` was
  a verifier hold (`UX-1813` Outcome, M4).

## The steward pass on #400 (2026-12-07)

The steward caught #400 up onto main `a31df3c2` (head `8766f8d6`) and ran Codex and the breaker `brk400` on it; the
lane answered with five patches and pushed nothing.

- Codex on #400, two P2s: both are filed rows, answered on their threads and credited in Found by: `UX-1972` (a tag
  naming a metric) and `UX-1973` with `UX-1971` (a shared `build-root` with a reused pid).
- `UX-1977` (Codex on #401): a 400-digit counter raised `OverflowError` out of `write_sidecar`. It is one unparsed line now.
- `UX-1978` (`brk400` High, the same error through `run_traced_build`, with metrics off too): a non-`OSError` from the
  sidecar costs the metrics half, never a later copy-out, and `_naming` notes the file on any error.
- `UX-1979` (`brk400` Medium and Low 4): recc 1.4.7 exits 100 on a metrics file it cannot open, so the shim creates
  the redirected file first and keeps the build's own path when the create is refused. An empty file reads missing.
- Filed: `UX-1980` (a torn `.tmp`), `UX-1981` (negative and non-ASCII digits), `UX-1982` (an odd-named child by fold
  order). Not filed: an O(n) parent scan (about 8 holders per pid in practice) and the shared `.tmp` name (a shared
  `--invocation-log` already clobbers itself).
- Pass budget (`UX-1905`): this is #400's first steward pass with a new High; the breaker re-runs on the fix head.

## The second steward pass on #400 (2026-12-07)

Codex and `brk400b` ran on `0b57f2dd`. `brk400b` found 0 new Highs and confirmed that brk400's F1 and F2 are fixed.

- `UX-1983` (Codex): `recc_arms.py` paired warm and cold repeats by position; it now pairs them by repeat id and
  refuses a warm repeat with no cold one.
- `UX-1984` (`brk400b` Medium): a `MemoryError` from a 16 MiB file of short lines still failed a good build. The
  metrics half now suppresses `Exception` (never `BaseException`), and its parse streams a line at a time: max RSS
  37,912 KB, down from 546,136 KB.
- `UX-1985`: 2**53 + 1 rounded back into UX-1977's float bound; the bound now reads the value's text.
- `UX-1986`: a file with no counter line reads missing, not zeros.
- Filed: `UX-1987` (a symlink at a nonce path moves counts across elements) and `UX-1988` (a bind that fills after the
  probe publishes partial counts). Two suspects are not filed, the chmod or directory swap in the probe-to-open window
  and the umask path: only a sandbox that alters the shared bind can do either, as on base.

## Open

- `UX-1812`: Not Started, and it stays that way. Its claim is the owner's reading on CodSpeed x86 (Run A: jobserver
  alone, recc alone, recc with the jobserver; cold pass then warm pass). The container rehearsal in its Outcome (4
  vCPUs, one repeat) is not that reading. The tool has no in-progress move, so the row is not hand-edited.
- `UX-1971`: a reused pid fuses two processes in the pairer.
- `UX-1972`: a recc tag value that names a metric moves its counters.
- `UX-1973`: a `build-root` override collapses every recc file onto one phantom element.
- `UX-1974`: a failed recc sidecar write publishes the previous capture's counters.
- `UX-1975`: a hostile recc statsd file costs minutes at copy-out.
- `UX-1976`: a foreign row in the recc sidecar loses the whole Plane 2 report.
- `UX-1980`: a failed sidecar write leaves a torn `.tmp`.
- `UX-1981`: recc counters accept a negative value and non-ASCII digits.
- `UX-1982`: an odd-named recc child is kept only when its recc was folded first.
- `UX-1987`: a symlink at a recc nonce path moves counters across elements.
- `UX-1988`: a bind that fills after the probe publishes partial recc counts.

## Deviations

- Tokens. The `## Agents` table below carries the figures the brief gave (the Agent tool's), as round 206 did. The
  ledger's tokens cell is the fresh-token sum the ledger defines (`UX-710`), priced from each transcript, and for the
  long runs it is far higher: `UX-1808`'s implementer reads 1,302,690 fresh tokens and $10.33 against the brief's
  249,787 plus 70,948. The brief's figures match each transcript's context high-water (`UX-1813` 80,845; `UX-1812`
  129,371; `UX-1970` 171,097; `UX-1808` 382,300 with the resume), so the two columns measure different things. Dollars
  come from the transcripts' usage fields, whichever token figure is quoted. Open for the next round.
- `UX-1808` ran as one transcript: the review-fix resume is in the same agent's record, so it is one ledger row, not two.
- The four Decisions' model (sonnet high) is the implementers' and verifiers'. The breakers ran opus at high, and the
  architect opus at high.
- The lane session's row reads low: it was priced before the closer's row and this document, as round 207's did.
- The commit is one commit for the close (rows, `UX-1808` Outcome, ledger, this document, history row, README link), as
  round 207's five rows were. Steps 1 to 6 of fixing guide §7a are one commit here.

## Agents

Tokens are the figures the brief gave (the Agent tool's). Tool calls, wall clock and dollars are the ledger's, derived
from each transcript (`dev_track_cost.py --ledger`). Round 208's ledger rows: 14, total $40.68. Cells the brief did not
give are `unknown`.

| role | model | effort | task | outcome | tokens | tool calls | wall | cost |
|---|---|---|---|---|---|---|---|---|
| architect | opus | high | `UX-1808`, `UX-1813`, `UX-1812`, `UX-1970` (four Decisions) | Decisions written | 104,861 | 32 | 9.1 m | $1.61 |
| breaker | opus | high | `UX-1808` design pass | `## Attacks` pasted before any code | 152,953 | 55 | 11.2 m | $2.84 |
| breaker | opus | high | `UX-1808` code pass 1 | 5 Highs, fixed in `1f48430d7` | 121,034 | 64 | 12.3 m | $2.51 |
| implementer | sonnet | high | `UX-1970` | closed | 173,655 | 140 | 45.3 m | $2.53 |
| implementer | sonnet | high | `UX-1812` | left open (CodSpeed Run A) | 131,504 | 74 | 27.3 m | $1.42 |
| implementer | sonnet | high | `UX-1813` | closed | 82,745 | 49 | 15.4 m | $0.74 |
| verifier | sonnet | high | `UX-1813` | pass; see its Outcome | 47,250 | 26 | 6.7 m | $0.32 |
| implementer | sonnet | high | `UX-1808`, with its review-fix resume | closed | 249,787 + 70,948 | 251 | 114 m | $10.33 |
| verifier | sonnet | high | `UX-1808` live check (examples/19) | 257 units cold and warm | 67,188 | 32 | 4.4 m | $0.41 |
| breaker | opus | high | `UX-1808` code pass 2 | 0 new Highs; 1 Medium answered | 111,717 | 72 | 12.7 m | $2.31 |
| session | opus | unknown | the lane's own session (judgement, integration) | `UX-1808`, `UX-1813` closed; `UX-1812` open | 271k (ledger) | 119 | 154.8 m | $8.01 |
| closer | haiku | medium | round 208 close | this document and the rows | 114k (ledger) | 36 | 4.7 m | $0.13 |
| session | opus | unknown | the steward pass on #400 (from 06:50Z, 2026-12-07) | `UX-1977`..`UX-1979` closed, `UX-1980`..`UX-1982` filed | 171k (ledger) | 84 | 42.7 m | $4.76 |
| session | opus | unknown | the second steward pass on #400 (from 07:48Z) | `UX-1983`..`UX-1986` closed, `UX-1987`..`UX-1988` filed | 47k (ledger) | 42 | 17.3 m | $2.76 |

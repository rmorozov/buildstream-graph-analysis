# UX-1832: a claim after a deferred exit refunds an untagged host holder twice

**Priority:** High | **Status:** 🟢 Done | **Depends on:** `UX-1721` | **Found by:** the steward's deep breaker on PR 397 merged onto main `b05a49b2` (2026-12-06; pre-existing on main) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py`

## Motivation

A dead untagged host-pid holder of e's proxy, absent from the raw log's pid map, is refunded twice when e's next sandbox claims the unclaimed token within one poll: `_claim` drops e from `_deferred`, the audit refunds the holder to the vault (`element` is None), and e's second exit refunds the claimed token again. Vault 5 against pool 4, 20/20 direct and through `Broker.poll`, head and main alike (`/mnt/project-files/steward-breaker-2026-12-04/brk397/claim_double.py`, finding 1).

## Decomposition

surfaces: `_claim`, `_deferred` and the leak audit in `tools/jobserver/broker.py`
guards: the claim within one poll, direct and through poll
gap: UX-1721's deferral does not cover a claim
track: judgement

## Required Fix

A claim keeps the exit's deferral until the holder it may have paid is closed, so one token is refunded once.

## Out of Scope

A tagged or pid-mapped holder (refunded into the proxy; balances already).

## Acceptance Test

`claim_double.py` reads vault 4 of pool 4 in both modes. Mutation: drop e from `_deferred` at the claim again (red).

## Decision

The architect's, 2026-12-11, on main a9a73860, v3 after breaker passes 1 and 2 (brk213: no High open). Prototype diffs: (/mnt/project-files/laneC-round-214/laneC-protoA-v3.diff, /mnt/project-files/laneC-round-214/laneC-protoBC-v3.diff).

**Amended Required Fix:** A dead holder's token drawn from a proxy is paid once: refunded into that proxy only while
its element runs and has never exited, else closed with no refund because an exit pays it; a claim drops the deferral
as today.

**Amended Mutation (Acceptance Test):** the audit refunds a running element's proxy hold to the vault again
(live_owner reads vault 5), and `_exited` is ignored (straddle nodec reads surplus 1).

```text
Route:     the audit walks a dead key's leading runs (UX-1834). `proxy` run: into its element's proxy while that element
           runs and (tagged, or) has never exited; else `closed`, cause sandbox_exit, no refund - its exit (or the
           claiming sandbox's) pays it. `vault`: to the vault. `foreign`: `closed`, cause foreign_fifo, no refund,
           and the walk goes on. `element` (no fifo): as today, except an untagged one whose element has exited is
           closed unrefunded. `_exited` is set in `_close_holders_of`, never cleared. `_claim` unchanged.
Rejected:  the claim keeps the deferral (misses live_owner; holds every dead holder's token for the claiming sandbox's
           life); v1's exit mark (`seq` stood in for "taken before the exit": false for a late row and a run merged
           across it, brk213 #2); refund to the vault with `granted` debited (a second writer of `granted`).
Files:     tools/jobserver/broker.py (`_audit_wrapper_leaks` 439-491, `_close_holders_of` 414, `__init__`);
           tests/unit/test_a_proxy_token_is_refunded_once_by_the_fifo_it_left.py; tests/unit/
           test_each_review_reproduction_replays_under_the_harness.py (359_973: a's proxy 1, final (3,3,0,True); 359_873:
           the vault refund, final balanced True outstanding 0 - each falsified against main's assertions)
Size:      160 (40 product)
Guard:     /mnt/project-files/laneC-round-214/probe/live_owner.py dec|nodec; /mnt/project-files/steward-breaker-2026-12-04/brk397/claim_double.py (direct) and poll; /mnt/project-files/laneC-round-214/rep/straddle.py dec|nodec, each with and
           without `late`; /mnt/project-files/laneC-round-214/rep/misc_latemark.py eio_mark; /mnt/project-files/laneC-round-214/rep/foreign_final.py alone|reuse; /mnt/project-files/laneC-round-214/probe/oldclient_late.py;
           /mnt/project-files/round-202-breaker/brk/defer_double.py dec|nodec|tagged: vault 4 of 4 and surplus 0 in
           every cell, the broker's final balanced True in foreign_final's.
Mutation:  a running proxy hold refunded to the vault: live_owner vault 5 (both); `_exited` ignored: straddle nodec and
           nodec late surplus 1; a foreign run blocks: foreign_final alone balanced False, reuse vault 3 outstanding 2;
           the old-client line dropped: oldclient_late surplus 1 (all measured).
Class:     product (R4)
Invariant: every token that left a FIFO goes back once, to the books of the FIFO it left: vault + proxies + open unpaid
           holds + debt + unsent = pool + uncaught mints; an untagged hold drawn from e's proxy is paid by exactly one
           of an exit of e or a refund into e's proxy during e's first tenure. Walk: tests/jobserver_harness.py as
           UX-1828 extends it; faults: a kill at each park between take and acquire row, drain and close, claim and
           audit; ENOSPC on each append; EIO on the tail read; an unstamped host pid reused across FIFOs; a stale pid
           map. Residual (UX-2086): a SIGINT between the audit's refund write and `settle_run` refunds again on a
           second audit: vault 5 of 4 on 7f9703678 and the lane head (`sigint_audit.py <tree> <dir> vault`).
           Residual (accepted): once e has exited, a dead untagged holder's token is not lent back to e's running
           sandbox before its exit; in decisions mode a claim lends it again, so each later sandbox of e runs one granted
           token short until an expiry or stop - safe side, unmeasured.
Proof:     "could an exit have paid this hold" -> `e in self._exited`, only ever added to, by the broker's stepping
           thread (stop steps only after the join); "is it lent to a live tenure" -> `e in self.running`, same writer;
           "which pool" -> the row's `fifo` (UX-1835).
Split:     track A, commit 3 of 4.
Question:  none
```

## Attacks

Breaker design passes brk213 on the lane's seven Decisions (opus, 2026-12-11; repros in /mnt/project-files/laneC-round-214/rep/). Pass 1: 11 reproduced, 2 High; pass 2 on v2: no new High, 4 Medium; v3 answers both.

### Pass 1 (UX-1904 design pass, 2026-12-11)

Trees: `main` = a9a73860 copied; `protoA` = main + `proto/` broker.py, audit.py; `protoBC` = main + `proto2/`
audit.py, controller.py. Every line is reproduced with real FIFOs, real processes (`sleep`, `setpriv`, `unshare`),
`kill`, forced pid reuse (`ns_last_pid`), a real hidepid=2 `/proc`, and a real 64 KiB pipe. Commands are
`B=scratchpad/brk213; python3 -I $B/rep/<script> $B/<tree> $B/runs <args>`.

**new Highs: 1**

1. **High · two orders · new** — UX-1822 `PoolController._write_final` · a holder takes after the vault count, its
   acquire lands before the tail read, it is dead at the liveness read · *a final row reads balanced only if every
   token the count missed is booked*. Input: `final_order.py <tree> 2`, so the take follows the 2nd `_count_tokens`,
   which is the vault's. Measured: protoBC `balanced True, vault 4, outstanding 0, debt 1`, while the vault then holds
   3. main reads `balanced False`. The fix moves the hold to `debt`, and `vault + outstanding == pool` ignores `debt`.
   The broker's formula has `not debt`; the controller's has not. The architect's harness cell faulted only the first
   park, `_sample_vault`'s ioctl, and read `(False, None, 8, 0, 9)`. Blocks **UX-1822**.
2. **High · identity (one key across two sandboxes of e) · pre-existing (main mints into the vault)** —
   UX-1832/1834 `_paid_through` · a run straddles the mark · *a hold drawn from e's proxy is paid once: by an exit
   or by a refund*. Input: host H takes v0 (vault) and h1 (e#1's proxy). e#1 exits nodec with H alive, so h1 is
   paid and left open behind v0. e restarts, H takes h2 from e#2's proxy, H dies, the audit runs, e#2 exits.
   `straddle.py <tree> nodec`: protoA `vault 4, surplus 1`; the audit refunds h1+h2 as one run into e#2's proxy.
   main `vault 6`. The late variant (`straddle.py <tree> nodec late`) lands h1's row after the mark while e#2 runs:
   protoA `surplus 1`, main `vault 5`. Dec mode: protoA `vault 4, surplus 0` on both variants. The late-mark order is
   no break: the exit's tail read fails twice and h2 is taken before the mark (`misc_latemark.py <tree> eio_mark`:
   protoA `vault 4, surplus 0`). The Proof's "seq <= mark" stands in for "taken before the exit", which is false for
   a row that lands late and for a run that `groupby` merges across the mark. Blocks **UX-1832** (Proof) and
   **UX-1834** (runs are not split at the mark). Direction: split runs at the mark. Then, for a src that has exited
   once, close the hold without a refund: either the running sandbox's exit or the earlier exit pays it, exactly once.
3. **Medium · identity (pid reuse) · new** — UX-1822 liveness read · the holder dies after the stop audit and its pid
   is reused before `_write_final` · *the 1822 Invariant*. `final_reuse.py <tree> stamped`: protoBC
   `balanced True, vault 3, outstanding 1`, while `_restarted(key)` (which `_gone_holders` applies) answers gone.
   The proto calls `_holder_is_gone` alone. With `unstamped` the result is the same and no evidence is available. The
   Proof's "alive at the later read means alive at the count" is false under reuse: alive reads as balanced, which is
   the unsafe side here (unlike UX-1647's audit). Blocks **UX-1822**.
4. **Medium · a mode the guards never run (hidepid) · pre-existing** — UX-1822 · a namespaced holder (its
   invocation alive) is killed before stop, and `/proc` is `hidepid=2` without CAP_SYS_PTRACE · *the 1822
   Invariant*. `unshare -m sh -c "mount -t proc -o hidepid=2 proc /proc && setpriv --bounding-set=-sys_ptrace python3
   -I $B/rep/final_hidden.py $B/<tree> $B/runs"`: protoBC and main both read `balanced True, vault 3, outstanding 1,
   pool 4`. On a plain /proc the stop audit refunds it (`vault 4`). "Cannot tell" is read as alive. The Rejected line
   ("balanced None: the books are known") does not hold for a holder the scan cannot vouch for. Blocks **UX-1822**.
5. **Medium · identity (a FIFO that is neither the vault nor a proxy) · new when tagged, pre-existing untagged** —
   UX-1835 `_source` and UX-1832 rule 5 · a hold on a make's own FIFO dies. Such a hold books when
   `BST_TRACE_JOBSERVER_POOL` is unset: a host client, or an older shim (token.c `book_injected_only`) · *a token is
   returned to the books of the FIFO it left*. `foreign_fifo.py <tree> tagged`: protoA `vault 5 of 4, surplus 0`.
   main routes it to e's proxy and its drain books `surplus 1`. `untagged`: `vault 5` on both trees. `_source`
   treats every non-proxy fifo as the vault, but the vault's identity is known (`_fd_identity(global_fd)`). A foreign
   fifo should close with no refund. Blocks **UX-1835** and **UX-1832**.
6. **Medium · capacity edge (a partial write past PIPE_BUF) · new** — UX-1834 `settle(..., run)` · a refund into a
   proxy with 8292 bytes of room · *every closing row closes a leading run, so the three readers keep one set
   open*. The residual is re-added with `_Open.add`, so it is appended behind the key's later holds, while
   `_closing` re-adds it with `oldest=True`. `short_residual.py <tree>` (a 9000-token run, then 1 vault token): the
   first audit lands 4904 with `shortfall 4096`, and the broker's scope order becomes `[(2, vault), (1, residual)]`.
   After the second audit the broker tail is open `[]` and a fresh `_HolderTail` is open `[(2, 1)]`, the dead
   holder's refunded hold, which stays open forever. Conservation holds (`vault 12000/12000`). main refunds the
   whole scope to the vault: `vault 21000`. Blocks **UX-1834**.
7. **Medium · capacity edge (zero) · pre-existing writer, plus the Decision's new one** — UX-1834 zero-token run ·
   a `closed` row with `tokens 0` whose scope's next hold is non-zero · *readers agree*. `ledger._Pairing` never
   opens a zero-token acquire, ignores `seq`, and closes "at least one", so it closes the next hold hB, which both
   tails keep open as owed. `zero_pairing.py <tree>` (e's exit writes the row, the vault refusal is real at 64
   KiB): main and protoA both give summarize `open 0, audited 1` against the tails' `[2]`. The Decision's rule adds
   a second writer: `zero_run.py protoA running designfix full` gives the same split. As written, the prototype
   stalls (`zero_run.py protoA running`: `vault 1`, hB unrefunded while e runs). Blocks **UX-1834**'s zero-run rule
   as worded. Fold zero-token holds into the next run, never a zero-token row mid-scope.
8. **Medium · two orders (an honest release after its element's exit) · pre-existing** — UX-1828's new host client
   on a proxy · *surplus 0 for honest clients*. `release_after_exit.py <tree> nodec|dec`: `surplus 1` on main and
   protoA in both modes. The exit pays the live holder's token, and its release then reads as a mint. Also
   `claim_orders.py <tree> exit1,expire,claim,release,exit2`: `surplus 1` on both trees. `spawn(element=None,
   via=e)` reaches this, so "0 red at the head" holds only if the oracle exempts it or a lane fixes it. Blocks
   **UX-1828**'s Guard.
9. **Medium · identity (one pid in two namespaces) · pre-existing** — UX-1821 `_is_zombie` · the auditor's `/proc`
   is another pid namespace's, where pid P is a zombie, while host pid P is a live holder · *judged gone only after
   the kernel says it left*. `zombie_ns.py` in `unshare --pid --fork --mount-proc` forces ns-pid P, then
   `unshare -m sh -c "nsenter --pid=/proc/<ns init>/ns/pid -- mount -t proc proc /proc && python3 -I
   $B/rep/foreign_proc.py $B/<tree> $B/runs P"`. On main and protoA, `kill(P,0)` answers, stat reads `Z`, and
   `_holder_is_gone` returns True: `vault 4` while H holds 1 of pool 4. The ENOENT branch never sees it. Guard input:
   `/proc/self` must name `os.getpid()` before any state read. Blocks **UX-1821** (as an Attacks input).
10. **Low · scale · new (the proto deviates from the Decision's "one shared scan")** — UX-1822 ·
    `final_scale.py <tree> 1000`: protoBC runs `1000` namespace scans in 0.18 s at 82 procs; main runs 0. It also
    scans when `broker_owns_audit`, where the verdict is None whatever it reads. Guard input: 1000 namespaced holders,
    one scan. **UX-1822**.
11. **Low · failed write (ENOSPC on a 64 KiB tmpfs) · pre-existing** — `closed` from rule 4 is refused ·
    `unshare -m sh -c "mount -t tmpfs -o size=64k tmpfs $B/tiny && python3 -I $B/rep/misc.py $B/<tree> $B/tiny
    enospc"`: the broker tail is open `[]` and a fresh tail `[1]` on both trees (protoA `vault 4`, main `vault 5`).
    UX-1834's "readers keep one set open" Guard holds only on a ledger that takes every row. **UX-1834** Guard
    scope.

**Suspects (reasoned, not reproduced in production order)**

- A SIGINT between the stop audit's refund write and `settle`, followed by a second `stop()`, refunds twice:
  `sigint_audit.py <tree> vault` gives `vault 5` on both trees. `_Shutdown._stop_each` runs each stop once and
  writes `balanced None, unknown: stop raised`, so no false verdict was reached. The rewritten block (`_put_tokens`,
  then `settle`, then the row) is still not under `_signals_held()`.
- The UX-1822 widening to `Broker._write_final` can flip no verdict, because `balanced` already needs
  `vault == pool and not debt`. A paid hold still open behind a vault run (finding 2's shape, holder alive at the
  stop audit) would be booked as `debt` and overstate it. Not run: the widening is not prototyped.
- UX-1828 (not built): `_next_move` (harness L1707) draws `rng.random()` from the main stream only when
  `client.fifo in self.proxy_of`. A `via=e` host client therefore shifts every later main-stream draw, so "existing
  seeds keep their schedules" fails whenever the second stream fires. The pinned seeds (7362, 10808, 4924, 1009) are
  the inputs. Residual 4 (`_is_gone` keyed by pid) is the oracle input.

**Tried, no break**

- The claim/exit/audit/decisions-restart/stop matrix (`claim_orders.py`, 10 orders, dec): protoA `vault 4, surplus 0`
  in 9, and the 10th is finding 8. main gives `vault 5` in 5 of them.
- Late mark: the exit's tail read fails twice (EIO injected at `_closed_tail`), h2 is taken before the mark: protoA
  `vault 4, surplus 0`.
- Tagged twin on the vault, closed at its element's exit (`misc.py twin`): `vault 3 of 4` on both trees, which is
  Residual 1 as named.
- `_lent_in` on a short landing books `landed` only (finding 6 run: conservation `12000/12000`).
- A mark from another tail generation: `_gone_holders` returns `[]` once `holders.restarts`, so no audit reads a
  stale mark (by reading).
- A claim between the audit's judgement and its write: one stepping thread, and stop audits only after the join
  (by reading).
- 1821 ENOENT for another uid under hidepid=2: this kernel showed root uid-65534 entries with CAP_SYS_PTRACE
  dropped, so the input was not reached (`hidden_zombie.py`).

**Transitions x classes**

| transition | signal | failed write | identity | capacity | scale | mode | orders |
|---|---|---|---|---|---|---|---|
| `_source` attribution (1835) | - | - | 5 | - | - | old rows: by reading | - |
| `_of` count (1838) | - | - | twin, foreign: no break | - | - | - | - |
| audit refund into a proxy or the vault (1832) | suspect | - | 2, 5 | 6 | 6 | nodec/dec | 2, matrix |
| audit `closed` paid/exited (1832) | - | 11 | 2 | 7 | - | - | late row |
| exit mark `_closed_tail` (1834) | - | EIO: no break | 2 | - | - | - | late mark |
| zero-token run (1834) | - | 7 (refused vault) | - | 7 | - | - | - |
| `settle` residual (1834) | - | - | - | 6 | 6 | - | - |
| claim drops the deferral (session call 2) | - | - | - | - | - | dec | matrix: no break |
| `_is_zombie` read (1821) | - | - | 9 | - | - | hidepid: not reached | reap race: architect's |
| controller final liveness (1822) | - | - | 3 | - | 10 | 4 | 1 |
| broker final, widened (session call 1) | - | - | - | - | - | - | suspect |
| harness `via=e` spawn (1828) | - | - | Residual 4 | - | - | - | 8; seed shift: suspect |

Not tried: signals inside the broker thread (they cannot raise there); EPIPE; fd limits; 1000x holders on the
broker audit path.

### Pass 2 (v2 design, 2026-12-11)

Trees, built fresh from the architect's prototypes, which were left unedited: `protoA2` = main + `proto/` v2
(broker.py, audit.py); `protoBC2` = main + `proto2/` v2 (audit.py, controller.py); `protoABC2` = both, with audit.py
merged by patch. Each tree's diff matches laneC-protoA-v2.diff and laneC-protoBC-v2.diff. The v1 repros the
architect cites are copied to `$B/v1rep/`.

**new Highs: 0**

**Pass-1 findings re-run on v2** (`protoABC2` unless named)

| # | repro | v2 | holds? |
|---|---|---|---|
| 1 | `final_order.py 1`, `2`, `3` | False (debt 1), False (debt 1), True (no holder) | yes |
| 2 | `straddle.py nodec`, `nodec late`, `dec`, `dec late` | vault 4, surplus 0, in all four | yes |
| 3 | `final_reuse.py stamped`, `noreuse`, `unstamped` | False, False, True | yes; unstamped is UX-2085 |
| 4 | `final_hidden.py` under hidepid=2, no CAP_SYS_PTRACE | `balanced None`, vault 3, outstanding 1 | yes |
| 5 | `foreign_fifo.py tagged`, `untagged` | vault 4, vault 4 | yes (but see P2-1) |
| 6 | `short_residual.py` | scope order `[(1, residual), (2, vault)]`; broker, fresh tail and summarize all open `[]`; vault 12000/12000 | yes |
| 7 | `zero_pairing.py`; `zero_run.py running`, `exited` | broker tail and fresh tail [1, 2], summarize open 1: they agree; vault 4, vault 4 | yes |
| 8 | `release_after_exit.py nodec`, `dec` | surplus 1, surplus 1 | row UX-2083 |
| 9 | `foreign_proc.py` (a zombie at the holder's pid in a foreign /proc) | vault 3, so H's token is not refunded | yes |
| 10 | `final_scale2.py 1000 own` | 1 scan (main 0) | yes |
| 11 | ENOSPC | not re-run | row UX-2084 |
| v1 family | `v1rep/` claim_double direct; mixed_double x4; pidmap_double x4; defer_double plain and tagged (protoA2) | vault 4 (sum 4), surplus 0, in every cell | yes |

**Findings, worst first**

1. **P2-1 · Medium · identity (a FIFO that is no pool of ours) · new** — UX-1832/1834 `foreign` · a dead holder's hold
   on a make's own FIFO is never closed, and its run blocks every run behind it · *a hold left open is a live
   holder's; the readers keep one set open*. `foreign_final.py <tree> alone` (a controller final row names pool 4):
   protoA2 keeps vault 4, but the broker's final reads `balanced False, outstanding 1`. The foreign hold stays booked
   forever, so `over` makes an honest run unbalanced. `reuse` (an unstamped pid P reads the foreign FIFO and dies,
   then P is reused through `ns_last_pid` by a holder of our vault, which also dies): protoA2 ends at `vault 3 of 4,
   outstanding 2`. The reuser's vault token waits behind the foreign run until the end, and the final books the dead
   token as a live holder's (`debt 0`). main mints in both cells (`vault 5, surplus 1`). The architect's seed does not
   reach this: relay sub-clients book no row, because the relay's child unsets `BST_TRACE_JOBSERVER_LEDGER`
   (token.c L895). A foreign row comes from a client that has the ledger env but not `BST_TRACE_JOBSERVER_POOL`. Fix
   direction: close a foreign run with a `closed` row (no refund, cause naming it) and keep walking. Blocks
   **UX-1832** (Route: "foreign - never, the runs behind wait") and **UX-1834**.
2. **P2-2 · Medium · a mode the guards never run (foreign /proc) · pre-existing (main True); `_vouched` is lane code
   and does not close it** — UX-1822 · a host holder killed and never reaped, read through a /proc of another pid
   namespace · *balanced only if every booked holder was alive, by a read it could vouch for*. Command:
   `unshare -m sh -c "nsenter --pid=/proc/<ns init>/ns/pid -- mount -t proc proc /proc && python3 -I
   $B/rep/final_vouch.py $B/<tree> $B/runs zombie"`. protoBC2 and main both read `balanced True, vault 3,
   outstanding 1`. v2's `_is_zombie` correctly refuses to read (no /proc/self, so it cannot tell), but `_vouched`
   then vouches on `kill(pid, 0)` alone, and a zombie answers that. On our own /proc the stop audit refunds it
   (`vault 4, True`, correct). Fix direction: for a host pid, `_vouched` needs the same /proc check and a non-Z stat,
   else it is unsure. Blocks **UX-1822**.
3. **P2-3 · Medium · identity (an invocation standing for its holder) · pre-existing (main True); `_vouched` vouches
   for it** — UX-1822 · a key with `inv` set and no `pidns`, the holder dead, its sandbox invocation still running at
   stop · *the 1822 Invariant*. `final_vouch.py <tree> inv`: protoBC2 and main both read `balanced True, vault 3,
   outstanding 1`. `_vouched` returns True ("its invocation answered") without looking at the holder, and without
   reading the invocation's own kill result. This is reachable only when a sandbox outlives the controller's stop (a
   killed bst whose bwrap children survive). Fix direction: an `inv` key with no `pidns` is unvouched, so the row
   reads None. Blocks **UX-1822**.
4. **P2-4 · Medium · guard reach (the `_SITES` pause points) · new (test infrastructure)** — UX-1821/1822 `_SITES` ·
   I added the v2 sites to my copy of the table: `_is_zombie` `os.kill` PAUSED, its `os.readlink` and `os.getpid`
   exempt, `_vouched` `os.kill` PAUSED. Then
   `test_the_walk_interleaves_and_faults_every_paused_site` goes red:
   `{('_vouched', 'os.kill'): ['faulted', 'interleaved', 'reached']}`, so that site is never reached in the tier's
   100 seeds. Instrumented over seeds 0-99 (`sites_reach.py`): `_judged_at_read` ran 17 times, `_vouched` 0 times,
   `unsure` 0 times. The walk never reaches the vouched-alive branch or the `_UNVOUCHED` None branch; whatever the
   table says, the walk stays blind there. `_is_zombie`'s second kill is reached, interleaved and faulted (fine).
   The harness passes `readlink("/proc/self")` through to the real OS, so only the scripted `foreign_proc` cell
   guards the /proc/self check. Blocks **UX-1822**'s Files/Guard (`_SITES`: `_vouched`'s kill). It needs a solo walk
   draw that leaves a live or unvouched holder at stop, or a named scripted cell for that site.

**Named rows, reconfirmed** (not counted as findings)

- UX-2081 (a tagged late row while its element runs again): `straddle_tagged.py <tree> nodec late tagged` gives
  surplus 1 on both main and protoA2. dec mode: vault 4, surplus 0.
- UX-2080 (a tagged twin's vault hold closed unpaid at its element's exit): `straddle_tagged.py <tree> nodec x
  tagged` gives vault 3 on both trees; `misc.py twin` gives vault 3.
- UX-2083, UX-2085: see the table above.

**Suspects**

- `_source` kind `element` (a pre-UX-1721 untagged row with no fifo, placed by the pid map) ignores `_exited`. Such
  a hold of e#1 is refunded into e#2's proxy, so it is paid twice. This is the old-client class next to UX-2081.
  Reasoned from protoA2 L130; not run.
- Dec mode cost: after `_exited`, a dead holder's token closed unpaid while e runs is lent again at each claim
  (`granted += unclaimed`). Every later sandbox of e runs one short until an expiry finds none of e live, or until
  stop. This is the safe side and was not measured.

**Tried, no break**

- `_exited` across a decisions restart: `claim_orders.py`, 12 orders on protoA2, including 4 that restart the
  decisions file before e#1's exit (`restart,exit1,...`, `restart,claim,exit1,...`). All 12 give vault 4, proxy 0,
  surplus 0.
- `_vouched` on another uid's host pid, with the auditor lacking CAP_KILL (`setpriv --bounding-set=-kill`,
  `final_other_uid.py`): protoBC2 gives `balanced None` for both a live holder and an unreaped one; main gives True
  for both.
- Zero-token holds riding the next run: `zero_run.py`, `zero_pairing.py` (above).
- The `_SITES` count test before the table update: the one red is the unlisted `('_is_zombie', 'os.kill')`, as the
  architect noted.

**Transitions x classes (v2's new mechanisms)**

| transition | identity | mode | orders | capacity | guard reach |
|---|---|---|---|---|---|
| `_source` foreign | P2-1 (alone, reuse) | POOL unset; relay: unreachable | - | - | - |
| `_exited` closes unpaid | old no-fifo rows: suspect | dec, nodec, restart: no break | 12 orders: no break | - | - |
| `_runs` zero riding | - | - | - | zero: no break | - |
| `settle` rest oldest | - | - | - | partial past PIPE_BUF: no break | - |
| `_is_zombie` /proc/self | foreign /proc: no break | - | - | - | scripted only |
| `_judged_at_read` and `_vouched` | P2-2, P2-3 | other uid: no break | final_order: no break | 1000 holders, 1 scan | P2-4 |
| controller `not debt` | - | - | final_order 1, 2: no break | - | - |

Not tried: signals and fd limits at the new sites; 1000x holders on the broker's `_runs` walk.

## Outcome (round 214, 2026-12-11) — 🟢 Done

**Premise:** held — a dead holder's token was refunded twice (vault 5 of 4) by the audit and an exit; the Required Fix
is the Decision's amended one (pay once: into a running, never-exited proxy, else closed for an exit to pay).

### The gap, measured

```text
$ python3 -I <repro>.py <main 7f9703678> DIR ...                        # RESULT vault (pool 4)
live_owner dec|nodec 5|5 | claim_double direct|poll 5|5 | straddle dec|nodec 6|6, late 5|5 | eio_mark 6
foreign_final alone|reuse: broker final balanced False, vault 5, surplus 1 | oldclient_late surplus 1
defer_double dec|nodec|tagged: vault 4 (UX-1721's, unchanged)
```

Every untagged hold of e's proxy not in the pid map went to the vault: while e ran (live_owner), after a claim, and
across an exit that had already paid it; a foreign run read as the vault's.

### After

```text
$ python3 -I <repro>.py <head> DIR ...
live_owner 4|4 | claim_double 4|4 | straddle 4|4, late 4|4 | eio_mark 4 | oldclient_late vault 4 surplus 0
foreign_final alone|reuse: broker final balanced True, vault 4, outstanding 0, surplus 0 | defer_double 4|4|4
$ python3 -m pytest -n 2 -q <141 touching files + the review replays>
4810 passed, 1 failed (the skip-reason census, a declared reason I then removed: 29 passed on re-run)
```

The audit walks a dead key's leading runs (`Broker._runs`, one `_source` each): a `proxy` run goes into its element's
proxy while it runs and has never exited (`_exited`, set in `_close_holders_of`, never cleared; a tagged hold ignores
it), else `closed` (`sandbox_exit`) with no refund - an exit pays it; `vault` goes to the vault; `foreign` is
`closed` (`foreign_fifo`) and the walk goes on; an untagged `element` run of an exited element is `closed`.
`settle_run` closes exactly a run (`settle` delegates), `_claim` unchanged. 23 cells in the guard file.

### Mutations verified red and reverted (5)

| # | mutation | reddened |
|---|---|---|
| A1 | a running proxy hold refunded to the vault (`element = None`) | `test_a_running_elements_proxy_hold...` both, `..straddling..[dec-*]`: 4 failed, 19 passed |
| A2 | `_exited` ignored (`(own or src not in self._exited)` -> `True`) | `..straddling..[nodec-*]` (surplus 1), `..recovers_after_the_next_grant..`: 3 failed, 20 passed |
| A3 | the foreign close skipped (`kind == "foreign" or` dropped: a foreign run falls through to a refund) | `foreign_fifo` x2, `foreign_run` x2: 4 failed, 19 passed (4 failed, 31 passed at `63eb2ae55`) |
| A4 | the old-client line dropped (`or kind == "element" and not own and src in self._exited`) | `test_an_old_client_row_landing_after_the_exit...`: 1 failed, 22 passed |
| A5 | main's claim path: deferral skip for any kind, no `paid` rule, no proxy refund | `claim_after_a_deferred_exit` both, plus live_owner, straddle, `eio`: 9 failed, 14 passed |

`defer_double`'s nodec cell stays green under every mutation (UX-1721's pin: no shim, no deferral); `paid = False`
reddens its dec and tagged cells (9 failed, 14 passed).
`test_a_zero_token_hold_ahead_of_a_vault_hold_blocks_nothing[exited]` and `defer_double[nodec]` are pins, not guards:
no single mutation reddens them.
A3 as first written (`continue` -> `break` after the foreign close) reads 23 passed here, 35 at `63eb2ae55`: no cell
has a run behind a foreign one. The Acceptance's original Mutation (drop e from `_deferred` at the claim) cannot
redden: `_claim` still discards it (broker.py:608, base :578) and a `proxy` run's route reads `_exited`; the Amended
Mutation stands. A tagged proxy hold of an exited element is `closed` `sandbox_exit` at the audit, per the Route's
"(tagged, or)" (dec: no row at `84c5fd697`); it balances: `defer_double[tagged]` vault 4.

### Attribution, measured

`63eb2ae55`'s guard file on each commit's tools (`-n 0`): 7f9703678 7 passed · UX-1835 `54fbb70ae` 19 · UX-1838
`84c5fd697` 21 · this `70ff4ebe1` 32 · UX-1834 `63eb2ae55` 35. claim_double (`claim_after_a_deferred_exit` x2) and
live_owner (`running_elements_proxy_hold` x2) turn green at UX-1835's diff, not this one. This row's own guards, red
at `84c5fd697` and green here: straddle x3 (`dec-False`, `nodec-*`), `recovers_after_the_next_grant`,
`foreign_run[True]`, `old_client_row`; the six mixed cells UX-1834 names turn green here too.

### Deviation from the Required Fix

`settle_run` (audit.py) lands here, not in UX-1834: 1832's straddle key mixes a vault and a proxy run, which only a
run-wide settle closes. The pins `359_973`/`359_873` flipped in UX-1835's commit, which is what moves them.

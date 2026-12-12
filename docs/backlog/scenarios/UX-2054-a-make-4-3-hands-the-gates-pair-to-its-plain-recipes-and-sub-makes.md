# UX-2054: a make 4.3 hands the gate's pair to its plain recipes and sub-makes

**Priority:** High | **Status:** 🟢 Done | **Depends on:** UX-1856 | **Found by:** round 213 CI on ubuntu-latest 26.04 (/usr/bin/make is 4.4.1), architect arch-43 and breaker break-2054 2026-12-12 | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py, tests/unit/test_a_minted_pools_books_hold_under_every_fault.py

## Motivation

UX-1856's J3 says no fd of the rewrite reaches a plain recipe. Its `[4.3]` cells ran `/usr/bin/make`. That was
Debian's patched 4.3 on Ubuntu 24.04, and it is 4.4.1 on 26.04. Pinned to upstream 4.3 (`jobserver_peak.MAKE_43`),
6 cells redden: a plain recipe holds fd 900, the gate's O_RDWR description of the pool FIFO.

This is make's own property, not the gate's. Measured without the gate, in the fds above 2 a recipe shell holds
(scratchpad `arch-43/exp`):

| make | plain recipe, `-j2` master | plain recipe, `+$(MAKE)` sub-make | plain recipe, `900,900` given |
|---|---|---|---|
| upstream 4.2.1 | none | none | none |
| upstream 4.3 (`MAKE_43`) | none | 3, 4 (its own pipe) | 900 |
| Ubuntu 4.3-4.1build2 | none | none | none |
| upstream 4.4.1 | none | none | none |

The source of the difference:

- 4.3 `posixos.c:94-95`: `jobserver_setup` marks the master's pipe not-inherited.
- 4.3 `posixos.c:114-149`: `jobserver_parse_auth` does not, so a client's fds stay inheritable.
- 4.3 `posixos.c:216-233`: `pre_child(1)` and `post_child(1)` turn inheritance on only around a recursive child.
  `job.c:1458/1464` call them around each child, and `main.c:2457` calls `pre_child(1)` before the re-exec.
- 4.2.1 `posixos.c:181-209` does the inverse: it sets CLOEXEC around each plain child and leaves inheritance on
  otherwise.
- 4.4's `jobserver_parse_auth` calls `fd_noinherit` on both fds (SV 58232).
- Debian make-dfsg 4.3-4 cherry-picked that fix ("[SV 58232] Disable inheritance of jobserver FDs for recursive make",
  `/usr/share/doc/make/changelog.Debian.gz`). That is why Ubuntu's 4.3 is clean.

J1 and J2 hold: fd 900 is a description of the same pool whose path a 4.4.1 parent's plain recipe already sees as
`fifo:`. A tool that reads from it takes tokens from the pool, so it can lose one but never mint one. J3 does not hold.

## Decomposition

surfaces: jsgate.c's constructor (tools/jobserver/client/jsgate.c)
input classes: make 4.2.1, upstream 4.3, Ubuntu 4.3, 4.4.1; fifo: auth, numeric auth, /proc/self/fd/N auth; width on argv or not; plain line, `+$(MAKE)`, re-exec, `$(shell)`
journey: extends UX-1856's pre-4.4 pool join (the gate below make)
guards: the pinned-4.3 cells of the pre-4.4 file and the fd check in the minted-pool walk
track: mechanical - one track on the Decision below

## Required Fix

jsgate does by hand what SV 58232 does in make: for each 4.2-4.3 image it sets FD_CLOEXEC on every fd that its auth
names, unless make will need to pass that fd to a child. The guard's 4.3 cells run the pinned upstream 4.3.

## Decision

```text
Route:     After jsgate's constructor reads g_named (jsgate.c:507-511), and before the token check, a 4.2-4.3 image
           ((image & 7) == 3; image_scan runs here when the fifo branch did not) sets FD_CLOEXEC on each named fd
           above 2 in two cases:
           - the image is 4.3 (new bit 8, ".EXTRA_PREREQS": 4.2.1 0, 4.3 1, Ubuntu 4.3 1; 4.4.1 never gets here).
             make parses the fd, and 4.3's pre_child(1) opens it for `+` children and the re-exec alone;
           - its argv sets a width (may_set_width, read once for both uses). With a width, neither 4.2.1
             (main.c:1618-1638) nor 4.3 (main.c:1598-1621) parses the auth, and jobserver_clear closes only parsed
             fds, so nothing in make ever reads the named fds.
           A 4.2.1 with no width keeps them inheritable. It has no inherit step for `+` children, and it sets
           CLOEXEC around plain ones itself. to_pair is unchanged: on 4.3 its clear at :378 is reversed by the same
           constructor.
Rejected:  - Route (a), where to_pair skips the clear on 4.3: breaker Highs 1 and 2. A 4.3 sub-make and a 4.3 re-exec
             get `900,900`, to_pair never runs, and their plain recipes hold 900.
           - Narrowing J3 to "no worse than make's own pipe": it trades a 14-line mechanism for a weaker invariant.
             It is also false against a 4.3 master, which leaks nothing (table).
           - CLOEXEC on 4.2.1 with no width: 4.2.1 never re-opens inheritance, so a `+` sub-make loses the pair
             ("jobserver unavailable", -j1).
           - Interposing fork or exec to classify children as recursive: make already knows which are, and it
             would be a new hook surface (UX-1905).
Files:     tools/jobserver/client/jsgate.c: MARKS gains ".EXTRA_PREREQS"; image_scan's `m < 3` becomes 4; the gate
             check `image == 3` becomes `(image & 7) == 3`; the new block; header :16-21.
           tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py: ABSOLUTE["4.3"] becomes
             pinned_make(MAKE_43), and the docstring changes. New cells:
             - a `+$(MAKE)` sub-make on 4.3 and on 4.2.1, with plain lines before and after the `+` line
               (.NOTPARALLEL);
             - a remade makefile with no width on 4.3;
             - a `+$(MAKE) -j2` sub-make on both versions;
             - `$(shell)` on 4.3;
             - STAND_IN rows with .EXTRA_PREREQS that read fcntl(N, F_GETFD) under a numeric auth N,N, for N=900
               and N=1.
           tests/unit/test_a_minted_pools_books_hold_under_every_fault.py: each job lists its fds. At quiescence no
             plain job holds a description of the vault or of make's pool, less L (UX-1910).
Size:      ~80 (C ~14, the path test ~50, the walk ~15)
Guard:     - Every [4.3] cell on the pinned upstream 4.3 ends rc 0 with held == [].
           - The sub-make, re-exec and width-sub-make cells hold no named fd in any plain line.
           - The 4.2.1 `+$(MAKE)` cell has no "jobserver unavailable".
           - Stand-ins: N=900 reads 1, N=1 reads 0.
           - (P2-1) Only named fds that are one FIFO (token.c's trust rule) are marked, and with R == W only an
             O_RDWR one (verifier HOLD-1; a pipe end never is): a stale `5,5` naming a log file or a pipe to one
             under a width ends rc 0 (t11). (P2-2) On 4.2.1 only an argv read whole that sets a width counts.
           - In the walk, no plain job holds the pool in any seed.
Mutation:  - Drop the 4.3 bit (the clear stays): the [4.3] rewrite cells, the sub-make, re-exec and 900 stand-in redden.
           - Leave the gate check `image == 3`: 4.3 reads 11 and is not rewritten; the [4.3] cells end rc 2.
           - Leave `m < 3`: bit 8 is never set, as in the first mutation.
           - Drop the width term: the [4.2.1] `+$(MAKE) -j2` cell reddens.
           - Apply CLOEXEC to 4.2.1 with no width: the 4.2.1 `+$(MAKE)` cell reddens.
           - Drop `> 2`: the N=1 stand-in reddens.
           - (P2-5) Keep bit 8 but run the block only after to_pair: the sub-make and re-exec cells redden.
           - (P2-1) Drop the trust rule: the stale `5,5` log-fd cell (t11) ends rc 2.
           - (P2-2) Read a doubted argv as a width on 4.2.1: the 4.2.1 argv-past-the-read sub-make cell says
             "jobserver unavailable".
Class:     product (J3 on upstream make 4.3, the version CI's 26.04 image no longer ships)
Invariant: J3, restated:
           - 4.3: no fd an auth word names reaches a child make does not mark recursive.
           - 4.2.1: none reaches a recipe line make does not mark recursive. Residual: its `$(shell)`, as with its
             own pipe.
           J1 and J2 are untouched; the change sets flags only, and no read or write path moves.
           Seeded walk: UX-1857's (`test_a_minted_pools_books_hold_under_every_fault.py`, 4.3 and 4.4.1 under
           jsgate.so) gains the fd check at quiescence. That covers its existing faults, among them a remade makefile
           (re-exec), a nested mint, SIGKILL of the relay or make in each window, and EFBIG on an append.
Proof:     "Does this child hold named fd N": N's FD_CLOEXEC bit in make's own process, which runs one thread.
           - The gate's constructor sets the bit before main.
           - 4.3 changes it after that only in pre_child(1)/post_child(1). They bracket the fork of a recursive
             child (job.c:1458-1464) and the re-exec (main.c:2457).
           - 4.2.1 changes it only in pre_child(0)/post_child(0), around a plain child.
           - With a width, neither version touches it.
           - `$(shell)` calls neither (function.c 4.2.1:1789, 4.3:1790). On 4.3 the bit stays set; on 4.2.1 it
             stays clear (the residual).
           - hook.c has no F_SETFD. The gate's other F_SETFD calls (:585, :730, :993) touch other fds.
           - from_mark's g_par is re-dup'd O_CLOEXEC by high().
           "Is this image 4.3": its own main object's strings, read by image_scan in its own process.
Split:     one track. dev_track_model.py reads sonnet high: jsgate.c is not in CONCURRENT, and Size is over 20.
           UX-1856's lane B ran opus medium, so the session may raise it.
Question:  none
```

## Out of Scope

- **A 4.2.1 `$(shell)` child holds the pair.** 4.2.1 does the same with its own pipe in a sub-make: `$(shell)` showed
  `3=pipe 4=pipe` under 4.2.1 and upstream 4.3, and none under Ubuntu's 4.3 (scratchpad `arch-43/exp/shsub.mk`).
  Fixing it needs CLOEXEC by default on 4.2.1 plus an inherit step that 4.2.1 lacks: an exec interposition that
  decides which children are recursive. That is a different mechanism and a new surface, not this row's 14 lines.
  File it as its own row: "a make 4.2.1's `$(shell)` child holds the gate's pair, as it holds make's own pipe".
- **On a 4.2.1 the gate doubts, the pair stays inheritable** (breaker P2-2). A 4.2.1 whose argv the gate cannot read
  (past its read, or no /proc) is not marked: its `+` children keep the pair and its width, and a plain child that
  4.2.1 does not mark itself keeps the base's leak. Doubt never costs width.
- **A stale `5,5` naming a caller's FIFO opened O_RDWR** (`5<>logfifo`) is marked and fails under a width (EBADF on
  4.2.1/4.3): it cannot be told from a real vault, which is an O_RDWR FIFO. Declined as a residual. Two write ends of
  one pipe (`3,4`) and the relay taking a caller's pipe as its vault are UX-2059's.
- A static make loads no preload; it stays UX-1856's residual.
- **Breaker P2-3, pre-existing: `make MAKEFLAGS=-j2` on a 4.2.1's argv.** The sub-make becomes its own -j2 master and
  its plain lines hold 900. It is UX-1856's width escape, filed at close.
- **Breaker P2-4, a residual of J3: the `fifo:/proc/self/fd/700` source on 4.2/4.3.** After the rewrite it reaches
  every plain line unnamed. Lose-not-mint holds, and the relay's offer to descendants (token.c:987) is UX-1942's
  contract. Filed at close.

## Acceptance Test

`python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py -q` is green on a host whose
`/usr/bin/make` is 4.4.1, with every `[4.3]` cell on `MAKE_43`. Each mutation in the Decision reddens the cells it
names. `test_a_minted_pools_books_hold_under_every_fault.py` is green with the fd check, and reddens under the first
mutation.

## Attacks

### Pass 1, on route (a) (to_pair skips the clear on 4.3)

Breaker design pass (UX-1904) on f4a6f7e54. The prototypes are in
`/tmp/claude-0/-home-user/77207cd5-b00e-52da-9826-7c4e1348de35/scratchpad/break-2054/`:

- jsgate built from head, a (route a), slip (bit 8 added, gate left at `image == 3`), force (route a on every
  image) and a2 (a, plus constructor CLOEXEC on the named fds of a 4.3 with a numeric auth and no width);
- the harness, `run.sh`, which runs a gated client make under MAKELEVEL=1, a `fifo:` pool of 3 and no BGA_TOKEN;
- inputs `t1`-`t6`.

Counts: 2 High, 2 Medium, 1 Low.

1. **High, reproduced.** A 4.3 sub-make's plain recipe still holds fd 900 under route (a). The parent's
   `pre_child(1)` cleared CLOEXEC for the `+` child, and 4.3's `jobserver_parse_auth` never sets it again (`t1`,
   `t5`: `a 4.3 subplain: 900=pool`).
2. **High, reproduced.** A 4.3 re-exec (remade makefile) has the auth `900,900`, so to_pair never runs, and its plain
   recipe holds 900 (`t3`: `a 4.3 plain-restarted: 900=pool`).
   - a2 closes both: `a2 4.3` on `t1`, `t3`, `t5` and `t6` holds no named fd in any plain line, `$(shell)`
     included. 3 tokens are left and every run ends rc 0. Recorded in `arch-43/a2-matrix.txt`.
3. **Medium.** The gate check must become `(image & 7) == 3`, and image_scan's loop bound must become 4. Otherwise
   4.3 reads 11, is not rewritten, and stops on `fifo:` (slip: rc 2). The guard must run 4.3 and assert rc 0.
4. **Medium, reproduced, pre-existing.** A 4.2.1 `$(shell)` child holds fd 900 (`t1`: `head 4.2.1 shellfn:
   900=pool`, the same under a and a2). Either restate J3 as recipes only, or fix 4.2.1 too. Taken: J3 is restated
   and the case is Out of Scope with a filed row.
5. **Low.** A J3 guard must run its plain line before any `+` line. After a `+` child, `post_child(1)` sets CLOEXEC
   again, so a plain line that runs later passes whatever the gate does (`t5`: `plain-after-sub:` clean under head).

The architect's additions, measured on a2 (`arch-43/bt/t7`, `arch-43/exp/wtop.mk`):

6. **A `+$(MAKE) -j2` sub-make's plain recipes hold the parent's pair under head and under a2, on 4.3 and 4.2.1.**
   Without the gate, the same happens to make's own pipe on 4.2.1, upstream 4.3 and Ubuntu's 4.3, and not on 4.4.1.
   With a width, make never parses the auth, so the Decision's width term sets CLOEXEC there.
7. **An auth naming fd 0-2.** SV 58232's `fd_noinherit` would take stdin or stdout from every child. The Decision
   floors the named fds at 3, and a stand-in cell holds it.

### Pass 2 (breaker, on the revised Decision): 0 High

Prototype `jsgate-b.c`; harnesses `run.sh`, `run2.sh`, `run700.sh` in the breaker's scratch `break-2054/`.
Highs 1-2 of pass 1 are closed: 4.3 and Ubuntu 4.3 on t1, t3, t4, t5, t6 and t9 leave no named fd in any
plain line, rc 0, 3 of 3 tokens back; 4.4.1 identical to head.

| # | Sev | Finding | Session's call |
|---|---|---|---|
| P2-1 | Medium | A width closes a stale auth's fd the caller opened for its recipes (`--jobserver-auth=5,5`, fd 5 a log): rc 2 on 4.2.1/4.3 where head is rc 0 | **Narrow:** act only on a named fd that passes token.c's trust rule (a FIFO, read and write ends the same inode); guard cell: t11 rc 0 |
| P2-2 | Medium | On 4.2.1 an argv past the gate's read (2000 goals, 154 KiB) is treated as width, and its `+` child runs -j1 | **Doubt leaves it:** on 4.2.1 an unreadable argv keeps the fds inheritable (the base's leak, never lost width - J5'); 4.3 needs no argv |
| P2-3 | Medium, pre-existing | `make MAKEFLAGS=-j2` on argv under 4.2.1: the sub-make becomes its own -j2 master and its plain lines hold 900 | Out of Scope: UX-1856's width escape, filed at close |
| P2-4 | Medium, pre-existing | On 4.2/4.3 the `fifo:/proc/self/fd/700` source reaches every plain line unnamed after the rewrite | Residual of J3, filed at close: lose-not-mint holds and the relay's offer to descendants (token.c:987) is UX-1942's contract |
| P2-5 | Low | No mutation keeps bit 8 but applies the block only after `to_pair` | Add that row; the sub-make (t1 subplain) and re-exec (t3) cells must redden |

## Outcome (round 213, 2026-12-12)

**Gap measured.** Container, 4 cores, Python 3.13.18, `/usr/bin/make` Ubuntu 4.3-4.1build2; `[4.3]` on
`pinned_make(MAKE_43)`. The new files, with `jsgate.c` at `caa582df0`:

```text
# pytest -n 4 tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py
FAILED width_on_argv[-- -j4|--eval|--include-dir -j4|-I -j4|-l4 - 4.3]       # 5 rewrite cells: held ['900']
FAILED the_pair_takes_the_first_free_fd_past_the_inherited_ones[4.3]       # Motivation's 6
FAILED no_plain_line[$(shell)-4.3] [+$(MAKE)-4.3] [+$(MAKE) -j2-4.2.1] [+$(MAKE) -j2-4.3] [remade-4.3]
FAILED a_4_3_stand_in_marks_a_named_fd_noinherit_only_above_2[900-1]
12 failed, 149 passed in 45.32s
# pytest -n 4 tests/unit/test_a_minted_pools_books_hold_under_every_fault.py
48 failed, 142 passed in 70.79s              # every 4.3 seed: its plain jobs hold the vault's fd
```

**Close measured.** Same host, this commit:

```text
# the Acceptance Test verbatim (host make 4.3, not 4.4.1; [4.3] runs MAKE_43 either way)
python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py -q
161 passed in 121.49s (0:02:01)
walk, -n 4: 190 passed in 70.64s
tests/unit/test_a_prebuilt_preload_links_no_libc.py: 19 passed in 11.10s   # no new libc name
# dev_touching.py --base caa582df0 --list, 90 files, -n 2: 3 failed, 4314 passed, 5 skipped in 745.57s
#   1 environmental (docs/audits/mutation.md, gitignored, copied in: 8 passed); 2 below, fixed: 2 passed
```

`test_recipes_and_the_relay_hold_only_their_own_fds` (UX-1910) asserted a gated 4.3's recipes hold exactly plain's
fds plus L; plain's `-j8` sub-make leaks the 4.3 parent's pipe (fds 4, 5), the gate now does not, so it reads a
subset: no fd but L that plain's lacks.

| Mutation (jsgate.c) | Red (path file unless named) |
|---|---|
| drop the 4.3 bit, `(image & 8)` -> `0` | 10: the 6 above, `$(shell)`, `+$(MAKE)`, `remade` on 4.3, stand-in 900 |
| gate left `image == 3` | 13: the 10 less the stand-in, plus absolute 4.3, `MAKEFLAGS=-j8`, forced-width remake (rc 2) |
| image_scan left `m < 3` | the same 10 as the first row |
| drop the width term | 1: `+$(MAKE) -j2`-4.2.1 |
| CLOEXEC on 4.2.1 with no width | 3: `the_rewrites_fd_reaches_a_sub_make_4_2_1_runs`, stand-in `--eval`, past-the-read 4.2.1 |
| drop `> 2` | 1: stand-in N=1 |
| (P2-5) block run only after to_pair | 5: `+$(MAKE)`-4.3, `+$(MAKE) -j2` both, `remade`-4.3, stand-in 900 |
| (P2-1) drop the trust rule | 1: `a_stale_auth_naming_a_log_fd_keeps_it_under_a_width[file]` (rc 2) |
| (HOLD-1) drop the R == W O_RDWR term | 1 of 162: the stale cell `[pipe]`; `> 2` still reddens only stand-in N=1 |
| (HOLD-2) the gate dups a named fd to 950 | `recipes_and_the_relay_hold_only_their_own_fds` both: "not L alone" |
| (P2-2) doubt read as a width | 1: past-the-read 4.2.1 ("jobserver unavailable") |
| drop the `fcntl` call | walk: 48 failed, every 4.3 seed |

Every mutation reverted from the scratch copy: 161 and 190 passed; after the review fixes the four files, 476 passed.

Deviation: (1) the walk stays green under the first mutation, against the Acceptance Test: every walk make carries
`-j8`, so the width term marks the fds whichever bit is dropped; it reddens only with the whole block gone (last row).
(2) The walk's fd check exempts make's pipe in the 4.3 `wrap` seeds: `relay 4 --` hands its child the top 4.3's
own pool pipe, unnamed (`--jobserver-auth=6,7`, jobs hold 3 and 5), red with and without this change - a token.c
residual like P2-4, filed as UX-2058. (3) No mutation reddens `no_plain_line[+$(MAKE)-4.2.1]`: 4.2.1 sets CLOEXEC
itself before each plain child (pre_child(0)) and clears it after, so its `+` child gets the pair whatever the gate
does. The CLOEXEC-on-4.2.1 row is held by `the_rewrites_fd_reaches_a_sub_make_4_2_1_runs` and past-the-read 4.2.1.

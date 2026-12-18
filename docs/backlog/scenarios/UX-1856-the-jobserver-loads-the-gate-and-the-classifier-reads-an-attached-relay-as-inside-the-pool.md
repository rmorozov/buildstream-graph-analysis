# UX-1856: the jobserver loads the gate, and the classifier reads an attached relay as inside the pool

**Priority:** High | **Status:** 🟢 Done | **Depends on:** #380 merged, UX-1853, UX-1854, UX-1855 | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py, tests/unit/test_the_preflight_names_each_pilot_hazard_once.py, tests/unit/test_a_prebuilt_preload_links_no_libc.py (track B; track A adds its own), tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py (Codex on #417)

## Motivation

With `UX-1853..1855` in place the gate still runs nowhere: the shim's `LD_PRELOAD` holds `hook.so` alone, and
`pool_escapes.py` names every minted pool an escape, including one the gate fed.

## Decomposition

surfaces: `tools/native_trace/bwrap_shim.py`, `tools/native_trace/pool_escapes.py`, `docs/guides/jobserver.md`, the
protocol page
guards: an element whose Makefile forces `-j8`; `--jobserver off`
gap: the gate is built but not loaded; the classifier has no attach row
track: judgement - after #380's breaker pass, so a breaker failure names one preload

## Decision

```text
Route:     (revised after design passes 1 and 2.)
           The tracer chooses whether to build the gate: it builds bind/jsgate.so unless BST_TRACE_JSGATE=off.
           The shim loads the gate only when its own words show a booked pool.
           Every attach relay that fed make's pool from a vault writes one zero-token `attached` row. The row names
           the make image the relay served.
           pool_escapes reads a relay's pool as inside only below the process its row names.
           Steps:
           (1) build_shim_argv computes `element` and `_jobserver_injection(...)` first, above `injected`.
               - The LD_PRELOAD value at bwrap_shim.py:831 (`preload_so,` today) becomes
                 `preload_list(preload_so, bind_dst, gated)`, a new 4-line function beside `_pool_env`.
               - Its return line, `f"{preload_so} {bind_dst}/jsgate.so"` (else `preload_so`), is the one line lane F
                 (UX-2018) edits.
               - `gated` holds when three things hold: the words `--setenv` BGA_TOKEN; they `--setenv`
                 BST_TRACE_JOBSERVER_POOL; and bind_src/jsgate.so is a file.
               - The order is hook first. The last preload's constructor runs first, so the hook's START reads the
                 gate's rewrite.
           (2) The tracer reads BST_TRACE_JSGATE: unset builds the gate (compile_jsgate(bind_dir), beside
               compile_token); `off` skips it; any other value raises TraceError naming that value. The variable is
               popped from bst's env.
           (3) The gate passes the relay `BGA_JSGATE_MAKE=<pid>:<start>:<t>[:<r>,<w>]`, set only in relay_env's copy
               (any inherited value is stripped).
               - start: its /proc/self/stat start, read with raw syscalls as hook.c's UX-1864 reader does.
               - t: its constructor's CLOCK_MONOTONIC ns.
               - r,w: the frozen pipe's fds, which are the word make writes for it. A fifo has none.
               - With no start, the variable is unset.
               attach_main writes `attached` (tokens 0; `subpool`, final `width`, `make`) before it closes done. It
               writes on the stop, ctl-EOF and signal paths alike, and only when r.vault >= 0. A refused append is
               silent.
           (4) pool_escapes drops the global subpools map: every subpool is bound to a process image.
               - An `attached` row binds the first START with that sandbox, pid and `start=`, at or after t. It binds
                 only when no START with ppid = pid lies between t and that START (image 1's own START was lost).
                 A row or START without `inv` binds nothing.
               - A wrapper relay's acquire rows bind that relay's (pid, start) process. A row with no start binds
                 nothing; `_relay`'s process-side read is unchanged.
               - A bound image's subpool is inside only for its descendants (_foreign and on_relay walk up to it).
               - A bound make image loses only the argv-width branch of _reason. `fchild` stays, and the name never
                 makes the make itself non-foreign.
               - An unresolved descendant whose nearest resolved ancestor is that image is inside only when its word
                 equals the row's r,w (or the image's fifo word). Otherwise the existing word comparison stands.
           (5) UX-1799 residual: the gate's constructor rewrites MAKEFLAGS only when all of these hold.
               - MAKEFLAGS' last auth is `fifo:`.
               - The main object's PF_R PT_LOAD segments (dl_iterate_phdr's first entry) hold no "jobserver-style".
               - /proc/self/cmdline was read whole by raw syscalls (unread or truncated means skip).
               - Its words before `--` hold no width, by a getopt-shaped scan of make 4.4.1's table
                 (bga_make_scan, _common.sh:996-1060):
                 - a `--jobs` word or an unambiguous prefix down to `--jo`, with or without `=`;
                 - a single-dash cluster holding `j` before any value-taking letter;
                 - the value word after a value-taking option is skipped, never read as a flag;
                 - any doubt means skip. `-l4`, `--eval` and a MAKEFLAGS -j are not widths.
               The rewrite opens the FIFO O_RDWR|O_CLOEXEC at high(), clears CLOEXEC, and edits MAKEFLAGS' switch words
               in place in the environ string (shorter, NUL-ended), under bga_fifo_pair's rules. With no FIFO or no
               fd it leaves MAKEFLAGS untouched, and the make stops with rc 2 as it does today.
           (6) The doctor:
               - retires `jobserver-eval`;
               - drops UX-1848 from `jobserver-makeflags-reset`;
               - rewords `jobserver-abs-make` as the residual: a static or renamed make, or LD_PRELOAD reset, still
                 stops with rc 2, and `fd:` is still the remedy.
               jobserver.md:185 and protocol:266-271 lose "still an escape" and name the residuals.
Rejected:  - The relay's START argv: bga-token is static and is started by raw clone+SYS_execve, so the hook writes no
             START for it.
           - Acquire-row `subpool` alone: copies, and a relay that never took a token, write none.
           - Ancestry or word inference alone: 4.3's plain recipes inherit closed fds.
           - Any sandbox-wide key, (dev, ino) or (inv, dev, ino): fresh tmpfs mounts repeat GMfifo ids, and inv is the
             shim's pid, which recurs within a build (collide2.py).
           - A unique inv (shim pid plus start) as this row's fix: inv is read as an int across the tracer. That is
             a wider change, filed below; image binding is local and sound without it.
           - A per-process name: a re-exec'd 4.3 make keeps pid:start.
           - BST_TRACE_JOBSERVER_GATE as the switch: it is the memory gate's path.
           - A second `--setenv LD_PRELOAD`: lane F would have two lines to edit.
           - /proc/self/exe for the version: for a loader-run make it is ld-linux.
           - A `-j`-prefix test: it misses -kj4, -sj4, --jobs=4 and --jobs 4.
           - setenv in the constructor: musl's main keeps its envp from before.
           - `make --help` from the constructor: make would fork and exec itself during its own startup.
           - A cgroup backstop: report-only (D3).
Files:     - tools/native_trace/bwrap_shim.py (455-463, 825-889)
           - tools/bst_native_build_tracer.py (262-273, 1929-1955, 3171-3178, 3284-3295)
           - tools/native_trace/pool_escapes.py (1-12, 248-256, 384-445, 506-530, 582-590, 935-998)
           - tools/jobserver/client/jsgate.c (1-13, 184-196, 301-335)
           - tools/jobserver/client/token.c (147-195, 967-1070)
           - tools/jobserver_preflight.py (33-44); tools/bga_doctor.py (1159-1161)
           - docs/guides/jobserver.md (176-185); docs/design/jobserver-protocol.md (32, 135, 266-271)
           - docs/guides/cli.md (180)
           - tests/unit/: test_a_make_with_its_own_width_is_named_a_pool_escape.py,
             test_a_minted_pools_books_hold_under_every_fault.py, test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py,
             test_the_preflight_names_each_pilot_hazard_once.py, test_bwrap_shim.py,
             test_a_declared_jobserver_env_joins_an_unknown_kind.py
Size:      530 (track A 360, track B 170)
Guard:     Escape test, run on 4.4.1 and 4.3 (host) under `hook.so jsgate.so`:
           - forced -j8 by GNUmakefile and by an absolute `make -j8`: no escape row, and one `attached` row at width
             8 bound to that image;
           - two sandboxes under one inv, each on a fresh tmpfs with the same GMfifo id, B's make ungated: B named;
           - an ungated minter above a named make: the minter is named;
           - a remade makefile whose second spawn fails: named;
           - image 1's START dropped: named;
           - an ungated 4.3 mint with only plain children under a gated make: named.
           Tracer cell: BST_TRACE_JSGATE unset gives `hook.so jsgate.so`; `off` gives `hook.so`; `OFF` raises.
           Shim cells: off, pinned, scrubbed, or the pool id unresolved each give hook.so alone.
           UX-1799 file:
           - absolute make 4.3 and 4.2.1 under a loader-run 4.4.1 on `fifo:`: rc 0, 36/36, peak <= pool and > 1,
             and the parent's plain recipe sees `fifo:`;
           - a loader-run 4.4.1 keeps `fifo:`;
           - with -j1, -j4, -kj4, -sj4, --jobs=4, --jobs 4 or a bare -j on argv: no fd 900 in a plain recipe;
           - with -l4, --eval or a MAKEFLAGS -j8: still rewritten, rc 0.
Mutation:  Each turns a cell red:
           - `gated` ignores the pool id: the walk's J2;
           - the switch is not carried, or `OFF` is accepted: the tracer cell;
           - a sandbox-wide subpool key: the collision cell;
           - the classifier ignores `attached`;
           - a row written with r.vault < 0;
           - a per-process name, or no ppid check between t and the START: the re-exec and lost-START cells;
           - the name suppresses `fchild`;
           - no word check: the plain-only mint cell;
           - the exe scan;
           - the `-j`-prefix predicate: --jobs=4 and -kj4;
           - an unread cmdline read as "no -j";
           - setenv in place of the in-place edit: red under musl;
           - no rewrite: rc 2;
           - the preload order swapped.
Class:     product (R4, R5); the second preload measured +0 to +85 us per exec (breaker), priced by UX-1858
Invariant: J2: an `attached` row moves no token. V + ΣP + H <= pool <= ceiling-1 and `final` balanced hold
           whether it is written, refused or never written. No copy is booked, because the gate loads only with
           POOL set (S1).
           J5: a pool is inside only below the image a row from a vault-holding relay names, by
           (inv, pid, start, t). Any other pool is an escape: the error is a false positive, never a false negative.
           J3: no rewrite on a make that may not parse the auth, and no fd of the rewrite outlives make into a plain
           recipe.
           Seeded walk: UX-1857's, under `hook.so jsgate.so`, with these faults:
           - EFBIG on the attached append;
           - SIGKILL of the relay before its row;
           - the vault reopen failing;
           - the pool id unresolved with a nested copy relay killed;
           - a re-exec with a failed second spawn;
           - one inv reused by a second sandbox sharing a GMfifo id.
Proof:     - "Is this pool fed by our relay": an `attached` row whose `make` = pid:start:t is read in make's own
             process, from the kernel's stat and its own clock, before the spawn. It joins the hook START's
             `start=` and ts, and the pool is inside only below that image. Residual: the ledger is 0666, so a
             sandboxed process could forge a row, as with any row today.
           - "Is the gate loaded": the one LD_PRELOAD value. The shim derives it from its own words and from the
             bind's jsgate.so, which only the tracer writes, before bst starts.
           - "Has the relay left": done EOF (UX-1853).
Split:     A = steps 1-4 and their cells (opus, medium). B = steps 5-6 and their cells (opus, medium). They run in
           parallel. B owns jsgate.c's header, and A adds one comment line.
           Left for later rows:
           - UX-1798: a relay that never answers writes no row, so its make reads as an escape.
           - UX-1910, 1911, 1926, 1942: build on attach_main's exit path with `attached` in it.
           - UX-1858: arms on BST_TRACE_JSGATE.
           - UX-1859: its survivors are steps 3-4 and UX-1857's walk.
           - To file: BST_TRACE_INVOCATION recurs within a build, so two sandboxes share one Fold box (UX-56's id).
             Make it pid plus start.
           Residual escapes:
           - a static or renamed make, or LD_PRELOAD reset;
           - a relay killed before its row;
           - an ungated pipe on the same fd numbers as its gated parent's (missed before this row too).
Question:  none
```

### Pass 1 answered

- 1 High: subpools are keyed (sandbox, dev, ino), restoring J5 per sandbox. The collision cell guards it.
- 2 High: the session amendment is replaced by BST_TRACE_JSGATE, which the tracer carries. It decides whether
  jsgate.so is in the bind, and BST_TRACE_JOBSERVER_GATE is untouched. The arm switch reaches the shim, which
  changes only LD_PRELOAD. The tracer cell guards it.
- 3 Medium: the version is read from the main object's segments in memory, so a make that reads `fifo:` keeps it
  (UX-1862's class).
- 4 Medium: `attached` is written only with r.vault >= 0, restoring J5: a row means the relay fed from a vault.
- 5 Medium: `gated` requires the resolved pool id, restoring J2/S1: no row names a copy.
- 6 Medium: the name binds the image (start, t), drops only the argv-width branch and keeps `fchild`, restoring J5.
- Lows, each answered in the route:
  - 7: the name never makes a make non-foreign.
  - 8: the -j skip, and CLOEXEC cleared only on the rewrite fd.
  - 9: a missing start matches nothing.
  - 10: relay_env's copy only.
  - 11: raw syscalls, and the version scan is done in memory.
  - 12: a refused append is silent.
  - 13: the order is pinned and explained.
  - 14: priced in Class.
  - 15: abs-make is reworded as the residual, and the 0666 ledger is named in Proof.

### Pass 2 answered

- 16 High: subpools are bound to the process image a row names, and count only below it. Attach rows bind by
  (inv, pid, start, t), wrapper-relay rows by (inv, pid, start). This restores J5 under inv reuse; the collision cell
  now runs under one inv. The unique-inv fix is filed as a row, not taken here.
- 18 Medium: the skip test is getopt-shaped over make 4.4.1's option table, and doubt means skip. This restores J3: no
  rewrite on a make that will not parse the auth. Cells added: --jobs=4, --jobs 4, -kj4, -sj4 and bare -j, plus the
  -l4, --eval and MAKEFLAGS cells that must still rewrite.
- 17 Low: no START with ppid = pid may lie between t and the bound START.
- 19 Low: an unread or truncated cmdline means skip.
- 20 Low: the word comparison is back. The row carries the gate's r,w, and an unresolved descendant is inside only on
  that word.
- 21 Low: any value other than unset or `off` raises TraceError.
- 22 Low: a row or START without inv binds nothing.

### Pass 3 answered (session)

23 (Medium): a child counts as inside only when its START is later than the bound image's own START time (t), and
earlier than the next START of the same pid; the Fold keeps the image's START time beside its record so a re-exec
in place opens a new scope. Cell: a 4.3 and a 4.2.1 make that remakes its makefile, image 2's relay spawn failed,
plain recipes (no `+`, pair pool): image 2's width is named. 25: residual, two faults. 26: the cell for argv
`MAKEFLAGS=-j8` under 4.3 asserts the rewrite still happens (the scan's width read is not the skip predicate).

## Attacks

### Pass 1, on the first Decision

Breaker design pass (UX-1904) on main a9a73860, with the session amendment (`BST_TRACE_JOBSERVER_GATE=off`) included.
Prototypes are in `/tmp/claude-0/-home-user/77207cd5-b00e-52da-9826-7c4e1348de35/scratchpad/brk1856/`: bga-token,
jsgate.so and hook.so built from main by `prebuilt.*_argv`, with make 4.2.1 and 4.4.1 staged from the repo's pins and
loader-run like the guards' (`bin/v42`, `bin/v44`), plus the host's /usr/bin/make 4.3. Counts: 2 High, 4 Medium,
9 Low.

The two facts the architect flagged:

- F1, a zero-token `attached` row carrying `subpool` is inert to the books: **holds**. `inert.py` appended the row at
  the end, at the start, between two acquires of the same pid, under another pid, and without `start`. None of
  `_HolderTail.refresh` (outstanding, acquired, released, acquire_rows, malformed, holds), `summarize_jobserver_books`,
  `_leaks`, `_ledger`, `tokens_by_element`, `ledger_reductions`, `summarize_jobserver_holds`, `_waits` or
  `_tokens_by_element` changed. `relay_subpools` changed only where the row is meant to change it (see 1).
- F2, make 4.3 ignores the auth when `-j1` is on its argv: **holds, and wider than stated**. Any argv `-jN` does it, on
  4.3, on 4.2.1 ("disabling jobserver mode") and on 4.4.1, and none of them parses the auth. Measured:
  `MAKEFLAGS=--jobserver-auth=fifo:F make -j1` gave rc 0 with no "invalid --jobserver-auth" line on 4.3 and on 4.2.1,
  where the same command without `-j` gave the internal error and Stop. Consequence: see 8.

1. step 4, a `subpool` joins the global `subpools` (keyed by dev:ino alone) · an identity that collides: each sandbox
   gets a fresh `--tmpfs /tmp` (the argv shape `test_bwrap_shim.py:148` pins), so a 4.4.1 GMfifo in a later sandbox
   gets the same anonymous dev and the same low inode as one in an earlier sandbox · what must hold: a subpool counts
   as inside only for its own `inv`. **High, new, reproduced.** Three fresh tmpfs mounts each gave
   `mkfifo GMfifo42` the id `43:2`. In `collide.py`, sandbox B has a make the gate does not act in (static, or with
   `LD_PRELOAD` reset), which mints a GMfifo at 43:2 under `MAKEFLAGS += -j8`. Its escape is `[(3,'own pool')]` with no
   attached row, and `{}` once sandbox A's `attached` row names subpool 43:2. That is a false negative, which the
   Invariant rules out, and it erases exactly the residual classes the Split says "stay escape rows". Fix in the
   route: key the subpools (and `on_relay`/`_foreign`) by `(inv, dev, ino)`. The `attached` row already carries
   `inv`.
2. amendment, `gated` False on `BST_TRACE_JOBSERVER_GATE=off` · a mode the guards never run (the tracer path) and an
   identity that collides (the name) · what must hold: the arm switch reaches the shim and changes only LD_PRELOAD.
   **High, new, reproduced.** That variable is already the memory-gate *path* (UX-1543). Before the shim runs, the
   tracer sets it to `<bind>/jobserver_memory_gate` under `dynamic` and pops it otherwise
   (`bst_native_build_tracer.py:3175-3178`, and again at 3291). An operator's `off` therefore never reaches the shim,
   both of UX-1858's arms run gated, and the measurement reads gated against gated. When it does reach the shim (the
   amendment's guard cell calls `build_shim_argv` directly), `_wrapper_mount` turns any truthy value into
   `--setenv BST_TRACE_JOBSERVER_GATE /.bga/jobserver_memory_gate` (measured). Under `fixed` nothing writes that file,
   so `bga-token check` reads `gate missing` and adaptive relays stop borrowing in the "ungated" arm. Fix: a
   variable of its own (e.g. `BST_TRACE_JSGATE=off`), carried by the tracer like the others, and a guard cell that
   goes through the tracer's env build.
3. step 5, the `/proc/self/exe` holds no "jobserver-style" predicate · a mode the guards never run: a make exec'd
   through its loader (every compat pin, `ld-linux --argv0`) · what must hold: a make that reads `fifo:` keeps
   `fifo:`. **Medium, new, reproduced.** For the 4.4.1 pin, `/proc/$PPID/exe` is `ld-linux-x86-64.so.2`, which holds
   0 copies of the string (the make binary holds 2), so a 4.4.1 make would be rewritten to a pair. Under a pair,
   4.4.1 hands a plain recipe `--jobserver-auth=-2,-2`, where under `fifo:` it hands the FIFO (measured). That is
   UX-1862's class: no pool below a plain line. It also makes the UX-1799 guard pass for the wrong reason
   (`u1799b/`). With the parent on `fifo:` the absolute 4.3 child gives rc 2 and 0 jobs. With the parent on a pair,
   which the misfire produces, the child gives rc 0, 36/36 jobs, peak 1 and "jobserver unavailable: using -j1". So
   "rc 0, all 36, peak ≤ pool" goes green with the child-side rewrite never reached. Must hold: read the version
   from the mapped make image (or the ELF the loader ran, e.g. `AT_EXECFN`/`/proc/self/maps`), not `exe`. The guard
   also claims peak > 1 and a child that saw `fifo:`.
4. step 3, `attached` written on every exit path, "booked or copies" · a failed write upstream: the relay's vault
   reopen fails (`r.vault < 0`) · what must hold: the row is written only when the relay fed the pool from a vault.
   **Medium, new, path reproduced.** On that path `attach_main` writes make's own seed into its pool (`unavail.py`: 7
   bytes in the pool while running, rc 0, only an `unavailable` row). As written, the Decision then adds `attached`,
   so the make reads as inside while it ran at its own width: a false negative. The trigger needs
   `/proc/self/fd/N` to fail where `/proc/self/stat` succeeds (ENFILE, or a transient failure), so it is rare. The
   Proof's "is this pool fed by our relay" is false on this path.
5. step 1, `gated` from BGA_TOKEN alone · a capacity edge: the shim could not resolve the pool id, so `_pool_env`
   unsets `BST_TRACE_JOBSERVER_POOL` and "every trusted pool books" · what must hold: no row names a copy (J2/S1).
   **Medium, new, reproduced in part.** `nested.py` runs a nested attach relay whose vault is a minted copy pool, then
   SIGKILLs it while it holds copies. With POOL unset it left 1 open `acquire` row on the copy pool; with POOL set it
   left 0. The audit refunds that row into the vault, which is S1's mint, made live by loading the gate. Must hold:
   `gated` also requires the resolved pool id (`caps["pool_id"]`).
6. step 4, "a make named there has no OWN_POOL reason whatever its argv" · an identity that collides: the key is a
   process (inv, pid, start), not an image, and a 4.3 make re-execs itself on a remade makefile with the same
   pid:start · what must hold: the name suppresses only the argv-width branch, never `fchild`. The "standing" a
   plain recipe inherits must be the named make's foreignness, never "inside". **Medium, not reproduced (by
   reading).** If the second image's spawn fails (`ungated()`, seed through), its pool has no row. A plain 4.3 recipe
   below it is unresolved and takes the make's standing, so with a blanket suppression the second image's own width
   is a false negative.
7. step 4, a named make under an ungated minter's pool (a nested mint of copies) · the same collision in ancestry ·
   what must hold: the name never makes a make non-foreign. Its ident is the ungated parent's pool, so the
   ungated minter keeps it as a foreign child and stays named. **Low, not reproduced.** If an implementation
   reads "inside" as "not foreign", the ungated parent loses its only foreign child: a false negative.
8. step 5, the rewrite on a make that never parses the auth (F2: any argv `-jN`) · capacity: an fd left open
   (`without CLOEXEC`) · what must hold: no description of the vault outlives the make in its recipes. **Low, new,
   reproduced.** Under `--jobserver-auth=905,905`, plain recipes of 4.3 and 4.2.1 saw fd 905 with `-j1` and with
   `-j4`, and did not see it without `-j`, because the make sets CLOEXEC only on an auth it parses. Skip the rewrite
   when argv carries `-j`, or set CLOEXEC and clear it only for the parse.
9. step 3, `make=<pid>:<start>` with no start (no /proc, a time-namespace offset that is part of a tick, a host procfs
   bound into a pid namespace) · an identity that collides · what must hold: a missing start matches nothing,
   including a START with no `start=`, so `(inv, pid, None)` must never equal `(inv, pid, None)`. **Low, not
   reproduced.**
10. step 3, `BGA_JSGATE_MAKE` · a mode the guards never run: a nested gate with no /proc · what must hold: it is set in
    `relay_env`'s copy only, never in make's environ. Otherwise a nested relay inherits its ancestor's make and names
    the wrong process. **Low, not reproduced.**
11. step 3, the gate's `/proc/self/stat` read and step 5's `/proc/self/exe` read · a mode the guards never run:
    `BST_TRACE_OPENS` · what must hold: raw `SYS_openat`/`SYS_read` as the hook's `read_proc` uses, so the hook
    records no open of make's own and no `read` passes through the gate's `count`. **Low, not reproduced.**
12. step 3, the `attached` append refused (EFBIG, ENOSPC) · a failed write · what must hold: inert (F1) and silent. Any
    `say()` on refusal lands on make's stderr (J3). **Low, not reproduced.**
13. step 1, the order inside LD_PRELOAD · two orders of the same two events · what must hold: the guard pins
    `hook.so jsgate.so`. **Low, reproduced (order).** The last preload's constructor runs first: `a.so b.so` printed
    `b` then `a`. So the hook's START reads step 5's rewritten pair, and its plain recipes' word matches it. With the
    other order the START word is `fifo:` and the plain recipes' `900,900` reads as foreign, a false positive on
    every rewritten make.
14. step 1, the cost of one more preload in every exec · scale · what must hold: measured, not assumed (the design
    priced `write` only). **Low, reproduced.** `/bin/true` ×2000 with `hook.so` against `hook.so jsgate.so`, three
    interleaved rounds: 1093/1178, 1098/1175 and 1118/1099 µs per exec, so +0 to +85 µs. jsgate.so's floor (GLIBC_2.34,
    NEEDED libc.so.6 only) sits under hook.so's (GLIBC_2.38).
15. step 6, the doctor retires `jobserver-abs-make` · a mode the gate never acts in: a static make, `LD_PRELOAD` reset by
    a recipe, high() failing at an fd limit, no /proc for a pair · what must hold: the residual that still stops a
    build with rc 2 keeps a hazard line, worded as the residual. **Low, not reproduced.** The Proof's "no other
    process writes" the `attached` row is also true only by convention: any sandboxed process can append to the
    bound ledger (mode 0666).

Tried without a finding: SIGKILL of the relay before its row (no row, so a false positive the Invariant allows);
SIGSTOP of the relay inside the stop (make waits, UX-1798, as the Decision says); a pid reused in one sandbox
(start ticks differ; a reuse needs a pid_max wrap inside one 10 ms tick); the exe scan's cost (about 0.5 ms per make
under `fifo:`: 100 greps of the 4.3 binary took 0.149 s against 0.100 s for 100 `true`); the in-place rewrite's
length (`fifo:/.bga/…` always outlasts `NNN,NNN`); `--jobserver off`, pinned and scrubbed (no BGA_TOKEN in the words,
so not gated); a relay that never takes a token (the row still names the make, at seed+1, per J5).

### Pass 2, on the revised Decision

Prototype of the revised step 5: `brk1856/step5.c` (dl_iterate_phdr's first entry, PF_R PT_LOAD scanned in memory,
the cmdline `-j` predicate, O_CLOEXEC at ≥900 then cleared, in-place rewrite), loaded after `hook.so`. New fixtures
are `p2/`, `u1799b/`, `sp/` and `collide2.py`. Counts: 1 High, 1 Medium, 5 Low. Two answers do not hold as written
(1 and 8).

Pass 1 answers, read against the pass 1 repros:

- 1, subpools keyed (sandbox, dev, ino): **holds per invocation, but an invocation is not unique within a build.**
  See 16.
- 2, BST_TRACE_JSGATE: **holds.** `bind_dir` is `capture_scratch(...)/bind`, made by `os.makedirs` in each capture, so
  no `jsgate.so` from an earlier run can survive into an `off` run. The only write is `compile_jsgate`, and
  BST_TRACE_JOBSERVER_GATE is untouched.
- 3, the phdr version scan: **holds, reproduced.** The first entry is the main object (`dlpi_name` ""), loader-run
  included. Loader-run 4.4.1 gave jobserver-style=1; host 4.3 and loader-run 4.2.1 gave 0. The scan took 39-67 µs. On
  the UX-1799 cell with the prototype, the absolute 4.3 and 4.2.1 under a loader-run 4.4.1 on `fifo:` gave rc 0,
  36/36 jobs and peak 4 (pool 3+1), and the parent's plain recipe saw `fifo:`. Without the prototype: rc 2 and 0
  jobs.
- 4 (`r.vault >= 0`), 9, 10, 11, 12, 13, 14, 15: **hold** by the text. 13's order matches pass 1's measurement.
- 5, `gated` needs the pool id: **holds.** `nested.py` with POOL set: 0 rows on the copy pool.
- 6 and 7, the image name, with `fchild` kept: **hold** by the text. 17 and 20 are the residue.
- 8, the `-j` skip and CLOEXEC: **the CLOEXEC half holds; the predicate as worded does not.** See 18. Clearing CLOEXEC
  is needed: with it kept, 4.2.1's `+$(MAKE)` sub-make printed "jobserver unavailable: using -j1". 4.3 and 4.2.1
  across a remade makefile kept fd 900 in a `+` recipe either way.

16. step 4, a sandbox is `inv`, and `inv` is the shim's host pid (`bwrap_shim.py:1932`: "unique among
    concurrently-live host processes") · an identity that collides: a pid recurs within one build · what must hold:
    a subpool counts only in the sandbox (or image) whose relay fed it. **High, new key on a pre-existing root,
    reproduced.**
    - On this container, pid 7211 recurred after 32365 forks in 12.4 s (pid_max 32768). A build forks far more than
      that between two element sandboxes, and 1000 sandboxes give about 15 shim-pid pairs by the birthday bound.
    - In `collide2.py`, with the revised per-sandbox slice modelled, A (gated, subpool 43:2) and B (ungated, GMfifo
      43:2) under distinct invocations still name B. When B's shim reuses A's pid 7211, the result is `{}`: B's
      escape is erased, a false negative (J5).
    - The fresh-tmpfs ids in this cell are the 43:2 of pass 1.
    - Fix: scope a subpool to the image the row names: only that image's descendants read its subpool as inside. The
      binding already exists (start, t). Or make BST_TRACE_INVOCATION unique, as the shim's pid plus its start
      ticks. The collision cell should run both sandboxes under one invocation.
17. step 4, "the first START of (sandbox, pid) with that start= at or after t" · a failed write: image 1's START line
    is lost (the hook did not load, or the trace log refused it) while image 2's START lands after a re-exec · what
    must hold: a row binds only the image whose constructor wrote that t. **Low, not reproduced.** Today it binds
    image 2. If image 2's spawn failed, image 2 is ungated and named inside: a false negative. Bound the match
    (no other START of that pid:start between t and the one taken), or have the relay row carry the exec count the
    hook also writes.
18. step 5, "/proc/self/cmdline has no -j word" · a mode the guards never run: make's other spellings of a forced
    width · what must hold (J3): no rewrite on a make that will not parse the auth. **Medium, new, reproduced.** With
    `fifo:`, 4.3 and 4.2.1 skip the auth (rc 0, no "invalid" line) for `-j4`, `-kj4`, `-sj4`, `--jobs=4`,
    `--jobs 4` and `-j`. The prototype with a `-j`-prefix predicate rewrote anyway and left fd 900 in the plain
    recipe for `-kj4`, `-sj4`, `--jobs=4` and `--jobs 4` (4 of 6 spellings, on both makes). A getopt-shaped
    predicate (a `--jobs` word, or a single-dash cluster holding `j`) left 0 of 6. `MAKEFLAGS=-j8`, `MAKEFLAGS+=-j8`,
    `--eval=…` and `-l4` on argv do parse the auth (rc 2 under `fifo:`, no leak under a pair), so they must stay
    out of the skip. The guard's `-j1`/`-j4` cells cannot see this; add `--jobs=4` and `-kj4`.
19. step 5, cmdline unreadable (no /proc; argv past the read buffer) · a capacity edge · what must hold: unread means
    skip, never "no -j". **Low, not reproduced.** glibc passes (argc, argv, envp) to an ELF constructor, so no /proc is
    needed there. musl passes none, so keep the read as the fallback.
20. step 4, "takes _foreign(image)" in place of the word comparison · an identity that collides · what must hold: an
    unresolved process whose word differs from the named image's still reads foreign. **Low, not reproduced (by
    reading).** Under a gated 4.3 make's plain recipe, an ungated 4.3 that mints with `MAKEFLAGS += -j8` has only
    plain children: unresolved, with their own pool's word. The pre-revision rule named it when that word differed
    from the image's; the revision drops the comparison. When the two pipes get the same fd numbers (3,4 both), the
    pre-revision rule missed it too.
21. step 2, the switch's values · a mode the guards never run · what must hold: a value other than unset or `off`
    is refused loudly, never read as "gated". **Low, not reproduced.** UX-1858's arm on `OFF`, `0` or `false` would
    run gated.
22. step 4, an element with no inv · what must hold: as 16. **Low, not reproduced.** The shim always sets inv, so only a
    recipe that drops BST_TRACE_INVOCATION reaches this path; both its START and its row then fall back to `element`.
    Under a project-wide `build-root` (UX-56's comment), element names collapse to one, so the key turns global again
    for those processes.

Tried without a finding:

- dl_iterate_phdr from a preload constructor (glibc 2.39 host, nix glibc 2.40 loader-run): libc is a DT_NEEDED of the
  preload and initialised first.
- A static-pie `make`: the preload is ignored and no constructor runs, the residual the Split names.
- The image-binding clock: the hook's START ts is CLOCK_MONOTONIC (`%.9f`) taken at the end of its constructor, after
  the gate's (measured order), so ts > t.
- The rewrite across a remade makefile: the next image reads a pair, not `fifo:`, so it does not rewrite again.
- A stale jsgate.so in the bind: a fresh directory per capture.

### Pass 3

New fixtures: `brk1856/collide3.py`, `p2/scanmatrix.py`, `p2/reexec.py`, `p2/rx43b/`, `p2/rx42b/`. Counts: 0 High, 1
Medium, 3 Low. The pass 2 answers 16 and 18 hold.

Pass 2 answers, rerun:

- 16, a subpool bound to the image its row names: **holds** in `collide3.py`, which models the binding and feeds the
  bound slice to today's Fold. Under one inv (7211) with the same GMfifo 43:2, A's row binds A's make (start 5000,
  t 50.0) and A has no escape row. B's make (start 9000) is unbound and still named, `[(3,'own pool')]`. The pass 2
  run of the same cell gave `{}`. pid and start cannot both coincide across sandboxes that share an inv: the shim
  execs bwrap in place, so its pid lives as long as its sandbox, and a reused inv means the earlier sandbox has ended.
- 18, the getopt-shaped skip: **holds.** `scanmatrix.py` runs 39 argv spellings through 4.3 and 4.2.1 under `fifo:`
  and through `bga_make_scan` (`dash`, `_common.sh`). In no spelling does make skip the auth while the scan says
  rewrite (0 J3 leaks). That covers `-kj4`, `-sj4`, `--jobs=4`, `--jobs 4`, `--jobs`, `-j`, `-dj4`, `-wj4`, `-ej4`,
  `-l -j4`, `-f M -j4` and `--debug=j -j4`, which all skip and all scan as width. `-lj4`, `-Ij4`, `-Cj4`,
  `-I -j4`, `-W -j4`, `-o -j4`, `-- -j4`, `--include-dir=-j4`, `-l4` and `--eval=…` all parse, and all scan as
  rewrite. Every other spelling, make refuses outright (ambiguous `--jo`/`--job`, `-Oj4`, `-Mx`, `--shuffle` on make
  before 4.4), or the scan doubts and skips (`--jobs=`, `-j0`, `-jx`). See 26 for argv `MAKEFLAGS=-j8`.
- 17, 19, 20, 21, 22: **hold** by the text, with 25 as the residue of 17.

23. step 4, "inside only for its descendants" across a re-exec · two images, one process · what must hold: a row's
    subpool and its r,w word count only for children born in the image the row names. **Medium, new, premise
    reproduced; the false negative is by reading.**
    - The Fold keeps one record per process. An exec is `proc.update(cmd=…, word=…, ident=…)` on that record
      (`pool_escapes.py:430`), and children attach to the record by ppid. So "walk up to the bound image" reaches
      the process, whichever image forked the child.
    - Both images of a 4.3 make that remakes its makefile mint a pool with the same word. `rx43b/`, `rx42b/`: the
      plain recipe of image 1 and of image 2 each saw `jobserver-auth=3,4`, on 4.3 and on 4.2.1.
    - So if image 2's spawn fails (`ungated()`: socketpair/pipe2/clone refused, an fd or pids limit), its plain
      children carry the row's `3,4` and read as inside under the word rule. `fchild` stays false and image 2's own
      width goes unnamed: a false negative.
    - `reexec.py` shows the normal path is sound. With the gate on main loaded, image 2 attaches again: peak 4
      gated against 8 plain, on 4.3 (`+= -j8`), 4.2.1 (`-j8`) and 4.4.1, 12/12 jobs, rc 0. So the false negative
      needs a fault, hence Medium, not High.
    - Must hold: a child is under the bound image only when its START ts lies between the image's START and the
      process's next exec. The guard's re-exec cell must use plain recipes on 4.3 or 4.2.1, where words are the only
      evidence. A `+` recipe or a fifo pool resolves by ident and passes whatever the scoping does.
24. step 4, the binding "at or after t" against the hook's START ts · two orders of the same two events · what must
    hold: the gate's t precedes its own image's START. **Low (no finding), by reading and the pass 1 measurement.**
    The last preload's constructor runs first (measured), and the hook stamps START with CLOCK_MONOTONIC `%.9f`
    at the end of its constructor. A child's START comes after the parent's START line is written. A vfork child
    runs no constructor until it execs, so no START and no t come from the shared image.
25. step 4, image 1's START lost while image 1 forked nothing before it re-exec'd (the remake ran no recipe and no
    `$(shell)`) · a failed write · what must hold: as 17. **Low, not reproduced.** The ppid rule needs a child to
    see the gap, so here row 1 binds image 2. That is a false negative only if image 2's spawn also failed, so it
    needs two faults.
26. step 5, argv `MAKEFLAGS=-j8` (and UX-1848's `'MAKEFLAGS=-j$(N)' N=8`) · a mode the scan's caller can misread ·
    what must hold: only an *option's* width skips. **Low, reproduced.** `bga_make_scan` sets `bga_mw=8` from the
    assignment (`bga_fset`), yet 4.3 and 4.2.1 parse the auth (`invalid --jobserver-auth` under `fifo:`). A caller
    that reads `bga_mw` skips the rewrite and the make stops with rc 2. That is fail-safe, and the Decision's
    "MAKEFLAGS cells must still rewrite" goes red on it. Read the option-only result.

Tried without a finding:

- A make that execs a different make in place: it is a new image with its own t, or none if the new make is static.
  Image 1's row binds image 1's START, and the fault case is 23.
- A wrapper relay's rows: `_common.sh:89` exports `BGA_TOKEN_START=$$:start` from `/proc/$$/stat` with the hook's
  boottime correction, and `bga-token` runs in that pid, so its rows bind the wrapper's START.
- Reordered log lines: for one pid they land in order (O_APPEND, written before fork or exec).

### Code pass 1 answered (track B, jsgate.c)

- High (remade makefile, host 4.3 by absolute path, `MAKEFLAGS += -j8`, a vault of 3: rc 0, peak 8): restores J2 and
  J5, the gate's vault its own description. 4.3 closed the pair's 900 on its reset and re-exec'd with `900,900` in
  MAKEFLAGS, and image 2's `from_mark` landed the vault on 900, where make parsed and closed it. No gate fd now takes
  a number MAKEFLAGS' auth names (`dup_from`). The breaker's `repro_remade.py` with this tree's gate gives rc 0, peak 4
  and two `attached` rows. Cell: `test_a_remade_makefile_under_a_forced_width_stays_inside_the_pool`.
- Low (a non-GNU binary named make, or make 4.1, rewritten and holding the vault at 900 in its child): restores J3.
  The pair is written only into an image holding "GNU Make" and "jobserver-auth" and no "jobserver-style"; any other
  image keeps `fifo:`. Cells: the stand-in's `not GNU` and `make 4.1`.

### Code passes 2 and 3 answered (session)

Two classifier-only bindings for a make re-exec'd on a remade makefile failed: matching the row's fd word named a
foreign sub-make on the same lowest fds as inside (peak 8 under 4), and walking to the nearest pool-changing
ancestor passed a `gnumake` symlink through as inside (8 of 8 cells). Both are J5 false negatives, so 2ef25fee6 is
reverted and the re-exec'd image stays a residual in the allowed direction: it is named although its relay fed it.
The sound fix is a pool identity the hook stamps into each child (UX-2044, after #380 and UX-2018).

## Required Fix

The shim's `LD_PRELOAD` becomes `hook.so jsgate.so` under `--jobserver` only. `pool_escapes.py` reads a pool named by
an attached relay's rows, or by its START argv, as inside the pool at that `width`. `jobserver.md` and the protocol's
"Pool escapes" lose "a Makefile's `MAKEFLAGS += -jN` is still an escape". Closes `UX-1846` and `UX-1848`.

`UX-1799`'s residual lands here too: a make before 4.4 exec'd by absolute path under a make 4.4 parent skips the PATH
wrapper and stops on the inherited `fifo:` (rc 2). jsgate's constructor already reopens the auth before `main`, so for
a make that reads no `fifo:` it rewrites MAKEFLAGS to an fd pair on the same FIFO. A static make loads no preload and
stays a residual.

The doctor does not see this residual where it lives (brk402b failure 2, 2026-12-07, filed here 2026-12-08). It names
the hazard from command text only, and its own Unread line lists Makefiles, so an absolute-path make 4.3 or 4.2.1
inside a Makefile stops the build on the default FIFO vault (rc 2, 0/36 jobs, 4/4) with no doctor warning. The pair
vault (`fd:`, the doctor's remedy) gives rc 0. Once the gate is loaded, the doctor stops naming this as a hazard.

## Out of Scope

The win's measurement (`UX-1858`).

## Acceptance Test

`tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py` (extended): a capture of an element whose
Makefile forces `-j8` shows no escape row and one relay with width 8; with `--jobserver off` the gate is absent from
`LD_PRELOAD`. Mutations: the shim omits the gate (the escape row returns); the classifier ignores attach rows (an
escape row with a relay present).

The `[4.3]` cell of `test_a_gated_make_forced_to_j8_is_inside_its_relays_pool` runs `jobserver_peak.pinned_make(MAKE_43)`,
not the host's make (it skipped unless that was 4.3), under a hook built with no libc and no `__isoc23_strto*` name (the
pin's glibc 2.34 refuses a hook built here, GLIBC_2.38). Measured: `-k gated_make_forced`, 2 passed; the shim omitting
the gate (`bwrap_shim.py:469`): 2 failed, the 4.3 cell with `FileNotFoundError: ledger.jsonl` (no relay, no row).

## Outcome (round 213, 2026-12-12) — 🟢 Done

**Premise:** held. The shim's LD_PRELOAD held `hook.so` alone, so `pool_escapes.py` named every minted pool an escape, including one the gate fed (Motivation).

### The gap, measured

Recorded in the task file's Acceptance Test, before the shim loaded the gate: with the shim omitting the gate
(`bwrap_shim.py:469`), `-k gated_make_forced` gives 2 failed; the 4.3 cell fails with `FileNotFoundError: ledger.jsonl`
(no relay, no row). Not re-run by the closer.

### After

```text
$ python3 -m pytest tests/unit/test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py -q -p no:cacheprovider
151 passed in 121.22s (0:02:01)
$ python3 -m pytest tests/unit/test_a_make_with_its_own_width_is_named_a_pool_escape.py -q -p no:cacheprovider
67 passed in 3.29s
$ python3 -m pytest tests/unit/test_the_preflight_names_each_pilot_hazard_once.py -q -p no:cacheprovider
66 passed, 1 skipped in 0.92s
```

With the gate loaded, a forced `-j8` make is inside its relay's pool: `test_a_make_with_its_own_width_is_named_a_pool_escape.py`
passes 67; its assertions name no escape row. `test_a_make_before_4_4_joins_a_fifo_pool_on_every_path.py` passes 151. The preflight cell passes 66, one skipped.

### Mutations (recorded by the lane, not re-run by the closer)

| mutation (as the task file records it) | reddened |
|---|---|
| the shim omits the gate | 2 failed; the 4.3 cell: FileNotFoundError ledger.jsonl (Acceptance Test) |
| `gated` ignores the pool id | the walk's J2 |
| the switch not carried, or `OFF` accepted | the tracer cell |
| a sandbox-wide subpool key | the collision cell |
| the classifier ignores `attached` | recorded red |
| a row written with `r.vault < 0` | recorded red |
| a per-process name, or no ppid check between t and the START | the re-exec and lost-START cells |
| the name suppresses `fchild` | recorded red |
| no word check | the plain-only mint cell |
| the exe scan | recorded red |

### Deviation from the Required Fix

None against the Required Fix. The residual is named, not fixed: a 4.3 make re-exec'd on a remade makefile under a forced
`-j` is named although its relay fed it (false positive) - UX-2044. Two classifier-only routes failed (`f86057433`).

### The preloads link only symbols musl 1.1 exports (PR #417's `prebuilt-portable` red)

**Gap measured.** Both legs' stamps (jobs 150783207233 x86_64, 150783207401 aarch64) read `"musl": null,
"musl_lacks": ["dl_iterate_phdr","exit","memmem","strcspn"]`, so the wheels lost `musllinux_1_1`. `nm -D` puts all
four in `jsgate.so`: `image_scan` (dl_iterate_phdr, memmem), `may_set_width` (strcspn), UX-1859's `probe` (exit).

**Per symbol, read in musl 1.1.24** (tarballs.nixos.org/sha256/1370c9a8…22a3, sha256 checked):

| name | decision | evidence |
|---|---|---|
| `dl_iterate_phdr` | set | `ldso/dynlink.c:2240`, iterates from `head`, set to `&app` at `:1836`: first entry the main image; `include/link.h:21` has glibc's first four `dl_phdr_info` fields |
| `memmem` | set | `src/string/memmem.c`, declared `include/string.h:93` under `_GNU_SOURCE` |
| `exit` | set | `src/exit/exit.c`: atexit, then `__libc_exit_fini` (`dynlink.c:1372`) runs DSO destructors, so the hook's END is written; `_exit` would drop it |
| `strcspn` | removed | a hand loop over `strchr`, already in the set |

**Close measured.** `prebuilt.build()` then `neutral_fields()` on this host (glibc 2.39): before `[__isoc23_strtol,
__isoc23_strtoll, __isoc23_strtoull, dl_iterate_phdr, exit, memmem, strcspn]`, after the three `__isoc23_*` alone,
which main 3098c5c0c's sources give here too (hook.c's strtol under 2.38+ headers; manylinux2014's 2.17 has none).

| mutation | reddened | run |
|---|---|---|
| `strcspn` call restored in jsgate.c | `test_the_real_preloads_link_only_names_musl_1_1_exports`: `['strcspn'] == []` | 1 failed |
| `memmem` dropped from `MUSL_SYMBOLS` | the same: `['memmem'] == []` | 1 failed |

## Codex (PR #417), answered

**The gate fed a forced width under `--jobserver-subpool off`: fixed.** The Decision is silent on `off`;
`jobserver.md`'s table says `off` keeps "a pool of its own beside ours", and `attach_main` read `off` as adaptive.
`jsgate_body` now arms nothing (no vault reopened, `g_on` 0) when `BST_TRACE_JOBSERVER_SUBPOOL=off`; the pair
rewrite and the noinherit CLOEXEC still act, since they run before the arm.

| measured (make 4.3, outer `-j2`, inner `-j8`, eight 0.2 s recipes, `off`, best of 3) | plain | preloaded |
|---|---|---|
| before | 0.21 s | 0.81 s |
| after | 0.21 s | 0.21 s |

Guard: `-k subpool_off` (4.2.1, 4.3, 4.4.1, twelve 0.4 s jobs under an outer `-j4`): gated peaks 8, as plain.

| mutation | reddened | run |
|---|---|---|
| the `off` test dropped (`0 && policy`) | `gated ... under subpool off peaked at 4`, all three makes | 3 failed |
| `off` compared as `OFF` | the same | 3 failed |
| the unfixed jsgate.c (stash) | the same | 3 failed |

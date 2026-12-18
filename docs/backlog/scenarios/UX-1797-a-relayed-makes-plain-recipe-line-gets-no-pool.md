# UX-1797: a relayed make's plain recipe line gets no pool, whatever the auth

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-1862 | **Found by:** round 206 (`UX-1862`'s track, 2026-12-06) | **Serves:** R5, R1 | **Topic:** capture | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py; the procfd walk in tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py

## Motivation

A make with its own `-jN` runs under the `UX-1543` relay, which hands make a pipe of its own. make 4.4 then gives a
recipe line without `+` `--jobserver-auth=-2,-2`, even where the pool bga injected is a fifo (`UX-1862`'s route
does not reach it). Measured: make 4.4.1 `-j4` under a fifo pool of 4, a wrapped `ld.lld` on a plain line runs at
width 1 ("running on the implicit token").

## Decomposition

surfaces: `relay_main` in `tools/jobserver/client/token.c` (the auth it hands its child)
guards: make 4.4.1 and 4.2.1 under the relay, plain and `+` lines, fifo and fd injected pools
gap: the relay's child pool is always an fd pair
track: judgement — the relay offers its sub-pool as a fifo to a make >= 4.4, or its wrapped children reach it another way inside its ceiling

## Decision

```text
Route:     The wrapper checks `$real --help` for `jobserver-style` once per wrapper (`bga_rf`, shared by
           `bga_fifo_pair` and `bga_run_make`) and passes `--style fifo` to the relay. With it `relay_main` keeps
           today's pipe, dups `own` (the pipe reopened O_RDWR) to N = fcntl(F_DUPFD_CLOEXEC, 700) (below jsgate's 900),
           and `child_flags` writes a single `--jobserver-auth=fifo:/proc/self/fd/N` before ` -- `. In the forked child
           only, just before execvp, it clears FD_CLOEXEC on N; make does not know fd N, so every descendant inherits
           it and every opener of the path opens its own fd N: the same pipe. No filesystem object is created. Without
           `--style fifo` (make < 4.4) make gets today's R,W pair. A failed dup (EMFILE) gives the pair plus one stderr
           line: "the sub-pool cannot be offered as fifo (EMFILE): make's plain lines run at width 1".
Rejected:  (A) a FIFO file in mkdtemp(TMPDIR): the path must survive make's blank splitting and `$`/`\` expansion and
           `-C`, and a SIGKILL orphans it with no writer, so a late make 4.4 open blocks forever (rc 124); a keeper is one
           more process to SIGKILL. (B) make 4.4's own FIFO + jsgate: needs UX-1856 loaded, a relay that cannot start
           lets make's N run outside the pool, and make's own file has the same orphan hang. (C) /proc/<relay pid>/fd/N:
           a reused pid names a stranger's fd. (D) an abstract socket: `fifo:` needs a path open() accepts. (E) `+` on
           recipe lines: no end to make's grammar.
Files:     tools/jobserver/client/token.c tools/jobserver/client/wrappers/_common.sh docs/design/jobserver-protocol.md
           tests/token_fault.py tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py
           tests/unit/test_a_relayed_makes_plain_line_gets_the_relays_fifo.py
Size:      170
Guard:     test_a_relayed_makes_plain_line_gets_the_relays_fifo.py, each case on a private TMPDIR: make 4.4.1 -j4 under
           a fifo and an fd pool of 4, a wrapped link on a plain line at width > 1 and peak <= 4, with TMPDIR holding a
           blank and `$`, under `make -C`; make 4.3 gets R,W and ends 0; the relay SIGKILLed mid-build, a late
           `setsid $(MAKE) &` ends rc 0 inside 10 s; a close_fds Python child running make 4.4 runs -j1, rc 0 (the stated
           width loss); TMPDIR empty at the end.
Mutation:  the relay hands the R,W pair (width 1); FD_CLOEXEC not cleared on N (ENOENT, width 1); N a dup of the read
           end, not the O_RDWR description (the late opener blocks); the wrapper always passes fifo (make 4.3 exits 2)
Class:     product
Invariant: parent bytes read == bytes given back + tokens in open acquire rows, less at most 1 in each of the two
           one-syscall SIGKILL windows; jobs <= 1 + held <= N (ceiling); no filesystem object is ever created. Walk:
           `test_a_seeded_fault_at_a_relay_step_keeps_the_books` for style {pipe, procfd}; token_fault labels
           fcntl(F_DUPFD) "dup subpool" (EMFILE, a signal, a SIGKILL injected) and openat by path, so gate reads never
           count; every seed asserts the books, an empty TMPDIR, and a late make 4.4 on the child's MAKEFLAGS ending in 10 s.
Proof:     "a token left?" -> `r.held`, its own counter; one thread, signals only via sigtimedwait. "is this the
           sub-pool?" -> the opener's own fd N, which only that process can change; no pid, no path; the bga client also
           compares dev:ino with BGA_TOKEN_RELAY. "will the open block?" -> the opener holds N O_RDWR, so it is itself a
           writer and O_RDONLY returns at once; without N it gets ENOENT, the -j1 warning, rc 0. "what to clean up?" ->
           nothing; the pipe dies with its last holder. "does this make read a fifo auth?" -> the one check on the
           `$real` the relay execs; a swap in between exits 2, never uncapped.
Split:     one track, opus medium, after the UX-1850 track (both write `bga_run_make` and the relay walk)
Question:  none. Residuals (pass 2): an unwrapped make < 4.4 by absolute path under a relayed 4.4 make stops
           on the fifo auth, rc 2 (UX-1856's class; UX-1930 names it); a process that reuses fd N for a file gets
           make running past N and `+` bytes written into that file; after a SIGKILLed relay up to N-1 copies run
           past the pool until the last holder of N exits; every recipe inherits fd N (fd-leak checkers); a
           descendant that drops N or has no /proc runs -j1 (width loss, not a hang).
Amended:   the client compares dev:ino with BGA_TOKEN_RELAY only for `fifo:/proc/self/fd/` auths; any F_DUPFD errno
           (EMFILE, EINVAL at RLIMIT_NOFILE <= 700) falls back to the pair with strerror on stderr; token_fault.SYSCALLS
           gains fcntl (72); the late-make guard case asserts peak <= the pool.
```

## Attacks

### Pass 1, on the first Decision (a FIFO file in TMPDIR)

Breaker design pass brk208-relay (opus, on the first Decision; real make 4.4.1 against a stand-in relay, /tmp/brk208-relay/NOTES.md).
Each line is transition · fault · what must hold, and an input the first guard runs.

1. relay mkdtemp -> child auth · TMPDIR with a blank (measured: rc 2, "No rule to make target"), `$` or `\` (silent -j1, rc 0), relative with `make -C` (silent -j1), `fifo:`+path >= AUTH_MAX 512 · pipe fallback, rc and width as on base.
2. SIGKILL after mkfifo, then a late make 4.4 opener (a daemonized `$(MAKE) &`) · O_RDONLY on an orphan node with no writer blocks (measured: hang, rc 124) · bounded and stated, or mitigated.
3. relay exit · close(own) before unlink, or a late opener in that window · the node is gone before the relay holds no end of it.
4. any failure after mkfifo (open, fstat, malloc in child_flags, fork, a signal pending at fork with child=-1) · node and dir unlinked before the pipe fallback, before `relay_uncapped`'s exec, before the re-raise; never two owners.
5. relay_walk steps · `SYSCALLS` lacks mkdirat 258, mknodat 259, unlinkat 263, rmdir 84; "openat" nth also counts adaptive gate-file reads · each fault lands on the FIFO syscall (openat labelled by its path), never a gate read.
6. ENOSPC or EROFS at mkdtemp/mkfifo, EACCES on TMPDIR, a filesystem refusing mknod · pipe, books whole, one stderr line or ledger field saying the FIFO was refused.
7. an opener under another uid, or a nested chroot/bwrap · ENOENT/EACCES -> -j1 on a path the pipe used to serve · stated as a known width loss, not a hang.
8. bga_reads_fifo · `bga_fifo_pair` already runs `$real --help` for a FIFO pool; probe once per wrapper (2.78 ms p50 per exec); MAKEFLAGS naming an orphan FIFO does not make `--help` open it.
9. a 4.4 whose --help names jobserver-style but reads no fifo, or `$real` swapped between probe and exec · make stops loudly or gets the pipe, never runs uncapped.
10. `+` lines given fifo instead of R,W under an fd-pinned element · peak <= N with a client that reads no fifo (old jobserver crate, GCC <= 12 lto-wrapper).
11. MAKEFLAGS `-2,-2 ... fifo:P`, the `--jobserver-fds=` spelling, a command-line `MAKEFLAGS=` after `--` · child_flags writes a single `--jobserver-auth=fifo:` (4.4.1 takes the last; measured fine).
12. Guard hygiene · "no bga-relay.* left" on a private TMPDIR per test.

The architect's revision drops the file: the sub-pool is offered as `fifo:/proc/self/fd/N`, an fd every descendant inherits (1-4, 6 have no file to break; 5 the dup step; 7 a stated width loss; 8-12 kept as inputs).

### Pass 2, on the revised Decision (`fifo:/proc/self/fd/N`)

new Highs: 0. The mechanism works with real make 4.4.1 (4 jobs; make opens the path O_RDONLY then O_WRONLY and never closes N; nested relays take 701; works under hidepid=invisible,subset=pid and in dash). P1-P9 in /tmp/brk208-relay/NOTES.md.

1. Medium · new: a relayed make 4.4 runs an unwrapped make < 4.4 by absolute path · make 4.3 stops on `fifo:/proc/self/fd/700` (rc 2) where the base's R,W gave -j1 rc 0 · a stated residual of UX-1856's class; UX-1930's preflight names an absolute-path make.
2. Medium · new: fd N reused by a regular file (`exec 700<>file`) in a process holding the auth · make checks no S_ISFIFO: 4 jobs with no pool, `+++` written over the file · stated residual: peak > N and a write into that file.
3. Medium · new reach: SIGKILLed relay, or a copy written back after its exit drain · copies stay in a pipe every holder of N keeps alive; a late setsid make ran 4 jobs · bound: at most N-1 copies past the pool until the last holder of N exits; the late-make guard asserts the peak.
4. Low: the client's dev:ino compare with BGA_TOKEN_RELAY under a make-minted pool or an attach relay · compare only for `fifo:/proc/self/fd/` auths.
5. Low: RLIMIT_NOFILE <= 700 gives EINVAL, not EMFILE · any errno falls back to the pair; the line prints strerror.
6. Low: every recipe inherits fd N · fd-leak checkers (valgrind --track-fds) may red; stated.
7. Low: a descendant dropping N (close_fds, sudo, chroot/bwrap without /proc) · ENOENT, -j1 warning, rc 0 (as decided).
8. Low: `token_fault.SYSCALLS` has no fcntl (72) · add it so "dup subpool" can be faulted.
9. Low, pre-existing class: jsgate's 900 floor reached only 200 relays deep.
10. Carried from pass 1: 8 (probe once), 9 (`$real` swapped, 4.4 without fifo), 10 (old fifo-blind clients on `+` lines, suspect), 11 (auth spellings).

The session's answer, no third revision (0 Highs): 1, 2, 3, 6, 7 are stated residuals in the Decision; 3's peak, 4, 5, 8 are folded into Guard, Proof and Files.

## Required Fix

A wrapped link on a plain recipe line of a relayed make >= 4.4 gets the relay's sub-pool, inside its ceiling.

## Out of Scope

make 4.2/4.3 (no fifo); a make that mints its own pool (`UX-1854`).

## Acceptance Test

make 4.4.1 `-j4` under a fifo pool of 4, a wrapped link on a plain line: width > 1 and peak <= the relay's width.
Mutation: the relay hands an fd pair (red).

## Outcome (round 209, 2026-12-06)

### Gap measured

Base `token.c` and `_common.sh` (943c3c85d) under the new guard: 5 of 10 red. make 4.4.1 `-j4 -C work`, plain-line
fake `ld.lld`, pool of 4 (`TMPDIR=<scratch> python3 accept.py`, the guard's `_setup`/`_plain`/`_run`):

```text
style=fifo jobs=1 rc=0 widths=[1] peak=1 vault=b'bca' --jobserver-auth=-2,-2
style=fd   jobs=1 rc=0 widths=[1] peak=1 vault=b'bca' --jobserver-auth=-2,-2
style=fifo jobs=8 rc=0 widths=[1, 1, 1, 1, 1, 1, 1, 1] peak=4 vault=b'cba' --jobserver-auth=-2,-2
```

### Close measured

```text
style=fifo jobs=1 rc=0 widths=[2] peak=2 vault=b'cba' --jobserver-auth=fifo:/proc/self/fd/700
style=fd   jobs=1 rc=0 widths=[2] peak=2 vault=b'cba' --jobserver-auth=fifo:/proc/self/fd/700
style=fifo jobs=8 rc=0 widths=[2, 1, 1, 1, 1, 1, 1, 2] peak=4 vault=b'cba' --jobserver-auth=fifo:/proc/self/fd/700
style=fd   jobs=8 rc=0 widths=[1, 1, 1, 1, 1, 1, 1, 1] peak=4 vault=b'cba' --jobserver-auth=fifo:/proc/self/fd/700
$ python3 -m pytest -n 2 -q <new guard> <ceiling file> <UX-1799 file> <UX-1850 file>
399 passed in 336.09s (0:05:36)
```

Host make 4.3; pinned 4.4.1 and `MAKE_43`. Every case on a TMPDIR named `t m$p`, empty at the end; the walk adds
`(4, procfd)` x 12 seeds (4 land EMFILE on `dup subpool`) and the dup faulted once each by EMFILE, SIGTERM, SIGKILL.
RLIMIT_NOFILE 512: rc 0, the pair, "the sub-pool cannot be offered as fifo (Invalid argument)".

### Mutations (falsify; reverted from the saved copy)

| # | mutation | reddened |
|---|---|---|
| 1 | the relay hands the R,W pair (`if (0 && sub >= 0)`) | 4 of 10: `plain_line_link_runs_wide[fifo/fd-1/8]` |
| 2 | FD_CLOEXEC not cleared on N | the same 4 of 10 (make: ENOENT, -j1) |
| 3 | N a dup of `p[0]`, not `own` | 0: equivalent (see deviations); superseded by the hold below |
| 4 | the wrapper always passes `--style fifo` | `make_43_gets_the_pair_and_ends_0` (make 4.3 rc 2) |
| 5 | no dev:ino compare with `BGA_TOKEN_RELAY` | `check_trusts_..._relays_pipe[another]` |
| 6 | `abort()` where a refused dup falls back | `refused_dup_falls_back...`, `subpool_dup_keeps_the_books[EMFILE]` |

### Deviations

Mutation 3 is equivalent: an anonymous pipe reopened through `/proc` never waits for a partner (`fs/pipe.c`
`fifo_open` skips `wait_for_partner` when `is_pipe`); measured, `os.open("/proc/self/fd/R", O_RDONLY)` with every
write end closed returns in 0.0000 s. The Proof's "will the open block?" holds for any description of N; superseded below.
The relay closes its R,W pair once N exists, so the child holds N alone. `token_fault` labels the dup but not
openat by path: no procfd step opens a path, and an `openat vault` label would move every `begin=" vault"` walk.
A `/proc/self/fd/` auth naming another pipe reads `unrelated pipe pair` (no new verdict, so no doctor row).
Undeclared surfaces: none beyond Files; `dev_sizes.py --check` ok, nothing adopted. `dev_touching.py` selected the
whole suite: 145 failed / 1405 errors are Chrome ports, a missing `tests/ci_reference.json`, and four jobserver
files red at base too (doctor, refused release row, pool fds, report-step fifos), rerun with base `token.c`.

### Verifier hold (opus, on e35a36f53): N shared `own`'s description

Gap: a recipe clearing O_NONBLOCK on fd 700 beside two links (make 4.4.1 -j4) made the relay's reads blocking;
its exit drain never ended: timeout at 30 s twice, 2 of 3 tokens lost (vault b'c'). Fix: N is a fresh
`O_RDWR` open of the pipe, dup'd to >= 700 and closed; the relay never reads or writes it, and `own` stays
O_CLOEXEC, so no descendant holds the relay's description. Guard:
`test_a_recipe_that_clears_o_nonblock_on_fd_n_leaves_the_relays_reads_alone` (rc 0 inside 30 s, vault back,
peak <= 4). A recipe *setting* O_NONBLOCK on N is not run: `own` is already non-blocking, so it changes nothing.

| # | mutation | reddened |
|---|---|---|
| 7 | N a dup of `own` (e35a36f53's route) | `clears_o_nonblock...` (1 of 14 run; 35.2 s) |
| 8 | N a dup of `p[0]` | 0 of 14: equally correct (no descendant reaches `own`); the fresh O_RDWR kept, a writer for any holder |

Mutations 1, 2, 4, 5, 6 rerun on the fix: 4, 5, 1, 1, 2 red. Close: the new guard, the ceiling file and the
UX-1799 file, `369 passed in 340.44s`; `make lint` clean.

Restores: the relay's reads are its own: no descendant can change how they block, so its drain ends and the
books close (bytes read == given back + open acquire rows). `fifo:/dev/fd/N` skips the client's dev:ino compare
(only `/proc/self/fd/` is compared); the relay never writes that spelling.

## Breaker brk402, answered

Gap (`brk402/h.py` at b52982da1: pool 4, wrapped make 4.4.1 -j8, 3 recipes `make -f in.mk -j8` x 12 jobs):
(1, High) a `+` line in a root with no /proc runs its wrapped make -j8 uncapped: `fifo:/proc/self/fd/700` names
nothing, `bga_trusted` fails, make keeps -j8. (2, Medium) a make 4.3/4.2.1 by path stops rc 2 on that auth, under a
pair pool too (`fd:EL`, the doctor's `jobserver-abs-make` remedy). Fix: (1) `bga_noproc_pair`: such an auth whose
path does not resolve is `N,N`, trusted unchecked, -jN dropped; the relay cannot reopen it and joins uncapped,
inside the pool. (2) `relay_main` offers `fifo:` only for a `fifo:` auth in: a pair in is a pair out.

```text
cell (peak; vault 3/3 everywhere)      head          fix
+ -j8, no /proc, fifo | pair vault     24 | 24       4 | 4
+ -j8, no /proc, fd 700 closed         24            3 (make's -j1)
+ -j8, no /proc, fd 700 another FIFO   24            27 (= /proc present, both: UX-1932's class)
abs 4.3 + | plain, 4.2.1 +; pair vault rc2 x3        4 | 3 | 4
abs 4.3 +, fifo vault (UX-1856)        rc2           rc2   (+ nested 4.4.1/4.3/4.2.1, k=0: 4 both)
plain nested 4.4.1, fifo | pair vault  4 | 4         4 | 24 (the cost of 2: main's 24)
```

| mutation | reddened |
|---|---|
| (1) translation off | `..._names_nothing_...[inherited, no /proc]`, `[closed]`: 12 at once |
| (1) still `bga_trusted` / MAKEFLAGS not rewritten | `[closed]`: 12 at once / `[inherited, no /proc]`: "using -j1" |
| (2) `fifo = 0` dropped | `make_43_by_path...[+]`, `[]`; `plain_line_link...[fd-1]`, `[fd-8]` |

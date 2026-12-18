# UX-1464: the proxy FIFOs run into the open-file limit at about 500 elements, mid-creation

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** UX-849 | **Blocks:** — | **Found by:** the jobserver scenario doc, round two, 2026-12-01 | **Serves:** `--jobserver N --plan` on a large project | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_proxies_fit_under_the_open_file_limit.py`

## Motivation

`create_jobserver_proxies` keeps one `O_RDWR` fd per element for the whole
build, and the tracer makes a second set under admission: 2 fds per
element. Under a 1024 soft limit that is about 500 elements.

```text
$ python3 probe.py        # RLIMIT_NOFILE (200, hard), 300 elements, one set
OSError: [Errno 24] Too many open files: '.../px/e197.bst.fifo'
```

198 FIFOs (`e0` to `e197`) were left on disk and the capture died with a raw
`OSError`.

## Decomposition

Input classes: limit above the need, below it and raisable, below it and
the hard limit too low, unlimited; one set or two (admission). Journey:
`bga capture run --jobserver 8 --plan analyze.json` on 600 elements.

## Required Fix

`tools/jobserver/fdlimit.py`: `fit_proxies_under_fd_limit(elements, sets)`
raises the soft limit to `elements * sets + 128`, never past the hard
limit, and raises `ValueError` naming the count, the need and the limit
when it cannot. The tracer's `_fit_proxy_fds(elements, admission)` calls it
once before the first `create_jobserver_proxies` and turns the error into a
`TraceError`.
`create_jobserver_proxies` itself is untouched.

## Out of Scope

Closing proxy fds for finished elements; the fds other subsystems hold.
A `create_jobserver_proxies` that fails mid-creation for another reason
(say `EEXIST`) leaves its FIFOs and fds: the FIFOs live in the capture's
scratch directory, which is removed, and the fds die with the aborted
capture, so cleaning up in the caller would add a second path nothing
reads. Cleaning inside it is `pool.py`, which tracks A and C hold.

## Acceptance Test

400 elements under a soft limit of 256 all get a FIFO; two sets raise the
limit past 800; a hard limit of 300 is refused naming 400 and 300 with no
FIFO on disk; the tracer helper sizes one set or two by admission and turns a refusal
into a `TraceError`; the call site passes the admission flag and fits
before either creation.

## Outcome

## Outcome (round 180, 2026-12-01) — 🟢 Done

**Premise:** held — EMFILE at element 197 of 300 under a limit of 200, 198 FIFOs left.

### The gap, measured

```text
$ python3 -m pytest -q tests/unit/test_the_proxies_fit_under_the_open_file_limit.py   # fix stashed
6 failed, 1 passed
```

The one pass is the premise test: unfitted, 400 elements die with `Too
many open files` and leave between 1 and 399 FIFOs.

### After

```text
$ python3 -m pytest -q tests/unit/test_the_proxies_fit_under_the_open_file_limit.py tests/unit/test_only_the_tracer_reaches_the_jobserver.py
14 passed
```

### Mutations verified red and reverted (8)

| # | mutation | reddened |
|---|---|---|
| A1 | no `setrlimit` | 5 |
| A2 | the need ignores `sets` | 2 |
| A3 | `except OSError` only, so the raw `ValueError` escapes | 2 (the message lacks the count) |
| A4 | the tracer's call replaced by a no-op | 1 |
| A5 | `_fit_proxy_fds` sizes one set under admission | 1 |
| A6 | `_fit_proxy_fds` re-raises the bare `ValueError` | 1 |
| A7 | the call site passes `False` for admission | 1 (read as source text; the capture run is not driven) |
| A8 | the raise passes `(need, need)`, lowering the hard limit | 2 (the hard limit must be untouched) |

`(need, max(hard, need))` survives: this sandbox's kernel refuses to raise
the hard limit, so it behaves like `(need, hard)`. Where the kernel allows
it, the hard-limit-too-low case gets no refusal and reddens.

A first cut with an explicit `hard < need` branch survived its own
removal (the `setrlimit` error carried the same numbers); the branch was
dropped.

### Deviation from the Required Fix

The brief said raise "toward the hard limit"; the raise stops at what
the sets need, since every sandbox child inherits the soft limit. The
brief's "2 fds per element" is the two sets, not two fds in one set.

### Review (2026-12-01)

Gap: the need ignored descriptors already open. Soft 170, 150 held,
`fit_proxies_under_fd_limit(32, 1)` passed (32 + 128 <= 170) and creation
met EMFILE at FIFO 18 (the child itself held 4 more than the 150).
`need` now adds `open_fd_count()` (`/proc/self/fd`, `/dev/fd`, else an
`fstat` probe).

```text
$ python3 -m pytest -q tests/unit/test_the_proxies_fit_under_the_open_file_limit.py
base + 3 new tests:    4 failed, 6 passed    # see below
fixed:                 10 passed
$ ... test_the_proxies_fit_under_the_open_file_limit.py test_only_the_tracer_reaches_the_jobserver.py
fixed:                 17 passed
no open_fd_count in need:         3 failed   # both new cases, the tracer sizing
fallback counts 2 per fd:         1 failed   # the probe-each-slot test
```

Of the 4 base reds, two are the reviewer's scenario (the raise and the
refusal with 150 held: EMFILE at FIFO 18, then no `ValueError`); the other
two fail only because the function or expectation is new (`open_fd_count`
does not exist; the tracer sizing test now expects `elements + SPARE + open`,
read in the child).

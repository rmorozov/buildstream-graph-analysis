# UX-1855: a row names a token of the injected pool, never a copy

**Priority:** High | **Status:** 🟢 Done | **Depends on:** the researcher's S1 reproduction | **Found by:** the below-make design, architect 2026-12-06 (`/mnt/project-files/below-make-enforcement/design.md` §6) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_row_names_a_token_of_the_injected_pool.py`

## Motivation

Suspect S1, by reading (design §3): a wrapped tool under any pool a make minted trusts that pipe or FIFO
(`token_check`) and writes `acquire` rows for bytes that are not pool tokens. Killed, the audit refunds those bytes
into the vault, which mints tokens. The wrapper relay avoids it only by clearing the ledger variables for its
subtree; the gate cannot clear the environment of make's children.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`run`, `relay`, `dtlto`), `tools/native_trace/bwrap_shim.py`, the protocol
page
guards: S1's repro (a 4.3 `MAKEFLAGS += -j8` element whose recipe runs the `ld.lld` wrapper, SIGKILLed holding
tokens); a wrapped tool directly under the injected pool
gap: rows are written for any trusted auth, not for the injected pool's
track: judgement (opus, systems)

## Required Fix

The shim exports `BST_TRACE_JOBSERVER_POOL=<dev:ino>` of the auth it injects. `run`, `relay` and `dtlto` write ledger
rows only when their auth resolves to that pool. Any other pool is copies: no rows and no refund.

## Out of Scope

A pool the gate attached (`UX-1854`), which this row makes safe to feed.

## Acceptance Test

`tests/unit/test_a_row_names_a_token_of_the_injected_pool.py`: S1's repro, with the broker's `final` `surplus` at 0
and `balanced` true; a wrapped tool directly under the injected pool still writes its rows. Mutation: compare against
the auth's spelling instead of dev:ino (the copy rows return, surplus > 0: red).

## Outcome (round 206, 2026-12-06) — 🟢 Done

**Premise:** held — under a pool a make minted, the `ld.lld` wrapper booked copies; SIGKILLed, the audit refunded
them into the injected vault.

### The gap, measured

```text
$ REPO=$PWD python3 /mnt/project-files/below-make-enforcement/s1/s1_repro.py /usr/bin/make fd   # and client44 fifo
== /usr/bin/make fd
ld.lld rows: [('acquire', 4, 22625), ('acquire', 2, 22626), ('release', 2, 22626)]
broker final: {'pool': 3, 'vault': 7, 'outstanding': 0, 'lent': 0, 'debt': 0, 'surplus': 4, 'balanced': False, 'unknown': None}
== client44 fifo
ld.lld rows: [('acquire', 4, 25294), ('acquire', 2, 25295), ('release', 2, 25295)]
broker final: {'pool': 3, 'vault': 7, 'outstanding': 0, 'lent': 0, 'debt': 0, 'surplus': 4, 'balanced': False, 'unknown': None}
```

Four copy bytes of make's `-j8` pool were refunded into a vault of 3: 7, surplus 4. Spelling cannot tell them
apart: make 4.3 handed `--jobserver-auth=3,4` and reset to `-j8` gives its children `--jobserver-auth=3,4` on a new
pipe (`pipe:[1511880]` injected, `pipe:[1513570]` seen by the recipe). A FIFO bind keeps `dev:ino`: `65024:1393140`
on the host and through `unshare -Urm` + `mount --bind`.

### After

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_row_names_a_token_of_the_injected_pool.py
============================== 15 passed in 7.12s ==============================
```

With `BST_TRACE_JOBSERVER_POOL` from the shim's `injected_pool_id`: copies under make 4.3 fd and 4.4.1 fifo write
no row (widths 5 and 3 still ran) and the broker's `final` reads surplus 0, balanced; the direct tool under the
injected pool still books `acquire`, its dead holder refunded, balanced. Per client on a FIFO pool of 3, rows with
tokens / bytes home: run 2/3, relay 2/3, attach 2/3, dtlto 6/3 when the variable names it, 0/3 for another
`dev:ino`. Unset, the harness still reads surplus 4: today's behaviour, kept for an older shim or a harness.

### Verifier holds, answered

| # | hold | answer |
|---|---|---|
| 1 | only `run`'s call site guarded | a case per client, injected and copy; B1-B4 below |
| 2 | `rel.startswith("..")` takes a name `..js` as outside the bind | `rel == ".." or rel.startswith("../")`; B5 |
| 3 | an unresolved id sets nothing, says nothing | `--unsetenv` plus one `bga:` stderr line; B6 |
| 4 | the grown size cell | declared below |

### Mutations verified red and reverted (9)

| # | mutation | reddened |
|---|---|---|
| A0 | `book_injected_only` never clears the ledger (the gap) | S1 copy ×2, each client's copy ×4: 6 failed |
| A1 | the shim exports the auth's spelling, `token.c` compares its own | copy[4.3-fd] (copy rows return), shim export, fifo bind ×2, each client's injected ×4 (the test sets `dev:ino`): 8 failed |
| A2 | rows cleared for every pool, the injected one too | direct (`no holder found to kill`), each client's injected ×4: 5 failed |
| B1 | `run`'s call removed | run-copy, S1 copy ×2: 3 failed |
| B2 | `relay`'s call removed | relay-copy: 1 failed |
| B3 | `relay --attach`'s call removed | attach-copy: 1 failed |
| B4 | `dtlto`'s call removed | dtlto-copy: 1 failed |
| B5 | `rel.startswith("..")` restored | fifo bind[`..js`]: 1 failed |
| B6 | no `--unsetenv` for an unresolved id | the unset case: 1 failed |

Each applied to `token.c` / `bwrap_shim.py`, 15 tests run, both restored from a copy: 15 passed. A1 stays green on
4.4.1 fifo by construction: its minted `GMfifo` path is never the injected spelling.

### Deviation from the Required Fix

None. The shim sets the variable beside the ledger in the wrapper mount, the only place a ledger is named.
`bwrap_shim.py`'s `file_lines` cell moves up 28 (2002 -> 2030, `injected_pool_id` and `_pool_env`), accepted by the
verifier; the variable has its row in `docs/design/areas/tools-native_trace.md`.

```text
$ python3 -m pytest -n 2 -q <dev_touching.py --base t1853 --list, 165 files, in two runs>
====== 1 failed, 4690 passed, 26 skipped, 5 warnings in 573.21s (0:09:33) ======   # the inventory row, then added
======================= 649 passed, 2 skipped in 46.52s ========================   # the 47 the docs added, inventory, guard, shim
$ python3 -m pytest -n 2 -q <the 64 of those naming bwrap_shim, after the holds>
=========== 1570 passed, 22 skipped, 4 warnings in 348.26s (0:05:48) ===========
$ make lint            -> clean: 630 finding(s) match tests/quality_baseline.json
$ python tools/dev_sizes.py --check  -> sizes ok: 190 file(s) measured
```

**Breaker, answered.** `injected_pool_id` read an auth past ` -- ` and no `--jobserver-fds`; it now reads the last
auth or fds word before ` -- `, as `token.c` does. Two cells; each half removed reds one.

# UX-1516: there is no `bga jobserver doctor` that checks what the wrapper will check

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** `UX-1512` | **Found by:** the jobserver robustness overview of 2026-12-01 (Ruslan's thread "Assess jobserver robustness after hardening", https://claude.ai/artifact/QXCbwkyt7Cs4G8aTQRkhD1) | **Serves:** R4 | **Topic:** cli | **Area:** tools | **Shape:** mechanical | **Reading:** container

**Guard:** `tests/unit/test_the_doctor_names_each_refusal.py`

## Motivation

Row 19 of the jobserver scenario doc (2026-12-01), taken by no round. When a pool does not
reach a tool, the reasons sit in the wrapper's trust checks (auth style, fd pair, FIFO type,
`MAKEFLAGS` dropped by a recipe) and nothing runs them on demand.

## Decomposition

surfaces: `bga` CLI; the wrapper's `bga_trusted` (or the helper from `UX-1512`)
guards: one case per refusal reason
gap: reuse, not a second copy of the checks
track: bounded

## Required Fix

`bga jobserver doctor` runs the same checks the client runs, inside the caller's environment,
and names the first that fails.

## Out of Scope

Fixing the environment it diagnoses.

## Acceptance Test

Each refusal (closed fd, regular file, unrelated pipe pair, missing auth) is named.
Mutation: let the doctor use its own copy of the checks and change one (red parity).

## Decision

Architect, 2026-12-02.

```text
Route:     UX-1512's helper gains `bga-token check`, the very function `run` calls before acquiring (auth parse, fd
           open, FIFO type, one pipe by dev+inode), stopping before any read; `bga jobserver doctor` (bga/cli.py) execs
           the prebuilt or compiled helper in the caller's environment, names the first failing check or "trusted"
Rejected:  a Python copy plus a parity guard; `_common.sh`'s bga_trusted (UX-1512 moves the checks out of shell);
           reading a token to prove the pool live
Files:     tools/native_trace/token.c; bga/cli.py; tests/unit/test_the_doctor_names_each_refusal.py (new)
Guard:     tests/unit/test_the_doctor_names_each_refusal.py - no auth, closed fd, regular file, unrelated pipe pair,
           missing fifo: path each named; the vault's readable count unchanged across every case
Mutation:  drop the inode check in the shared function; make check read a byte
Class:     product (R4)
Invariant: the doctor never takes a token: vault readable before == after
```

Estimate ~40 C + 50 Python + 90 test lines, opus. After UX-1512.

## Outcome (round 184, 2026-12-02)

### The gap, measured

At `1f7ff9db5`: no `bga jobserver`; `bga-token check` was a usage error; the hook's `jsauth=` read past `--`,
so it and the helper judged different words for one MAKEFLAGS (`" --jobserver-auth=fifo:/B -- --jobserver-auth=fifo:/A"`).

```text
$ MAKEFLAGS=... bga-token check                     usage: bga-token run ... | relay ... | as ...   rc=2
1f7ff9db5 hook.so   jsauth=fifo:/A                  this tree's hook.so   jsauth=fifo:/B
```

### The close, measured

`bga jobserver doctor` execs `bga-token check` (`--helper`, else `$BGA_TOKEN`, else this tree's, built) with the
caller's fds; `check` is `last_auth` + `token_check` + `vault_open`, the calls `run` and `relay` make, then one
`FIONREAD`, no read. `token_check` now returns which rule refused. The gate line is `gate_state`, the function
`gate_green` (the relay's) now wraps. The hook stops at `--` and splits on `\n`, as `last_auth` does; an empty last
word is no auth in both. Acceptance, one CLI run per case, a FIFO vault seeded with 3 on fd 7:

```text
 -j4                                     verdict  refused: no auth
 -j4 -- X=--jobserver-auth=fifo:vault    verdict  refused: no auth
 fifo:gone                               verdict  refused: missing fifo
 fifo:<regular file>                     verdict  refused: not a fifo
 --jobserver-fds=8,8 (a regular file)    verdict  refused: not a pipe
 8,9 (9 closed)                          verdict  refused: closed fd
 5,6 (two FIFOs)                         verdict  refused: unrelated pipe pair       rc=1
 fifo:vault / 7,7                        verdict  trusted: one FIFO 65024:1280787, 3 token(s) idle in it
 vault readable after all: 3
inside a capture: subpool  adaptive ('bogus' is none of off|ceiling|widen|adaptive) / gate  none|green|missing|stale
$ python3 -m pytest -n 1 -q tests/unit/test_the_doctor_names_each_refusal.py
6 passed in 6.78s
$ python3 -m pytest -n 1 -q <51 touched-selector files naming the helper, the hook, the parser or the help>
2 failed, 1272 passed, 26 skipped in 494.70s   # no Unreleased CHANGELOG row, `jobserver` off docs/README.md
$ python3 -m pytest -n 1 -q <those two guards: front door, release state>      56 passed in 2.47s
```

The signal walk traces `check` from exec (`token_fault.trace(begin="")`, 71 syscalls) and sends SIGTERM, then
SIGKILL, at each: the vault holds 3 after all 142; a SIGTERM at `exit_group`, past the last pending look, exits 0.

### Mutations

| mutation | reddened | run |
|---|---|---|
| hook takes the first auth word (`word == NULL &&`) | `test_check_judges_the_word_the_hook_writes` | 1 failed, 5 passed |
| `last_auth` reads past `--` (`break` -> `continue`) | `test_check_judges_the_word_the_hook_writes` | 1 failed, 5 passed |
| `check` reads one byte and keeps it | refusals, both signal walks, parity | 4 failed, 2 passed |
| `token_check` drops the inode match | `test_each_refusal_is_named_and_no_case_takes_a_token` | 1 failed, 5 passed |
| reverted from copies | | 6 passed |

### The verifier's hold, answered

The 512-byte bound is the hook's buffer, kept: `AUTH_MAX` is 512, so a last word of 512 bytes or more is no pool to
`run`, `relay` and `check` (`auth too long`) as to the hook (no `jsauth=`). The hook parses `R,W` with `fd_number`,
digits only up to `INT_MAX`, as `parse_pair` does. `check` writes a control byte or `\` it echoes as `\xHH`; an
unwritten answer is exit 3. The doctor reads only its five keys; no verdict, any other exit, or its own stdout
refusing (ENOSPC) is exit 2. The verifier's `parity.py`: 22 of 25 agree; the 3 that differ are that script's artefacts
(`splitlines()` splits `\v`/`\r`; it does not unescape).

```text
$ bga-token check >/dev/full                                           rc=3
$ bga jobserver doctor >/dev/full                                      Error: ... No space left on device   rc=2
BST_TRACE_JOBSERVER_GATE=$'/a\nverdict\tpwned'                         gate     missing: /a\x0averdict\x09pwned
```

| mutation | reddened | run |
|---|---|---|
| F1 `!auth ? NO_AUTH` (empty auth is malformed) | refusals | 1 failed, 6 passed |
| F2 `GATE_RED` returns `GATE_MISSING` | policy and gate | 1 failed, 6 passed |
| F5 the hook's `fd_number` skips `+` | parity | 1 failed, 6 passed |
| F5 `AUTH_MAX` 4096 | refusals, parity | 2 failed, 5 passed |
| F6 `put_text` escapes nothing | echoed value / unwritten answer | 1 failed, 6 passed |
| F7 `check` ignores a failed flush; the doctor catches only `ValueError` | the same | 1 failed, 6 passed each |
| Breaker 184: in a relayed recipe it said `not inside one` and `one FIFO`; the relay's `BGA_TOKEN_RELAY=N@dev:ino` dropped | relayed recipe: names the relay, width 3, its pipe | 1 failed |
| reverted from copies | | 7 passed in 7.98s |

**Deviation:** `hook.c`, `UX-1542`'s code, changed. Measured on make 4.3, `make -j2 'X=a --jobserver-auth=fifo:/evil'
'Y=a -- b'` passes the recipe `MAKEFLAGS=[ -j2 --jobserver-auth=3,4 -- Y=a\ --\ b X=a\ --jobserver-auth=fifo:/evil]`:
`1f7ff9db5`'s hook wrote `jsauth=fifo:/evil`, this one `jsauth=3,4@15:12524932`, and `check` judges `3,4` (trusted).

# UX-2233: a privileged launch binary clears the keeper's death signal

**Priority:** Low | **Status:** 🔴 Not Started | **Depends on:** UX-2220 | **Found by:** breaker on the UX-2220 keeper-death fix, round 224, 2026-12-18 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_the_bst_patch_refuses_moved_code.py

## Motivation

`PR_SET_PDEATHSIG` is cleared when exec runs a setuid, setgid or file-capability binary, so a SIGKILLed keeper leaves
such a launch binary alive: a `g+s nogroup` copy of `sleep` stayed in S after `kill -9` of the keeper, while
`/bin/sleep` went to Z. bst is a Python entry point, so this bites only a privileged wrapper.

## Decomposition

surfaces: `tools/jobserver/keeper.py`, `tools/jobserver/bst_patch.py`'s launch resolution
input classes: plain, setgid, file-capability launch binary
guards: a privileged launch binary is refused or reported before the capture starts

## Decision

UX-2232's Decision (round 241) carries this row; its Guard names this row's cells.

## Required Fix

The patch's preflight refuses (or names) a launch binary whose exec would clear the death signal.

## Out of Scope

Privilege changes bst makes after exec.

## Acceptance Test

A `bst` whose `#!` interpreter is setgid to another group is refused by the preflight with one line naming why; a setgid
script, which keeps the death signal, is not (container). Reworded in round 241: the kernel ignores a script's own bits.

## Outcome (round 241, 2026-12-22)

**Premise:** held for setgid. As root, a setuid-root and a `cap_net_raw+ep` interpreter keep the death signal (`probes/pdeath.py`
reads 9), so the check reads the signal and no mode bit.

### The gap, measured

pip BuildStream 2.8.2 in a venv; `bst-sg` is its `bst` with a `#!` copy of python that is setgid to group 65534:

```text
base 16c4f0bd9   bst      preflight passes, 2.8.2
                 bst-sg   preflight passes, 2.8.2
```

### The close, measured

```text
bst      preflight passes, 2.8.2
bst-sg   bga: bst-patch: refused: the keeper's death signal did not reach .../bin/python3.99 (setuid, setgid, file
         capabilities, or a wrapper that forks), so bst would outlive a killed keeper
$ pytest -q -n 2 tests/unit/test_the_bst_patch_refuses_moved_code.py tests/unit/test_every_signal_to_the_keeper_ends_with_a_verdict.py
91 passed, 1 skipped
```

The setgid cell runs as root or as a user with a second group (uid 1000, groups 1000 and 4), the setuid one as root; both
skip under no_new_privs. 60 preflights off the main thread beside 3 allocating threads: 0 failed. The 29 hooked objects and
their digest table are unchanged.

### Mutations verified red and reverted (2)

| # | mutation | reddened |
|---|---|---|
| A1 | the check never reads the death signal | 3 of 58: setgid, setuid and the forking wrapper (`DID NOT RAISE Refused`) |
| A2 | the preflight never sets it | 4 of 58: the three that keep the signal, refused; the paused child |

### Review: two verifiers on a14f884f0

Restores: a preflight that cannot run its check is one `BstPatchRefused` line, never a traceback; and the refusal is the
kernel's answer, true for each way the signal is lost. An INT to the check's child before its exec raises there, which
`subprocess` turns into a `SubprocessError` (5 of 300 real preflights); it is caught now. A `#!` wrapper that forks was
refused too, with a reason that named only ids.

| # | mutation | reddened |
|---|---|---|
| R1 | the preflight catches `OSError` alone | 1 of 58: an INT to the paused child (`SubprocessError`) |
| R2 | the check reads `egid != gid` | 2 of 58: setuid to another user, the forking wrapper |
| R3 | the check reads `st_mode & 0o6000` | 2 of 58: setgid to our own group, the forking wrapper |
| R4 | the check reads any id change | 1 of 58: the forking wrapper |

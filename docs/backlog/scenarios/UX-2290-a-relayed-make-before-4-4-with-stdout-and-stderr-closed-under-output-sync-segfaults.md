# UX-2290: a relayed make before 4.4 with stdout and stderr closed, under output sync, segfaults

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 228 (lane W), building UX-2063's guard on `3f39e7b10`, 2026-12-18 | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** tests/unit/test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py

## Motivation

The wrapped `make -f o.mk -j8 -Orecurse`, fds 1 and 2 closed, under a pool of 4 and no preload: the relay drops
`-j8` and hands make `--jobserver-auth=R,W`. Make 4.2.1 ends rc 137 (it grows until the kernel kills it) and make
4.3 rc 139 before any job runs. The same `make -j8 -Orecurse` unwrapped ends rc 0.

```text
plain 4.3, fds 1-2 closed, `make -f o.mk -Orecurse` (no -j):              rc 139
plain 4.3, the same with MAKEFLAGS=" --jobserver-auth=11,12":             rc 139
plain 4.3, the same with " -j2":                                          rc 0
plain 4.2.1, `make -f o.mk -Orecurse` under RLIMIT_AS 2 GiB:              rc -11 (4.4.1: 0)
```

The crash is make's own (output sync with both streams closed and no width); the relay reaches it by dropping the
width make would otherwise run with. J3': a build plain make completes fails under bga.

## Decomposition

surfaces: `relay_main` (`tools/jobserver/client/token.c`), `bga_run_make` (`wrappers/_common.sh`)
input classes: make 4.2.1, 4.3; fds 1 and 2 closed together; `-O` line, target, recurse; relayed, attached
guards: the relayed closed-stdio cells of UX-2063's trust-rule walk
track: judgement - what width a relayed make with no streams may carry without minting

## Required Fix

A relayed make 4.2.1 or 4.3 with fds 1 and 2 closed under `-O` ends as `make -jN -O` would, unwrapped.

## Out of Scope

- make 4.4.1: not affected (rc 0 above).

## Acceptance Test

`test_a_make_with_stdio_closed_keeps_its_pool_off_stdio.py`'s relayed walk, version-parametrized: 4.2.1 and 4.3 `+`
lines with fds 1+2 or 0+1+2 closed under -Otarget and -Orecurse end rc 0, peak at most 4, the vault its seed; the
no -jN `as --hold` cells (`make -Orecurse`, fds 1+2 closed) end rc 0 on both.

## Outcome (round 233, 2026-12-19) — 🟢 Done

**Premise:** held — with fds 1 and 2 both closed, 4.2-4.3 under -O recurse through setup_tmpfile until the stack
overflows; the relayed route (and the no -jN `as` route, breaker pass 1 #3) reach it.

### The gap, measured

At b9c799cbc (token.c, wrappers/_common.sh at base), this commit's test file, `-k "2] or no_width" --tb=line`:

```text
(('relay', '4.2.1', '+', ('-Orecurse',), (1, 2)), 139, 0, 0, [43, 43, 43], '')     rc, peak, ran, vault
(('relay', '4.2.1', '+', ('-Otarget',), (1, 2)), 2, 0, 0, [43, 43, 43], '')
(('relay', '4.3', '+', ('-Orecurse',), (1, 2)), 139, 0, 0, [43, 43, 43], '')
(('relay', '4.3', '+', ('-Otarget',), (1, 2)), 2, 0, 0, [43, 43, 43], '')
(the same four with fds 0+1+2 closed: 139, 2, 139, 2)
('4.2.1', -11, 0, 0, [43, 43, 43], '')                                              no -jN, `as`
('4.3', -11, 0, 0, [43, 43, 43], '')
```

### After

`stdio_hold()` (relay_main's child, and `as --hold` from `bga_make_exec`) leaves fd 1 closed and gives fd 2 a
read-only /dev/null: F_GETFD answers, writes fail EBADF, and -O never sees both streams gone. Same command as UX-2291:

```text
110 passed in 52.04s
```

### Mutations verified red and reverted (3)

| # | mutation | reddened |
|---|---|---|
| (4) | `stdio_hold` returns before it fills | 17 failed, 93 passed: the ten cells above among them |
| (4b) | keeps fd 0 instead of fd 1 | 6 failed, 104 passed: talk cells only (fd 2 still filled, so no crash cell) |
| wrapper | `bga_make_exec` drops `--hold` | 2 failed, 108 passed: the two no -jN cells |

### Deviation from the Required Fix

None.

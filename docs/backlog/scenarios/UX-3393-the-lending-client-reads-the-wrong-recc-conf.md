# UX-3393: the lending client reads a recc.conf that recc does not

**Priority:** Medium | **Status:** 🔴 Not Started | **Found by:** `UX-3180`'s second attack, 2026-12-25 | **Serves:** R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** `tests/unit/test_a_compile_on_the_farm_lends_its_token.py`

## Motivation

`recc_has` in `tools/jobserver/client/token.c` looks for `<prefix>/etc/recc/recc.conf`. recc reads `<prefix>/../etc/recc/recc.conf`, which is `/etc/recc` for
a recc under `/usr`. So a `cache_only`, `runner_command` or `verify` set there is missed, and a compile that runs here lends its token: one job
past the pool's width for as long as it compiles. Traced in recc's source and seen with another setting in `UX-3180`'s attack 8.

## Decomposition

surfaces: `tools/jobserver/client/token.c` (`recc_has`)
inputs: each place recc reads, in its order; a recc in `/usr/bin`, in a prefix of its own, behind a symlink; no file
gap: the place was guessed, not read from recc's own `--help` or source
track: bounded

## Required Fix

The client reads the places the pinned recc reads, in that order.

## Out of Scope

A prefix compiled into another build of recc, which cannot be seen from outside: said in the guide.

## Acceptance Test

With `cache_only=1` in `/etc/recc/recc.conf` and recc in `/usr/bin` a compile lends nothing. The old path reddens it.

## Outcome

The gap, on `a1ca0be3b`: the client read `<dir of recc>/../etc/recc/recc.conf`, so `/usr/etc/recc` for `/usr/bin/recc`. The pinned recc, under strace:

```text
$ HOME=/root/hh RECC_CONFIG_DIRECTORY=/cfgd strace -f -e trace=file .../7h05jis8...-buildbox-1.4.7/bin/recc /usr/bin/cc -c x.c
openat("/nix/store/7h05jis8...-buildbox-1.4.7/../etc/recc")  openat("/root/hh/.recc")  openat("/cfgd")  openat("./recc")
$ strings -a recc | grep '/nix/store.*buildbox-1'     # 1.4.7, then 1.4.32: the prefix is compiled in
/nix/store/7h05jis8vbm397r7nn5w2fs42fd3cp29-buildbox-1.4.7
/nix/store/sjbp74m4bbnwrbxiixfmy79j2c5crh8k-buildbox-1.4.32
```

`recc/env.cpp` (`evaluate_config_locations`): the prefix, `RECC_CONFIG_PREFIX_DIR`, home, `RECC_CONFIG_DIRECTORY`, `./recc`; the last one wins. The client
now reads the first as `<dir of recc>/../../etc/recc`, links resolved; the rest it had right.

```text
$ python3 -m pytest -n 2 -q tests/unit/test_a_compile_on_the_farm_lends_its_token.py -k "conf or installs or etc"
30 passed
```

| mutation | failed |
|---|---|
| the old path, `<dir of recc>/../etc/recc` | 9 |
| links are not resolved | 5 |

**Deviation:** none. The guide says that a prefix other than the install's own is not seen.

# Round 203 - the wrappers lane: the classifier landed, the wrapper rewrite reverted to UX-1851

Run on 2026-12-05 on `claude/project-thread-q76t8m` (base `main` at `973fd4d6a`, HEAD `a04d89702` at close). The steward
assigned the lane (PR #392). Five rows were closed by their own commits and are not moved here. The gate
(`make push-check`) and the push are the session's; the steward catches up and merges. Breaker pass 4 on `a04d8970` is
answered in its own commit. The steward's breaker pass 4 on `03327d6b` (2026-12-06) found two High regressions in the
rewrite, so `_common.sh` and its tests went back to main `b05a49b2`. The rows it closed are open again, with a note
naming `03327d6b` as their record, and the rewrite is `UX-1851`. The escape classifier (`jobs_word`, its Codex fixes)
stayed. The sections below describe the rewrite as measured at `03327d6b`. The steward's breaker brk392f on `a5bdbe9d`
(2026-12-06) found the classifier's UNREAD rule named no command-line MAKEFLAGS width (C1, C1b) and UX-1852's fix
peaked 8 under 4 (E1, X1); both went back to main's behaviour, UX-1852 is open again with the attempt noted, and the
classifier's 4.2.1 false rows are `UX-1913`. brk392g on `9ba153e7` found an append holding `$` dropped whole (A1, High: a literal -j8 make
resets on unnamed, peak 8 under 4; A2 the wrong width), and GNUMAKEFLAGS rows where make keeps the pool (B1). Ruslan
chose one bounded fix: `jobs_word` now reads a fold under two expansions of its references and is unknown only where
they disagree, or where nothing but a reference could supply a width (`UX-1914` too); GNUMAKEFLAGS' `?=` is a no-op
once argv set it and unknown otherwise, its `:::=` unknown, and a value's trailing blank is -j's empty argument. Every
new guard row is read off make 4.4.1; five mutations redden it (7, 3, 6, 6, 1 of 103). B1's 4.2.1 and `-j+8` rows,
which need make's version, are `UX-1915` in round 206. `make push-check`'s touching selector does not pick
`test_no_round_number_is_in_code.py` for a `pool_escapes.py` diff, so a round number in its comments reds only on CI.

```text
closed        UX-1845 (the classifier)
reopened      UX-1710 UX-1711 UX-1712 UX-1713 UX-1714 UX-1847 (the wrapper rewrite, UX-1851)
filed         UX-1840 UX-1841 UX-1842 UX-1843 UX-1844 UX-1846 UX-1848 UX-1849 UX-1850 UX-1851 UX-1852 UX-1913; UX-1790..UX-1795, a review pass
reverted      UX-1852's substitute-in-place (E1, X1: sibling sub-makes peak 8 under a pool of 4) and UX-1845's command-line rule (C1)
index         derived: `dev_close_task.py --counts` (printed, not committed)
```

## What closed, then reopened

- `UX-1710` - a command-line `GNUMAKEFLAGS`, or a shell-assigned one, is read as a fold of its own (`bga_fold_swap`),
  before `MAKEFLAGS`. `MAKEFLAGS` outvotes it; an option `-j` beats both. `?=` sets `GNUMAKEFLAGS` only when the
  environment did not hold it. After: `make GNUMAKEFLAGS=-j8 all`, FIFO pool of 4: peak <= 4, every row the relay's at
  width 8 (`UX-1710` Outcome).
- `UX-1711` - an assignment make expands or runs (a name or value holding `$` or `\`, or a `!=` on either) is left to make
  and named on stderr; the wrapper execs make untouched. Premise held; the `+=` clause did not reproduce as stated, and
  the deviation is in the task file's Outcome.
- `UX-1712` - the wrappers' pattern scans read bytes under `LC_ALL=C`; each tool gets its locale back through `bga_exec`.
  Before: bash 5.2 under `LC_ALL=C.UTF-8` returned four different heap outputs for one input; after: the same bytes
  (`c3 5c 5c 3f`) four times. `test_a_wrappers_scans_read_bytes_whatever_the_locale.py`: 13 passed.
- `UX-1713` - a response file's words go into one buffered string, each ended by `\037`, and are split once at launch.
  Linear in words: `a b` a line, 20000 -> 80000 words, dash 0.102 -> 0.403 CPU s (x4.0 per 4x), bash 0.412 -> 1.643
  (`rsp_t.py`, scratch, best of two).
- `UX-1714` - `bga_json`'s seven controls are found by two IFS splits zipped, not one copy of the rest per control.
  Linear: `"abcdefghi\t"` dash x3.4 to x4.2 per 4x, bash x3.7 to x4.1. A differential against `json.dumps` over 307
  random values: 0 differ, dash and bash, C and C.UTF-8. Deviation, from the task file: the zip costs one fork, once per
  process, only for a value holding a control.

## Breaker

The breaker ran four passes on this lane's diff. Each pass's findings were answered in a commit of the lane, or filed as a row.

- Pass 1, on `36309cb3`: six findings - `GNUMAKEFLAGS ?=` over a set word escaped; an isspace-led name escaped; the
  quadratic blank strip; `?=` twice; `+=` past `--`; bash's `\001` IFS poisoned the q7 cache. Answered in `c7b7784d`.
- Pass 2, on `c7b7784d`: two HIGH escapes (isspace after the name or the operator; peak 8 under a pool of 4) and one
  widening, answered in `4f16c5ec`. Two LOW findings filed.
- Pass 3, on `4f16c5ec`: the name strip reopened an escape (`MAKEFLAGS\v=-k`, peak 8), plus two pre-existing: `GNUMAKEFLAGS+=-j2`
  then `?=-j9` (peak 9), and an empty `MAKEFLAGS+=` last, which segfaults make. Answered in `a04d8970`.
- Pass 4, on `a04d8970`: `MAKEFLAGS+=-` regressed make 4.3 (it re-applies its inherited -j past a kept `+=`, peak 9);
  the dash now stands only after the user's own empty append. Two pre-existing filed (`UX-1843`, `UX-1844`).
- Pass 5, on `5711c345`: that rule left 174 of 3615 argvs segfaulting make 4.4.1 (every assignment left `?=` or an
  empty `+=`); the scan now keeps one `MAKEFLAGS+=-` exactly then, and a guard runs make on 223 argvs.
- Pass 6, on `3ae6f790`: the segfault closed (0 of 3615, 0 of 14000), but dropping still let `-t`/`-k` reach
  sub-makes; the emptied append is now always `MAKEFLAGS+=-`, its 4.3 cost recorded on `UX-1843`.
- The steward's breaker on the catch-up, pass 1 on `7e737b80` and pass 2 on `b2c9285d` (its own thread's reports):
  pass 2 found each spelling-level answer reopened a shape (N1-N7). At the steward's request the scan now fails
  closed: an unread word relays, a dropped -j relays where the fold reads none, GNUMAKEFLAGS is never read as set
  before, and no `--help` probe runs. Pass 3 on `1c80b198` found that keeping an option's -j beside an unread value
  (`UX-1847`'s first answer) is itself an escape (H1-H3): only a refused -j now execs untouched, every other width
  relays, and -j1 stays serial. `UX-1845`, `UX-1847` closed; `UX-1846`, `UX-1848`, `UX-1849`, `UX-1850` filed.

## Verifiers

None ran. The five rows were the session's own judgement rows, which the architect did not shape, and no verifier of
any model or effort read them. The breaker passes above are the round's only independent reading.

## Filed

- `UX-1840` - a wrapper's strip of leading blanks before a `MAKEFLAGS` name is quadratic in dash.
- `UX-1841` - a `MAKEFLAGS +=` after a value holding `--` is read as if make regenerated it (the over-read after `--`).
- `UX-1842` - `bga_json` in bash drops a `\001` or `\177` under a caller's IFS or a later locale.
- `UX-1843` - make 4.3 re-applies its inherited width past a kept `MAKEFLAGS` append, outside the relay.
- `UX-1844` - an emptied `MAKEFLAGS` override hides the pool's auth from sub-makes.
- `UX-1846` - an eval option carries a MAKEFLAGS width the scan never reads.
- `UX-1848` - a MAKEFLAGS value make expands to a width escapes the pool (main too).
- `UX-1849` - a `-j1` beside a MAKEFLAGS append is no pin (main too).
- `UX-1850` - a width past the relay's 999999 execs make untouched, and make hangs (main too).

A review pass rode this round when the closed-row window had reached 26 (review 46 at 1488, then 1514). It filed
`UX-1790` (`jobserver-protocol.md:31` against this lane's `make` rules), `UX-1791` (this document's own counts, `:37`
and `:74`), `UX-1792`, `UX-1793`, `UX-1794`, `UX-1795`, all open. #397 landed review 47 at marker 1519 first, and the
cadence guard passes on it, so this pass keeps its six rows and has no review entry of its own.

## Agents

`docs/audits/agent-runs.md`: seven rows for round 203. Cells the brief did not give are `unknown`, not estimated.

| role | model | effort | task | outcome | cost |
|---|---|---|---|---|---|
| session | unknown | unknown | `UX-1710`..`UX-1714` judgement rows | five closed, three filed | unknown |
| breaker | unknown | high | the round's diff, pass 1 on `36309cb3` | six findings, answered in `c7b7784d` | unknown |
| breaker | unknown | high | pass 2 on `c7b7784d` | two HIGH, one widening, answered in `4f16c5ec`; two LOW filed | unknown |
| breaker | unknown | high | pass 3 on `4f16c5ec` | three findings, answered in `a04d8970` | unknown |
| breaker | unknown | high | pass 4 on `a04d8970` | 1 HIGH regression answered; `UX-1843`, `UX-1844` filed | unknown |
| breaker | unknown | high | pass 5 on `5711c345` | 1 HIGH regression (segfault), answered | unknown |
| breaker | unknown | high | pass 6 on `3ae6f790` | 1 MED (options reach sub-makes), answered | unknown |
| triager | unknown | medium | CI red on round 203 | red classed real: the missing round document | unknown |
| closer | haiku | medium | round 203 close | no rows moved; this document, ledger rows, register, history and README link written | unknown |

# UX-1851: the make wrapper fails closed on a width it cannot prove

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** round 203's wrappers lane, reverted after the steward's breaker pass 4 on 03327d6b (brk-c15, /mnt/project-files/steward-breaker-2026-12-04/brk-c15/pass4/REPORT.md) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Guard:** none — joined into UX-1848; the guard is that row's

## Motivation

`_common.sh` on main reads a command-line MAKEFLAGS assignment and nothing else. GNUMAKEFLAGS, an expanded or
`!=` assignment and isspace-led names all escape the pool (`UX-1710`..`UX-1714`, `UX-1847`). Round 203 rewrote the
scan over four breaker passes; the last head is `git show 03327d6b:tools/jobserver/client/wrappers/_common.sh`, its
guards in `03327d6b`'s `tests/unit/test_a_makes_own_width_is_a_ceiling_inside_the_pool.py`. Pass 4 found two High
regressions in it, so it was reverted and lands here as one row:

- R1: an unread `MAKEFLAGS+=` keeps its literal -j. `'MAKEFLAGS+=-k$(E) -j8'` peaks 8 under 4, and
  `'+=-k$(E) -j'` runs 64 of 64 targets at once. Main drops the -j and relays.
- R2: dropping a literal -j adds make's first-word `-` before make expands the word. `'GNUMAKEFLAGS=$(J) -j8' J=-n`
  reads as `--n`, so the dry run is lost and 8 recipes run. The MAKEFLAGS spelling is `UX-1852`, on main too.
- L1b: the notice says `relayed at -j8` under `widen`, and with no BGA_TOKEN, where no relay runs.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so this is left
where the gate does not load: a static make, or a musl or older glibc sandbox (`UX-2045`).

## Decomposition

surfaces: `bga_make_walk`, `bga_make_mf`, `bga_run_make` (`_common.sh`); `_wrapper_word` (`pool_escapes.py`) moves to the rewrite
guards: 03327d6b's rows plus R1, R2, L1b; make 4.2.1, 4.3, 4.4.1 under dash and bash; a breaker pass per review fix
gap: a scan that models make's reading word by word reopened a shape on every pass (passes 1-4)
track: judgement — the rule the steward set (pass 3): no untouched exec but a refused -j, every width relayed, -j1 a
pin; an append's words never dropped or rewritten; a rewrite never changes a flag's meaning

## Required Fix

A wrapped make never runs wider than the pool and never runs with flags whose meaning the rewrite changed.

## Out of Scope

A width only make knows after expansion (`UX-1848`); a `-j1` pin beside an append (`UX-1849`). Rows filed on the
rewrite itself fold into this one: `UX-1840`, `UX-1841`, `UX-1843`, `UX-1844`.

## Acceptance Test

R1's two argvs under a pool of 4 on each make: peak ≤ 4. R2's argv: the recipes do not run (`-n` kept). L1b: the
notice names what ran. 03327d6b's rows stay green. Mutation: each fix undone (red).

## Outcome (round 325, 2026-12-26) — 🟢 Done

Joined into [`UX-1848`](UX-1848-a-makeflags-value-make-expands-to-a-width-escapes-the-pool.md), which carries the common cause (`UX-3751`). No code changed, so no mutation.

Read again on `e9256cf33` (duplicate UX-1848): Umbrella row. R1 (-k$(E) -j8, -j) peaks 4 on main: it was the reverted head's. R2 GNUMAKEFLAGS spelling keeps the dry run. Width escape = UX-1848/1847; meaning change = UX-1852. L1b notice text is not on main.

```text
1851-R1 all makes gate=1/0 peak=4
1851-R1bare 16 jobs gate=1/0 peak=4
1851-R2 4.4.1/4.3 gate=1/0 ran=0 (dry run kept)
```

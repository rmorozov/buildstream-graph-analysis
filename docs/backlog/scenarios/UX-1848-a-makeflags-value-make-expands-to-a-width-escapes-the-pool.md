# UX-1848: where the gate cannot act, a make with a width of its own runs past the pool or stops

**Priority:** Medium | **Status:** 🔴 Not Started | **Depends on:** — | **Found by:** round 203, UX-1847's measurement (steward's review of the fail-closed head); the steward's breaker pass 4 on 03327d6b (a sub-make's depth) | **Serves:** R4 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** container

**Lows:** `make-client` · over-pool, `make-client` · stops

**Guard:** tests/unit/test_a_make_finds_its_pool_by_name_when_its_flags_hide_it.py

## Motivation

`make 'MAKEFLAGS=-j$(N)' N=8` under a pool of 4 peaks 8 (make 4.4.1, 3/3), on main `b05a49b2` and on round 203's
head alike; `GNUMAKEFLAGS=-j$(N) N=8` and `MAKEFLAGS!=echo -j8` the same. The wrapper cannot read the value, so it
cannot drop its -j, and make reads the expansion's -j over the pool's auth and runs a pool of its own. An option's
`-j3` beside it does not help, because relayed at 3, make still reads 8 (main 8 too; UX-1847). An unread name is the
same shape: with `-j3 'MAKE$(E)FLAGS=-j8'`, the relay's make expands the name and resets to 8 (breaker pass 3, M1;
main the same). Depth: `make 'GNUMAKEFLAGS=$(J)'` whose recipe runs `J=-j8 $(MAKE)` in a subdirectory resets the
sub-make to 8 (2/2, 4.4.1 and 4.3, head and main): the assignment reaches it in MAKEFLAGS past `--`, not in its argv.

**Priority, 2026-12-25:** High until the gate; Ruslan lowered it to Medium. `jsgate.so` feeds the pool such a make mints (`UX-1854`), so this is left
where the gate does not load: a static make, or a musl or older glibc sandbox (`UX-2045`).

## Joined in round 325

One cause: only make knows the width it will run at, and the gate below make is what holds it. With the gate every case peaked at 4 on a pool of 4; without it the wrapper's reading let 8 to 12 run. The gate is absent in a static make, in a renamed one and where a recipe resets `LD_PRELOAD`. `UX-2042` deletes the reader that most of these are about.

This row was "a MAKEFLAGS value make expands to a width escapes the pool".

- [`UX-1710`](UX-1710-a-command-line-gnumakeflags-or-a-shell-assigned-makeflags-carries-a-width-the-wrapper-does-not-read.md) a command-line GNUMAKEFLAGS, or a shell-assigned or conditional MAKEFLAGS, carries a width the wrapper does not read. *Seen again: unread width; only the gate holds it (bga_make_mf reader).*
- [`UX-1711`](UX-1711-a-makeflags-assignment-make-expands-hides-a-width-the-wrapper-cannot-read.md) a MAKEFLAGS assignment make expands hides a width the wrapper cannot read. *Seen again: unread width; only the gate holds it (bga_make_mf reader).*
- [`UX-1841`](UX-1841-a-makeflags-append-after-a-value-make-keeps-whole-is-read-as-if-make-regenerated-it.md) a MAKEFLAGS append after a value make keeps whole is read as if make regenerated it. *Seen again: '+=' after a kept '--' read as if regenerated (bga_make_mf, preflight).*
- [`UX-1843`](UX-1843-make-4-3-re-applies-its-inherited-width-past-a-kept-makeflags-append-outside-the-relay.md) make 4.3 re-applies its inherited width past a kept MAKEFLAGS append, outside the relay. *Seen again: 4.3 re-applies inherited -j past a kept append; gate holds it.*
- [`UX-1846`](UX-1846-an-eval-option-carries-a-makeflags-width-the-scan-never-reads.md) an eval option carries a MAKEFLAGS width the scan never reads. *Seen again: unread width; only the gate holds it (eval, not reader).*
- [`UX-1847`](UX-1847-an-unread-makeflags-value-beside-an-options-width-is-read-over-the-relay.md) an unread MAKEFLAGS value beside an option's width is read over the relay. *Seen again: unread width; only the gate holds it (bga_make_mf reader).*
- [`UX-1851`](UX-1851-the-make-wrapper-fails-closed-on-a-width-it-cannot-prove.md) the make wrapper fails closed on a width it cannot prove. *The same fault as UX-1848.*
- [`UX-1852`](UX-1852-a-dropped-makeflags-width-adds-makes-first-word-dash-before-expansion.md) a dropped MAKEFLAGS width adds make's first-word dash before expansion. *Seen again: dropped -j adds '-' before make expands the word (bga_make_mf).*
- [`UX-3663`](UX-3663-a-width-behind-the-pools-word-outlives-a-j1-on-make-421.md) on make 4.2.1 a width behind the pool's word outlives `make MAKEFLAGS=-j1`. *Filed after 2026-12-13, not run again.*

## Decomposition

surfaces: `bga_run_make`, `bga_make_mf` (`_common.sh`); `jobs_word` (`pool_escapes.py`)
guards: the three spellings × `$`, `\` and `!=` on 4.2.1/4.3/4.4.1, with and without an option's -j
gap: the width is known only to make, after its own expansion
track: judgement — e.g. a trailing `MAKEFLAGS+=` of the relay's auth make reads last, or `--eval` read-back

## Decision

One design with [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md), whose Decision, Proof and Attacks are this row's: with the gate the four spellings already hold the pool; part 1 keeps that when the auth is hidden too. A make no gate loads in is named, not held.

## Required Fix

An unread (GNU)MAKEFLAGS value never yields a make wider than the pool.

## Out of Scope

A literal -j in an unread `=` value (`-k$(E) -j8`): main reads it and relays.

## Acceptance Test

The three spellings under a pool of 4 on each make: peak ≤ 4. Mutation: the fix undone (red).

Each joined row's own case passes too, or has ended with a reason.

## Outcome (round 330, 2026-12-26)

Built by [`UX-1844`](UX-1844-an-emptied-makeflags-override-hides-the-pools-auth-from-sub-makes.md). With the gate every spelling peaks at 4 on 4.2.1, 4.3 and 4.4.1, as before, and is held by a guard now: `$`, `!=`, `\`, `GNUMAKEFLAGS`, beside an option's `-j3`,
and the depth case. Mutation: `injected()` never asked, red.

With no gate they run 8, as plain make does, and the report names them: only make knows the width, `UX-2042` deleted the reader that guessed, and the owner took that with its merge.

**Deviation:** the Required Fix's "never" holds where the gate loads. What still leaves the pool is [`UX-3922`](UX-3922-what-still-takes-a-make-past-the-pool-with-the-gate-on.md).

# UX-2501: the giant spends its wall writing its own sources, so the 16-core reading cannot show a saving

**Priority:** High | **Status:** 🟢 Done | **Depends on:** — | **Found by:** Ruslan's 16-core reading of 2026-12-22 (Ryzen 9 5950X): auto took the giant from 8 jobs to 26 and the wall did not move | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_the_giants_time_is_its_compile.py`

## Motivation

`generate.sh` writes each element's C sources inside the sandbox, one `printf` a line, and dash issues one write a
`printf`: 2.5 million for `11-serial-giant`'s giant. Each crosses BuildStream's FUSE mount. On the 5950X, from the
`pairs` leg's own Plane 2 reports (`off-1.json`, `auto-1.json`):

```text
                       off        auto
giant's span           71.1 s     69.7 s
one process, 0.42 core ~54 s      ~54 s      5.2 million voluntary switches, two a line
compile span           15.1 s     12.1 s     mean width 6.4 -> 14.4
cc1 CPU                85.8 s     157.7 s
```

The same script outside a sandbox on that host: 13.1 s at 98% CPU. No real project writes its sources this way, and
three quarters of the wall no pool can shorten hides whatever auto saves.

## Decomposition

surfaces: `examples/10-jobserver/files/gen/*/generate.sh`, `11-serial-giant`, `graviton_arms.sh`, `tools/owner_reading.py`
input classes: both generators; a unit whose lines are not a multiple of the block; C and C++ units; a stale clone
guards: writes a unit are bounded; the sums are unchanged; `heavy` builds C++; the owner's reading carries it

## Required Fix

The generator writes in blocks and the compiler sees the same code. A `heavy` leg builds the giant from C++ templates
at `-O2`, so that compiling is most of the wall on a fast host, and the owner's reading runs it.

## Out of Scope

Re-reading the 16-core host (`UX-1280`, `UX-1520`). Graviton's readings, taken with the old generator, stay as recorded.

## Acceptance Test

Real BuildStream builds of `pairs` and `heavy` here, off and auto: the giant's compile span is most of its wall.

## Outcome (round 240, 2026-12-22)

**Premise:** held. `strace -c -e trace=write` on the old script: 39,230 writes for 4 units of 9800 lines.

### The generator

The body is written once, 100 lines a write, and every unit includes it under its own `UNIT`. For 256 units of 9800
lines, here and outside a sandbox: 1,644 writes in 0.41 s; the old script took 11.9 s. `gcc -E -P` of old and new units
(4 of 1850 lines) differ in nothing but the constant's spelling, and `cc1`'s peak on one 80,000-line unit is 562 MB old,
563 MB new, so `16-memory-bound-giant`'s sizing stands.

### Real BuildStream 2.8.2, this 4-core container, one repeat an arm

```text
leg     arm    wall s   giant's compile span   mean width   top binary's CPU
diag    old     61.81   (1800 lines)                        cc1 31 s
diag    new     24.26                                       cc1 27 s
pairs   off     55.92    44.8 s (80%)              3.7      cc1 141 s
pairs   auto    61.10    46.3 s (76%)              3.6      cc1 146 s
heavy   off    543.12   525.2 s (97%)              3.9      cc1plus 2000 s
heavy   auto   518.18   497.7 s (96%)              3.9      cc1plus 1879 s
```

On four cores both arms peak at 4, so the walls are no reading of auto; the share is what this row asked for. On the
5950X the compile was 15 of 79 s. `cc1` took 0.61 as long a unit there, so `heavy` off is about 155 s at 8 jobs (estimate).

| mutation | cells red of 8 |
|---|---|
| a write a line, `cmake` / `autotools` | 1 / 1 |
| the last partial block dropped, `cmake` / `autotools` | 1 / 1 |
| every unit is unit 0 | 1 |
| C++ units without `-O2` | 1 |
| `heavy` passes no `giant_work` | 1 |
| a clone staged before a pull is kept | 2 |
| the owner's reading has no `heavy` leg | 1 |

**Deviation:** `graviton_arms.sh` also replaces a stale generator clone, since only `stage_cpp_toolchain.sh` did, and
honours `REPEATS` for `pairs` and `heavy`.

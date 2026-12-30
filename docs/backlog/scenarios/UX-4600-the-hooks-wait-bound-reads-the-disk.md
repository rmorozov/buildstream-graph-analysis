# UX-4600: the hook's wait bound reads the disk

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** main's run 52757218610 on `f5dd8ecc4` and run 52857575083 of PR 616, 2026-12-30 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_every_open_lands_in_the_window_its_memory_installed.py`

## Motivation

The seeded walk allows an open 100 ms beyond its own stall. It was red twice in a day, on code that no change had touched:

```text
main     seed 12 (C close exec group)  wait: G:a6_0 103.2 ms, 103.2 beyond its stall
PR 616   seed 36 (T2 mmap jump actor)  wait: G:a6_0 100.9 ms, 100.9 beyond its stall
```

Both are G's first open. That one writes the copy of the window G inherited to the trace log, and the log was in the temp directory. On ext4 such a write can wait for the journal (`UX-4183`), which is no wait of the hook's.

## Decomposition

surfaces: `tests/unit/test_every_open_lands_in_the_window_its_memory_installed.py`
inputs: a page and a pid-only build; a host with a writable `/dev/shm` and one without
gap: the bound counts the time a write waits for the disk as the hook's
track: bounded

## Required Fix

The walk's paths and its log are in memory, where the host has it. The 100 ms stay.

## Out of Scope

A real build's trace log, which is on whatever disk holds the capture.

## Acceptance Test

Green on a disk that stalls for 300 ms in every 350, where main's test is red. Red with an install that waits for one in flight, for 1 s and for 150 ms, and with the walk put back on the disk.

## Outcome

The slowest opens of 40 seeds, and a loop ext4 inside another whose freezes stall it (`docs/audits/data/round-346/on_a_stalled_disk.sh` makes such a disk), with the test's `--basetemp` on it:

```text
idle                      0.5 ms
24 busy loops, 4 CPUs     4.3 ms, of it 4.2 ms on a run queue
stalled disk              334 ms, 0.0 ms of it on a run queue: seed 12, G:a6_0, the same open as main's red
stalled disk, main        3 of 6 runs red, three of the six with each wait printed
stalled disk, new         0 of 4 runs red
```

So the processor cannot reach the bound here and the disk can. The new `test_the_walk_keeps_off_the_disk` holds the place.

| mutation | reddened |
|---|---|
| the walk in the temp directory | `test_the_walk_keeps_off_the_disk` |
| an install waits up to 1 s for one in flight | the walk, both builds, 18 of 40 seeds, 1,078 to 1,093 ms |
| the same, up to 150 ms | the walk, both builds, 18 of 40 seeds, 159 to 164 ms |

**Not covered:** a host with no writable `/dev/shm` keeps the temp directory, as in `UX-4183`.

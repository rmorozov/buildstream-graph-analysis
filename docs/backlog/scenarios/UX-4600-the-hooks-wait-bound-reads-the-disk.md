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

`docs/audits/data/round-369/walk_on_a_stalled_disk.sh` puts the test's `--basetemp` on a loop ext4 inside another whose freezes stall it for 0.3 s in every 0.35. A run prints its red seeds and pytest's last line:

```text
$ sudo bash docs/audits/data/round-369/walk_on_a_stalled_disk.sh 14 bbe9cab21     # main's test: 4 of 14 runs red
seed 28 (F close stop actor)    wait: G:a6_0 348.9 ms, 348.9 beyond its stall
seed 14 (F kcmp eperm actor)    wait: G:a6_0 330.1 ms, 330.1 beyond its stall
seed 20 (T2 getrandom kill)     wait: T1:a2_0 338.0 ms, 338.0 beyond its stall
seed 24 (G kcmp eperm group)    wait: G:a6_0 336.8 ms, 336.8 beyond its stall
seed 7 (C getpid exec actor)    wait: G:a6_0 327.3 ms, 327.3 beyond its stall
$ sudo bash docs/audits/data/round-369/walk_on_a_stalled_disk.sh 14               # this one: 0 of 14
============================== 3 passed in 4.81s ===============================
```

Every wait is at a memory's first open, the one that writes, as in both reds of CI. `test_the_walk_keeps_off_the_disk` holds the place.

The mutations are `docs/audits/data/round-369/mutations.sh`, which makes each in a worktree of `HEAD` and runs its test.

```text
$ bash docs/audits/data/round-369/mutations.sh
== the walk on the disk
E   AssertionError: the walk's log is on a disk: /tmp/bga-walk-...
1 failed
== an install waits up to 1000 ms for one in flight
E   seed 0 (C mmap kill group) fired: wait: V:a4_0 1084.1 ms, 1084.1 beyond its stall      # and 17 more seeds of 40
2 failed, 1 passed
== an install waits up to 150 ms for one in flight
E   seed 36 (T2 mmap jump actor) fired: wait: T1:a2_0 160.9 ms, 160.9 beyond its stall     # and 17 more
2 failed, 1 passed
```

**Not covered:** a host with no writable `/dev/shm` keeps the temp directory, as in `UX-4183`.

**Outside review** of `32e806908`, one finding, fixed: these readings named no command. The scripts are kept now, and the figures are their runs, on 4 processors.

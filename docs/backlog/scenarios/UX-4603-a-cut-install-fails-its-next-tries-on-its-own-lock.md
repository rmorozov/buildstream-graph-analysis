# UX-4603: a cut install fails its next tries on its own lock

**Priority:** Medium | **Status:** 🟢 Done | **Depends on:** — | **Found by:** run 52870845697 of PR 619, job 163688202173, 2026-12-31 | **Serves:** a session reading a red run | **Topic:** guards | **Area:** tools | **Shape:** bounded | **Reading:** container

**Guard:** `tests/unit/test_a_ci_job_ends_by_a_limit_of_its_own.py`

## Motivation

`tools/ci_apt.sh` gives an install three tries of 240 s (`UX-2759`). A mirror at 86 kB/s used up the first, which was cut while dpkg unpacked, and the other two took 25 ms:

```text
01:29:05.46  Fetched 16.9 MB in 3min 16s (86.4 kB/s)
01:29:06.181 try 1 of 3 did not install bubblewrap build-essential cmake within 240 s
01:29:06.191 dpkg: error: dpkg database lock was locked by /usr/bin/dpkg process with pid 2664
01:29:06.193 try 2 of 3 did not install bubblewrap build-essential cmake within 240 s
01:29:06.204 dpkg: error: dpkg database lock was locked by /usr/bin/dpkg process with pid 2664
01:29:06.205 try 3 of 3 did not install bubblewrap build-essential cmake within 240 s
```

## Decomposition

surfaces: `tools/ci_apt.sh`
inputs: a lock held at the start of a try, by the cut try's dpkg or by another program; a dpkg that fails for another reason
gap: a retry asks dpkg once and takes a held lock for a failure
track: bounded

## Required Fix

A try waits for dpkg's lock, inside its own limit. Any other failure of dpkg ends the try at once, as before.

## Out of Scope

The limit of a try, and a mirror's speed. A dpkg left by the third try, since the job ends there.

## Acceptance Test

A first install cut while its dpkg lives 2 s longer is followed by one that installs. Red on main's script.

## Outcome

The real script and the real dpkg, with a program that holds `lock-frontend` and `lock` for 6 s from 0.7 s before the script starts (`fcntl.lockf` on both files):

```text
$ time bash ci_apt.sh time         # main's
dpkg: error: dpkg frontend lock was locked by another process with pid 30829
::warning title=apt::try 3 of 3 did not install time within 240 s
ci_apt: three tries did not install time
real    0m0.401s
$ time bash tools/ci_apt.sh time   # this one
time is already the newest version (1.9-0.2build1).
real    0m11.052s
```

The wait reads dpkg's own message, so it needs no tool the runner may lack. `apt-get` waits by its own option, `DPkg::Lock::Timeout=-1`.

`python3 -m pytest -q tests/unit/test_a_ci_job_ends_by_a_limit_of_its_own.py`: 7 passed. With the script changed:

| mutation | reddened |
|---|---|
| main's script | `test_a_cut_try_waits_for_the_dpkg_it_left`: 2 failed, 5 passed (the other reads the new `apt-get` option) |
| `*) sleep 1 ;;`, any failure is waited for | `test_a_dpkg_that_fails_is_not_waited_for`: 1 failed, 6 passed |

**Deviation:** the test's `dpkg` and `apt-get` are stand-ins; dpkg's words are CI's own.

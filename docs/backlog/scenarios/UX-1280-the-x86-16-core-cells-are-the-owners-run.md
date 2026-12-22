# UX-1280: the x86 16-core cells of the builders-and-auto default are the owner's run, and it is written down

**Priority:** High | **Status:** 🟡 In Progress | **Depends on:** UX-1014 | **Found by:** split out of UX-1014 at round 166 (2026-10-02): Ruslan has not run his 16-core Intel host and asked for the steps as their own row | **Serves:** R4, R5 | **Topic:** capture | **Area:** tools | **Shape:** judgement | **Reading:** owner:an x86 16-core host

**Guard:** none — open, no guard named yet

## Motivation

UX-1014's table has Graviton cells only (16 Cortex-A72, 31 GB). An
x86 host with 16 cores puts the knee in a different place: faster cores
and, with SMT, threads that are not cores. Only the owner's machine
can read those cells, so the run is written down here as steps.

## Decomposition

Input classes: the six `graviton_arms.sh` legs (`pairs`, `cap3`,
`mixed8`, `twogiants`, `widechain`, `memgiant`) on one x86 host with 16
cores. Journey: UX-1014's shape x host x arm table in
`docs/guides/real-project.md`.

## Required Fix

The owner runs the six legs below on the 16-core Intel host and sends
back two things per leg: the `::notice` lines and `arms/builds.txt`.
The session pastes each into UX-1014's table with the host line and
says, per shape, whether the default holds or loses.

Prerequisites (Ubuntu 22.04/24.04, run as a user with `sudo`):

```sh
sudo apt-get install -y bubblewrap lzip gcc make python3-venv time
sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0   # 24.04 only
git clone https://github.com/rmorozov/buildstream-graph-analysis && cd buildstream-graph-analysis
python3 -m venv ~/bga-venv && . ~/bga-venv/bin/activate
pip install 'BuildStream==2.8.1' 'buildstream-plugins==2.8.0' && pip install -e .
sudo mkdir -p /nix && sudo chown "$(id -u):$(id -g)" /nix
examples/stage_cpp_toolchain.sh
```

The x86_64 BuildStream wheel bundles `buildbox-casd`, so the Graviton
workflow's "Stage buildbox" step is not needed.

A second route needs no owner host: dispatch `codspeed-probe.yml` in
`bst-perf-tools/bga-bench` with `runner: x64` (the Ryzen 9950X macro
runner, whose plan availability is unconfirmed) and the legs above as
`legs`. Its Host notice says whether `nproc` counts SMT threads.

The legs: close other work first, since a busy desktop is noise.

```sh
lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Core'; free -g    # the host line
for leg in pairs cap3 mixed8 twogiants widechain memgiant; do
    OUT="$PWD/arms-$leg" examples/11-serial-giant/graviton_arms.sh "$leg" 2>&1 | tee "x86-$leg.log"
done
grep -h '::notice' x86-*.log; cat arms-*/builds.txt
```

Send back the host line, the `grep` output and the `cat` output.
`memgiant` sizes itself to the host's RAM, and an `autocap failed` line
on it is the UX-1134 reading, not a broken run.

## Out of Scope

Graviton cells and the real-project cell, which stay in UX-1014.

## Acceptance Test

UX-1014's table carries an x86 row per shape, each wall with the
owner's log name and host line, and each shape names whether the
default holds.

## Outcome (round 240, 2026-12-22, in progress)

First reading, `tools/owner_reading.py` on main `400aa292e`: Ryzen 9 5950X (16 cores, 32 threads, 124 GB), kernel
7.0.0-48, BuildStream 2.8.2, cold cache, three interleaved repeats, medians. `nproc` reads 32, so bst's `max-jobs`
default is 8 and the safe cap is 24 builders.

```text
leg         off s   auto s   wall   peak      host cpu s   default holds?
cap3        98.4     79.8    -19%    3 -> 26  232 -> 350   yes
pairs       79.4     80.3     +1%    8 -> 26  245 -> 369   no gain
mixed8      85.8     85.7      0%    8 -> 20  490 -> 549   no gain
twogiants   94.3     93.2     -1%    8 -> 20  548 -> 687   no gain
widechain  155.8    155.1      0%    8 -> 20  455 -> 710   no gain
memgiant    not run
```

Peak first: auto widened every giant 2.5 to 3 times. The walls did not follow because the giant spends about 54 of its
70 s writing its own sources, one process at 0.42 core (`UX-2501`); its compile span went 15.1 -> 12.1 s (-20%) at
mean width 6.4 -> 14.4 while `cc1`'s CPU for the same units went 86 -> 158 s.

Second reading, same host, `de1e8de2d` plus `UX-2501`'s generator and `heavy` leg, 2026-12-22 12:29-12:47Z, medians of three:

```text
leg         off s (range)          auto s (range)       wall   mean width    host cpu s    mem peak MB   default holds?
heavy      135.4 (134.6-135.7)   80.3 (78.5-81.2)    -41%   7.6 -> 26.2  1072 -> 1824  1406 -> 7454  yes
pairs       26.2 (25.3-26.6)     24.5 (24.4-25.7)     -7%   5.7 -> 13.6   202 -> 294   1319 -> 2181  yes; the ranges touch
widechain   44.3 (43.2-44.4)     41.3 (40.4-42.5)     -7%   5.9 -> ~16    340 -> 597   1006 -> 2489  yes
```

`pairs` off fell 79.4 -> 26.2 s and `widechain` off 155.8 -> 44.3 s on the generator alone. The compilers' CPU for the same
units rose 1.76 times in both `heavy` (width 26) and `pairs` (width 13.6, under the 16 cores), so SMT sharing alone does not
explain it. `UX-2502` asks what each further slot buys.

Still owed: `memgiant`. `cap3`, `mixed8` and `twogiants` stand on the old generator.

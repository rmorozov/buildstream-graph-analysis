#!/usr/bin/env bash
# UX-4526: three freedesktop-sdk changes, each built seven ways on your own machine, with the job pool and without.
#   local.sh DIR            all three steps below; run it again after a stop, and it goes on at the build it had begun
#   local.sh DIR prepare    downloads fdsdk's cache, bga and BuildStream, 20 GB on the disk; about 15 minutes
#   local.sh DIR run        the builds, about 4 hours; leave the machine alone meanwhile
#   local.sh DIR result     the table, and DIR/result-<cpus>.tar.xz with the captures
# CPUS=cores (default) uses one thread of each real core; CPUS=all uses every thread. CHANGES names jobs of series.json.
# ROOM is the free space it asks for in GB, 60.
# Everything it writes is in DIR: your BuildStream cache and settings are not read or written, and it never asks for root.
# Delete DIR when you are done.
set -euo pipefail
[ $# -ge 1 ] || { sed -n '2,10p' "$0" >&2; exit 2; }
STEP=${2:-all}
CPUS=${CPUS:-cores}
case "$STEP:$CPUS" in all:cores | all:all | prepare:cores | prepare:all | run:cores | run:all | result:cores | result:all) ;; *)
    echo "unknown step or CPUS: $STEP, $CPUS" >&2
    exit 2
    ;;
esac
HERE=$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)
REPO=$(cd "$HERE/../../../.." && pwd)
STEPS=$HERE/../round-344/rehearsal.py
mkdir -p "$1"
DIR=$(cd "$1" && pwd)
read -r -a CHANGES <<< "${CHANGES:-efeb09ef-16cores 2a2675bb-16cores 255c7c61-16cores}"

unset MAKEFLAGS MFLAGS PYTHONPATH PYTHONHOME VIRTUAL_ENV
export REHEARSAL_SERIES=$HERE/series.json
export XDG_CACHE_HOME=$DIR/cache XDG_CONFIG_HOME=$DIR/config XDG_DATA_HOME=$DIR/data XDG_STATE_HOME=$DIR/state
export TMPDIR=$DIR/tmp RUNNER_TEMP=$DIR/tmp STOP_AT=99999999999
export PATH=$DIR/venv/bin:$PATH
mkdir -p "$TMPDIR" "$XDG_CONFIG_HOME"

no() {
    echo "$*" >&2
    exit 2
}

check() {
    [ "${#DIR}" -le 50 ] || no "$DIR is ${#DIR} characters long; use 50 or fewer, or BuildStream's socket path gets too long"
    local missing=() tool
    for tool in bwrap:bubblewrap lzip:lzip git:git cc:gcc fusermount3:fuse3 taskset:util-linux xz:xz-utils; do
        command -v "${tool%%:*}" > /dev/null || missing+=("${tool##*:}")
    done
    "${PYTHON:-python3}" -c 'import ensurepip, venv' 2> /dev/null || missing+=(python3-venv)
    [ "${#missing[@]}" = 0 ] || no "missing: install them with: sudo apt-get install ${missing[*]}"
    bwrap --unshare-net --unshare-pid --ro-bind / / --dev /dev /bin/true || no "bwrap cannot make a sandbox here.
On Ubuntu this allows it until the next boot: sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0"
    printf '#!/bin/sh\n' > "$TMPDIR/runs"
    chmod +x "$TMPDIR/runs"
    "$TMPDIR/runs" || no "programs cannot run from $DIR (is it mounted noexec?); choose another folder"
    # BuildStream mounts its sandboxes under the cache; Ubuntu's AppArmor profile of fusermount3 allows that in few places
    mkdir -p "$TMPDIR/mount"
    python3 - "$TMPDIR/mount" << 'PY' || no "FUSE cannot mount in $DIR. Since 25.04 Ubuntu allows it under your home, /mnt, /media and /tmp; choose a folder there"
import os
import socket
import subprocess
import sys

ours, theirs = socket.socketpair()
env = dict(os.environ, _FUSE_COMMFD=str(theirs.fileno()))
code = subprocess.run(["fusermount3", "-o", "rw", "--", sys.argv[1]], env=env, pass_fds=[theirs.fileno()]).returncode
if code == 0:
    subprocess.run(["fusermount3", "-u", "-z", sys.argv[1]], check=True)
sys.exit(code)
PY
    local free
    free=$(df --output=avail -BG "$DIR" | tail -1 | tr -dc 0-9)
    [ -e "$DIR/prepared" ] || [ "$free" -ge "${ROOM:-60}" ] || no "$DIR has $free GB free; ${ROOM:-60} are needed"
}

prepare() {
    if [ ! -e "$DIR/venv/ready" ]; then
        "${PYTHON:-python3}" -m venv "$DIR/venv"
        pip install -q 'BuildStream==2.8.2' 'buildstream-plugins==2.8.0' dulwich requests pyyaml tomlkit packaging
        touch "$DIR/venv/ready"
    fi
    pip install -q --force-reinstall --no-deps "$REPO"
    pip install -q "$REPO"
    [ ! -e "$DIR/prepared" ] || [ "$(cat "$DIR/prepared")" != "${CHANGES[*]}" ] || return 0
    local base name
    base=$(python3 -c 'import json, sys; print(json.load(open(sys.argv[1]))["base"])' "$REHEARSAL_SERIES")
    if [ ! -e "$DIR/fdsdk/.git/ready" ]; then
        git init -q "$DIR/fdsdk"
        git -C "$DIR/fdsdk" remote add origin https://gitlab.com/freedesktop-sdk/freedesktop-sdk.git 2> /dev/null || true
        git -C "$DIR/fdsdk" fetch -q --filter=blob:none --shallow-since=2026-10-15 origin release/26.08
        git -C "$DIR/fdsdk" checkout -q "$base"
        touch "$DIR/fdsdk/.git/ready"
    fi
    cd "$DIR"
    git -C fdsdk reset -q --hard "$base"
    if [ ! -e base-state.json ]; then
        python3 "$STEPS" warm fdsdk
        mv state.json base-state.json
    fi
    for name in "${CHANGES[@]}"; do
        cp base-state.json state.json
        python3 "$STEPS" change fdsdk "$name"
        git -C fdsdk reset -q --hard
    done
    echo "${CHANGES[*]}" > prepared
}

builds() {
    local list name out arm failed
    # the first thread of each core that this process may use
    list=$(python3 - "$CPUS" << 'PY'
import os
import sys
from pathlib import Path

first = {}
for cpu in sorted(os.sched_getaffinity(0)):
    # core_id is 0 for every CPU of some virtual machines
    core = Path(f"/sys/devices/system/cpu/cpu{cpu}/topology/thread_siblings_list").read_text()
    first.setdefault(cpu if sys.argv[1] == "all" else core, cpu)
print(",".join(map(str, first.values())))
PY
    )
    echo "CPUs used: $list, of the $(nproc) here"
    echo "load before the start: $(cut -d' ' -f1 /proc/loadavg) (under 1 is best: other work falsifies the times)"
    for name in "${CHANGES[@]}"; do
        out=$DIR/$CPUS/$name
        [ ! -e "$out/done" ] || continue
        mkdir -p "$out/arms"
        cd "$out"
        cp "$DIR/base-state.json" state.json
        git -C "$DIR/fdsdk" reset -q --hard
        python3 "$STEPS" change "$DIR/fdsdk" "$name"
        {
            git -C "$REPO" rev-parse HEAD
            echo "CPUs $list"
            cat /proc/loadavg
            lscpu | grep -E 'Model name|^CPU\(s\)|Thread|Core'
            uname -r
        } > arms/host.txt
        taskset -c "$list" python3 "$HERE/arms.py" build "$DIR/fdsdk" "$name"
        failed=()
        for arm in arms/[0-9]-*; do [ -e "$arm/exit" ] || failed+=("${arm#arms/}"); done
        if [ "${#failed[@]}" = 0 ]; then
            touch "$out/done"
        else
            echo "$name: ${failed[*]} did not build, so it is left out of the table; run this again to try them again" >&2
        fi
    done
}

result() {
    local name ready=()
    cd "$DIR"
    for name in "${CHANGES[@]}"; do
        if [ -e "$CPUS/$name/done" ]; then ready+=("$CPUS/$name"); else echo "$CPUS/$name: not finished"; fi
    done
    [ "${#ready[@]}" != 0 ] || no "no change is finished yet"
    {
        python3 "$HERE/read.py" table "${ready[@]}"
        python3 "$HERE/read.py" means "${ready[@]}"
        python3 "$HERE/read.py" compiles "${ready[@]}"
    } | tee "result-$CPUS.txt"
    tar -cJf "result-$CPUS.tar.xz" "result-$CPUS.txt" "${ready[@]/%//arms}"
    echo "The table is $DIR/result-$CPUS.txt, and the captures are $DIR/result-$CPUS.tar.xz"
}

[ "$STEP" = result ] || check
case $STEP in
    all)
        prepare
        builds
        result
        ;;
    prepare) prepare ;;
    run)
        [ -e "$DIR/prepared" ] || no "run the prepare step first"
        builds
        ;;
    result) result ;;
esac

#!/bin/bash
# UX-4600: as root, `walk_on_a_stalled_disk.sh RUNS [REV]`: the hook's window walk, this tree's or REV's, with --basetemp on an ext4 whose own
# disk stalls for 0.3 s in every 0.35, beside a writer that keeps its journal busy: without the writer no open waits.
set -eu
cd "$(git rev-parse --show-toplevel)"
walk=tests/unit/test_every_open_lands_in_the_window_its_memory_installed.py
copy=tests/unit/test_on_a_stalled_disk.py
rig=$(mktemp -d)
mkdir "$rig/outer"
clean() {
    kill "$stall" "$churn" 2>/dev/null
    wait "$stall" "$churn" 2>/dev/null
    fsfreeze -u "$rig/outer" 2>/dev/null
    until umount "$rig/outer/inner" 2>/dev/null; do sleep 0.1; done # the writer's last sync
    umount "$rig/outer"
    rm -r "$rig" "$copy"
}
truncate -s 1G "$rig/outer.img"
mkfs.ext4 -q "$rig/outer.img"
mount -o loop "$rig/outer.img" "$rig/outer"
fallocate -l 512M "$rig/outer/inner.img"
mkfs.ext4 -q "$rig/outer/inner.img"
inner=$rig/outer/inner
mkdir "$inner"
mount -o loop,commit=1 "$rig/outer/inner.img" "$inner"
git show "${2:-HEAD}:$walk" >"$copy"
while :; do for k in 1 2 3 4 5 6 7 8; do echo x >>"$inner/c$k"; done; sync -f "$inner"; done &
churn=$!
while :; do fsfreeze -f "$rig/outer"; sleep 0.3; fsfreeze -u "$rig/outer"; sleep 0.05; done &
stall=$!
trap 'set +e; clean' EXIT
for run in $(seq "$1"); do
    python3 -m pytest -q -p no:cacheprovider -n2 --basetemp="$inner/t$run" "$copy" 2>&1 | grep -E '^E +seed|(passed|failed).* in ' || true
done

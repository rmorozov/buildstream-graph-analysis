#!/bin/bash
# UX-4183: as root, `on_a_stalled_disk.sh SECONDS`: an ext4 whose own disk stalls for 60 ms in every 90, and the FIFO loop on it and on /dev/shm.
# The outer ext4 is what freezes: a FIFO on a frozen filesystem skips its time update, so it would not wait.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
rig=$(mktemp -d)
mkdir "$rig/outer"
clean() {
    kill "$stall" 2>/dev/null && wait "$stall" 2>/dev/null
    fsfreeze -u "$rig/outer" 2>/dev/null
    umount "$rig/outer/inner"
    umount "$rig/outer"
    rm -r "$rig"
}
truncate -s 1G "$rig/outer.img"
mkfs.ext4 -q "$rig/outer.img"
mount -o loop "$rig/outer.img" "$rig/outer"
fallocate -l 512M "$rig/outer/inner.img"
mkfs.ext4 -q "$rig/outer/inner.img"
mkdir "$rig/outer/inner"
mount -o loop "$rig/outer/inner.img" "$rig/outer/inner"
while :; do fsfreeze -f "$rig/outer"; sleep 0.06; fsfreeze -u "$rig/outer"; sleep 0.03; done &
stall=$!
trap 'set +e; clean' EXIT
for fifos in "$rig/outer/inner" /dev/shm; do
    python3 "$here/a_token_waits_for_the_disk.py" "$fifos" "$rig/outer/inner" "$1"
done

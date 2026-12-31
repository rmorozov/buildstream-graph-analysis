#!/usr/bin/env bash
# As root: stalled_disk.sh DIR FROZEN_S THAWED_S CMD...   CMD with --basetemp on an ext4 that lies in another, the outer one frozen in turns.
# DIR/stacks.log says what the kernel holds the lab's meter on.
S=$1 F=$2 W=$3; shift 3
mkdir -p "$S/o" "$S/i"
truncate -s 1500M "$S/outer.img"; mkfs.ext4 -q -F "$S/outer.img"; mount -o loop "$S/outer.img" "$S/o"
truncate -s 1000M "$S/o/inner.img"; mkfs.ext4 -q -F "$S/o/inner.img"; mount -o loop "$S/o/inner.img" "$S/i"
( while [ ! -e "$S/stop" ]; do sleep "$W"; fsfreeze -f "$S/o"; sleep "$F"; fsfreeze -u "$S/o"; done ) & fr=$!
( n=0; while [ ! -e "$S/stop" ]; do n=$((n+1)); for k in 1 2 3 4 5 6; do echo x >> "$S/i/churn.$k"; done; sync -f "$S/i/churn.1"; done ) & ch=$!
( while [ ! -e "$S/stop" ]; do for p in $(pgrep -f "vcpu/accountant|vcpu.accountant"); do st=$(cut -d')' -f2 /proc/"$p"/stat 2>/dev/null | cut -c2); [ "$st" = D ] && { echo "$(cat /proc/"$p"/wchan) | $(head -4 /proc/"$p"/stack | tr '\n' ' ')"; }; done; sleep 0.2; done ) > "$S/stacks.log" 2>/dev/null & wa=$!
"$@" --basetemp="$S/i/t" 2>&1 | tail -25
touch "$S/stop"; wait "$fr" "$ch" "$wa"; fsfreeze -u "$S/o" 2>/dev/null; umount "$S/i" "$S/o"; rm -f "$S/stop" "$S/outer.img"

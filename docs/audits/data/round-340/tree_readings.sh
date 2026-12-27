#!/usr/bin/env bash
# UX-4001: tree_readings.sh TREE STORE BUNDLES - wall and most scratch of the readers of a tree of bundles.
set -euo pipefail
export PYTHONPATH=$1
bundles=$(realpath "$3")
runs=$(realpath "$2/.bga/runs")
mapfile -t stamps < <(find "$runs" -mindepth 1 -maxdepth 1 -printf '%f\n' | sort | tail -2)
out=$(mktemp -d)
export TMPDIR=$out/scratch
mkdir "$TMPDIR"
cd "$out"
timed() {
    local name=$1 begun code=0 most=0 now reader
    shift
    begun=$(date +%s.%N)
    python3 -m bga.cli "$@" --format json --bundles "$bundles" >"$out/$name.json" 2>"$out/$name.err" &
    reader=$!
    while kill -0 "$reader" 2>/dev/null; do
        now=$(du -sm "$TMPDIR" 2>/dev/null | cut -f1) || true
        [ "${now:-0}" -le "$most" ] || most=$now
        sleep 0.05
    done
    wait "$reader" || code=$?
    printf '%-6s %6.2f s exit %s scratch %s MB\n' "$name" "$(echo "$(date +%s.%N) - $begun" | bc)" "$code" "$most"
}
timed list snapshot --list
timed band compare "$runs/${stamps[0]}/run" "$runs/${stamps[1]}/run" --band-from-class --allow-cross-host
timed class compare @class "$runs/${stamps[1]}/run" --band-from-class --allow-cross-host
echo "answers in $out"

#!/usr/bin/env bash
# UX-4005: store_readings.sh TREE STORE - each reader's wall over a store that round 337's plant_store.py made.
set -euo pipefail
export PYTHONPATH=$1
cd "$2"
out=$(mktemp -d)
timed() {
    local name=$1 begun code=0
    shift
    begun=$(date +%s.%N)
    python3 -m bga.cli "$@" >"$out/$name.json" 2>"$out/$name.err" || code=$?
    printf '%-8s %6.2f s exit %s\n' "$name" "$(echo "$(date +%s.%N) - $begun" | bc)" "$code"
}
python3 -m bga.cli snapshot --list >"$out/warm"
timed list snapshot --list --format json
timed analyze analyze @last --format json
timed compare compare @prev @last --format json
timed band compare @prev @last --band-from-class --allow-cross-host --format json
timed view view @last --export "$out/page.html"
echo "answers in $out"

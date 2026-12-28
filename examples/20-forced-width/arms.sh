#!/bin/sh
# UX-1858: examples/20's three elements forcing -j$WIDTH (the first of 8/16/32/64 above nproc: over the pool's
# ceiling, which is at most nproc), gate off (`BST_TRACE_JSGATE=off`) and on, interleaved
# off,on x REPEATS (3), cold caches, at `--jobserver auto --jobserver-capacity nproc/2` so an escape takes
# cores the pool never granted. One directory a build, `$OUT/{off,on}-N/`: the raw log, the Plane 2 report
# and its ledger, the host series and the host's fingerprint; `check_gate.py "$OUT"` reads them.
# `--builders` is max(1, nproc/8); a host of 64 cores or more has no rung and is refused. Jobs run for ITERS (picked from this shell's speed: 192 jobs fill about
# 60 s of the cores, the host series samples every 2 s and the check wants 20), `examples/stage_cpp_toolchain.sh`
# stages the sysroot first.
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
OUT=${OUT:-$PWD/gate-arms}
REPEATS=${REPEATS:-3}
NCPU=$(nproc)
width_for() {  # the first of 8/16/32/64 strictly above $1: over any ceiling the pool can have (<= nproc)
    for rung in 8 16 32 64; do [ "$rung" -le "$1" ] || { echo "$rung"; return 0; }; done
    return 1
}
CAP=$((NCPU / 2)); [ "$CAP" -ge 1 ] || CAP=1
BUILDERS=$((NCPU / 8)); [ "$BUILDERS" -ge 1 ] || BUILDERS=1
(cd -P "$HERE/../.." && PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" python3 -m tools.host_preflight "$HERE")  # UX-2551
[ -d "$HERE/files/toolchain" ] || { echo "no $HERE/files/toolchain: run examples/stage_cpp_toolchain.sh first" >&2; exit 1; }
mkdir -p "$OUT/xdg"
. "$HERE/../own_cache.sh"  # UX-2500: the caller's cache is never the one wiped
trap 'wipe_own_cache || true' EXIT  # $OUT is uploaded, the cache is up to 20G
trap 'exit 130' INT; trap 'exit 143' TERM
export XDG_CONFIG_HOME="$OUT/xdg"
printf 'cache:\n  quota: 20G\n  reserved-disk-space: 2G\n' > "$XDG_CONFIG_HOME/buildstream2.conf"

t0=$(date +%s.%N); sh -c 'i=0; while [ "$i" -lt 300000 ]; do i=$((i+1)); done'; t1=$(date +%s.%N)
ITERS=$(awk -v a="$t0" -v b="$t1" -v n="$NCPU" 'BEGIN {
    want = n * 60 / 192; if (want < 1) want = 1
    need = 300000 / (b - a) * want; pick = 1200000
    for (rung = 1200000; rung <= 19200000; rung *= 2) if (rung <= need * 1.2) pick = rung
    printf "%d", pick }')
WIDTH=$(width_for "$NCPU") || { echo "::error title=gate::nproc $NCPU: no forced width above it (8, 16, 32, 64)" >&2; exit 1; }
echo "::notice title=gate::nproc $NCPU capacity $CAP builders $BUILDERS iters $ITERS width $WIDTH"

cd "$HERE"
for i in $(seq "$REPEATS"); do
    for arm in off on; do
        dir="$OUT/$arm-$i"
        mkdir -p "$dir"
        python3 "$HERE/check_gate.py" --fingerprint > "$dir/host.json"
        wipe_own_cache; rm -rf .bga
        if [ "$arm" = off ]; then export BST_TRACE_JSGATE=off; else unset BST_TRACE_JSGATE; fi
        bga capture run --raw-log "$dir/trace.log" --host-samples "$dir/host-samples.jsonl" \
            --jobserver auto --jobserver-capacity "$CAP" . "$dir/plane2.json" \
            -- bst --builders "$BUILDERS" --option iters "$ITERS" --option width "$WIDTH" build all.bst > "$dir/bst.log" 2>&1 \
            || { tail -40 "$dir/bst.log"; echo "::error title=gate $arm-$i::the build failed"; exit 1; }
        python3 -c 'import json, sys; sys.exit(not json.load(open(sys.argv[1])).get("process_count"))' "$dir/plane2.json" \
            || { echo "::error title=gate $arm-$i::Plane 2 traced 0 processes"; exit 1; }
        echo "::notice title=gate $arm-$i::captured in $dir"
    done
done

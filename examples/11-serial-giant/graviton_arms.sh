#!/bin/sh
# UX-905 (`pairs`: off/auto; `cap3`: the same at max-jobs 3, 8-of-40 scaled;
# `noharm`: off/auto on 10-jobserver, whose four elements already fill the cores)
# and UX-895 (`overhead`: none/capture/trace/spine/all) on one quiet host: three
# interleaved repeats, cold caches every build, bst's own `max-jobs` default
# (min(cpus, 8)) unless `cap3`. `mem` is host used-memory peak over the
# build's start, sampled 1/s from /proc/meminfo. One `::notice::` per arm
# at exit - GitHub keeps ten per step, a line per build would not fit.
# UX-1010: `mixed` runs three arms (`off4` unmodified builders, `off32`
# and `auto32` at `--builders 32`) x3 on 13-mixed-graph - the second win
# shape (breadth: more builders pack narrow elements around the giant),
# not width (`--jobserver auto` on one recipe), which `pairs`/`cap3` cover.
# UX-1132: `twogiants`/`widechain`/`memgiant` run examples/14-16, `off` at
# bst's defaults against `autocap` - the default under test, `--jobserver
# auto` at the safe cap (cores less one element's max-jobs, min(cpus, 8)).
# UX-1284: `latepeak` runs examples/17 at late_k 4 the same way, each arm's
# raw log kept and its lto1-over-cc1 ratio a notice per repeat, checked at 3.
# UX-1282: `memcap` is memgiant's `autocap` arm inside a cgroup v2 capped at
# 20G (sudo), the gate's cgroup reading against the uncapped run's width.
# UX-1283: `twomemgiants` is `auto` at bst's own builders on examples/16's
# both.bst - two giants on one pool, the seed's overcommit case; 2 repeats.
# UX-1812: `recc` runs examples/19 (recc in cache-only mode) five builds a repeat:
# `js` (recc off, auto), `recc-cold`/`recc-warm` (recc on, jobserver off),
# `both-cold`/`both-warm` (recc on, auto); a warm pass keeps the cache (KEEP=1),
# deletes giant and neighbour, and `tools/recc_arms.py "$OUT"` reads the five.
# UX-2216: `patched` runs 11-serial-giant and 13-mixed-graph, `off` and `auto` at the guide's builders (the
# safe cap) against `patched` (`--bst-patch jobserver`) at builders = cores, bst's messages stamped by their own
# wallclock so `tools/patched_arms.py "$OUT"` reads each build's slot seconds outside `Running commands` (UX-2215).
# UX-2370: `patchedcpu` runs 13-mixed-graph's off/auto at the safe cap and at cores, and patched at cores, each build
# beside `tools/patched_cpu.py sample`, so `tools/patched_cpu.py read "$OUT"` splits host CPU by element and process.
# UX-1858: `gate` execs examples/20's arms.sh, off,on x REPEATS at pool capacity nproc/2; the host is read against itself.
# UX-2141: `grant` runs examples/21 (a giant on the critical path beside a wide sibling, both token clients) at
# GRANT_BUILDERS (default 32) builders, four arms x3: `off`, `auto`, `auto-adm` (BGA_ADMISSION=1) and `patched`
# (`--bst-patch jobserver`, which refuses admission); each prints the giant's span/peak/mean width like `mixed`.
# UX-2009: `mixed` also runs `patched32`, auto at 32 builders under the patch - reported, not gating.
# UX-2501: `heavy` is `pairs` with the giant's 256 units in C++ at -O2, so compiling is most of the wall.
# UX-2502: `width` is `heavy` on a fixed pool of a quarter, half, three quarters and all of nproc, beside `plain`:
# no jobserver, bst's own `--max-jobs` at nproc.
# UX-2503: `uneven` builds examples/14's uneven.bst (four C++ elements, 256 to 32 units) at 4 builders: `j-quarter`,
# `j-half`, `j-full` are bst's `--max-jobs` at that share of nproc with no jobserver; `auto`; `pool-half` a fixed pool.
# REPEATS (default 3), GIANT_LINES (default 1800) and GRANT_LINES (`grant`, default 9800) shorten or resize it.
set -eu
MODE=$1
PROJ=$(cd "$(dirname "$0")" && pwd)
[ "$MODE" = gate ] || [ -x /usr/bin/time ] || { echo "$0: needs /usr/bin/time, which times each build (apt install time)" >&2; exit 2; }  # UX-2504
(cd -P "$PROJ/../.." && PYTHONPATH="$PWD${PYTHONPATH:+:$PYTHONPATH}" python3 -m tools.host_preflight $([ "$MODE" != memcap ] || echo --memory-cgroup) "$PROJ")  # UX-2551
OUT=${OUT:-$PWD/arms}
mkdir -p "$OUT/xdg"
. "$PROJ/../own_cache.sh"  # UX-2500: the caller's cache is never the one wiped
export XDG_CONFIG_HOME="$OUT/xdg"
printf 'cache:\n  quota: 20G\n  reserved-disk-space: 2G\n' > "$XDG_CONFIG_HOME/buildstream2.conf"
[ "$MODE" != cap3 ] || printf 'build:\n  max-jobs: 3\n' >> "$XDG_CONFIG_HOME/buildstream2.conf"
OLDPWD_REPO=$(cd "$PROJ/../.." && pwd)
[ "$MODE" != patched ] || printf 'logging:\n  message-format: |\n\n    [%%{wallclock-us}][%%{elapsed}][%%{key}][%%{element}] %%{action} %%{message}\n' >> "$XDG_CONFIG_HOME/buildstream2.conf"  # stdout arrives batched; the message's own clock does not
[ "$MODE" != gate ] || exec env OUT="$OUT" "$PROJ/../20-forced-width/arms.sh"
[ "$MODE" != noharm ] || PROJ=$(cd "$PROJ/../10-jobserver" && pwd)  # four parallel elements: a graph that already fills the cores
{ [ "$MODE" = mixed ] || [ "$MODE" = mixed8 ]; } && PROJ=$(cd "$PROJ/../13-mixed-graph" && pwd)  # the giant plus 24 single-core elements, all ready at once
OPTS=
{ [ "$MODE" != heavy ] && [ "$MODE" != width ]; } || OPTS="--option giant_work cxx"
[ "$MODE" != grant ] || { PROJ=$(cd "$PROJ/../21-grant-order" && pwd); OPTS="--option giant_lines ${GRANT_LINES:-9800}"; }  # a giant and a wide sibling off its path
[ "$MODE" != twogiants ] || PROJ=$(cd "$PROJ/../14-two-giants" && pwd)  # two giants, two critical chains
[ "$MODE" != uneven ] || PROJ=$(cd "$PROJ/../14-two-giants" && pwd)
[ "$MODE" != widechain ] || PROJ=$(cd "$PROJ/../15-wide-chain" && pwd)  # one wide element ready at a time
if [ "$MODE" = memcap ] || [ "$MODE" = twomemgiants ] || [ "$MODE" = memgiant ]; then
    PROJ=$(cd "$PROJ/../16-memory-bound-giant" && pwd)  # cc1 sized to oversubscribe RAM 1.5x at one job per core
    OPTS="--option mem_lines $(awk -v n="$(nproc)" '/^MemTotal:/{per = $2 / 1024 * 1.5 / n; r = 80000
        split("80000 160000 240000 320000 480000", rungs, " ")
        for (i in rungs) if (rungs[i] / 1000 * 6.6 + 20 <= per && rungs[i] + 0 > r) r = rungs[i]; print r}' /proc/meminfo)"
    echo "::notice title=memgiant::$OPTS"
fi
if [ "$MODE" = memcap ]; then  # this shell and every child in a 20G cgroup; the host keeps its RAM
    CG=/sys/fs/cgroup/bga-cap
    echo +memory | sudo -n tee /sys/fs/cgroup/cgroup.subtree_control >/dev/null || true
    sudo -n mkdir -p "$CG" && echo 20G | sudo -n tee "$CG/memory.max" >/dev/null && echo $$ | sudo -n tee "$CG/cgroup.procs" >/dev/null || {
        echo "$0: no 20G cap could be set at $CG; nothing was built" >&2; exit 1; }  # uncapped, it reads the host
    echo "::notice title=memcap::$(cat /proc/self/cgroup) max $(cat "$CG/memory.max")"
fi
if [ "$MODE" = latepeak ]; then
    PROJ=$(cd "$PROJ/../17-late-peak-giant" && pwd)  # a link whose lto1 out-peaks every cc1 before it
    OPTS="--option unit_lines 20000 --option late_k 4"  # the measured point: lto1 4.43x cc1
fi
if [ "$MODE" = recc ]; then
    PROJ=$(cd "$PROJ/../19-recc-cache-only" && pwd)  # a recc-compiled giant beside a plain neighbour
    OPTS="--option giant_lines ${GIANT_LINES:-1800}"
    RECC_CAPTURE=${RECC_CAPTURE---recc-metrics redirect}  # the recc arms need the counters (UX-1808: the redirect is opt-in)
fi
NCPU=$(nproc)
SAFE=$(python3 -c 'import sys; from bga.correlate import safe_builder_cap as s; n = int(sys.argv[1]); print(s(n, min(n, 8)))' "$NCPU")  # UX-2006: bga's own rule
cd "$PROJ"
GEN=files/gen/cmake/generate.sh  # a clone staged before a pull is the old generator
[ ! -f "$GEN" ] || cmp -s ../10-jobserver/$GEN $GEN || cp ../10-jobserver/$GEN $GEN

summary() {
    for arm in $(cut -d' ' -f1 "$OUT/builds.txt" 2>/dev/null | sort -u); do
        echo "::notice title=$MODE $arm::$(grep "^$arm " "$OUT/builds.txt" | cut -d' ' -f2- | paste -sd';' -)"
    done
}
trap 'summary; wipe_own_cache || true' EXIT  # the wipe: $OUT is uploaded, the cache is up to 20G
trap 'exit 130' INT; trap 'exit 143' TERM

traced() {  # a capture whose hook never ran is not an arm (bwrap shim shadowed)
    python3 -c 'import json, sys; sys.exit(not json.load(open(sys.argv[1])).get("process_count"))' "$1"
}

peak() {
    python3 -c 'import json, sys
r = json.load(open(sys.argv[1]))
print(next((e.get("peak_work_concurrency") for e in r.get("per_element_parallelism") or []
            if e.get("element") in ("giant.bst", "giant-a.bst", "wide-1.bst", "uneven-256.bst")), "?"))' "$1" 2>/dev/null || echo "?"
}

busy() {  # host-wide busy CPU seconds: the sandbox's work is not bst's rusage
    awk '/^cpu /{print ($2+$3+$4+$7+$8)/100}' /proc/stat
}

shares() {  # UX-847's two shares and the pool mode, off the Plane 2 ledger
    python3 -c 'import json, sys
from bga.plane2 import jobserver_reductions
r = json.load(open(sys.argv[1])); pool = r.get("jobserver_pool") or {}
if not r.get("jobserver"): print("jobserver -"); sys.exit()
sh = (jobserver_reductions(r)["jobserver_shares"] if "jobserver_shares" in r or "jobserver_ledger" in r else None) or {}
i, s = [("%.2f" % v) if isinstance(v, (int, float)) and not isinstance(v, bool) else "-"
        for v in (sh.get("tokens_idle_share"), sh.get("tokens_starved_share"))]
adm = r.get("jobserver_admission_pool") or {}
print("pool %s idle %s starved %s admit %s wait %.1fs rank %s psiw %s" % (pool.get("mode"), i, s,
      adm.get("pool_size"), (adm.get("wait_total_us") or 0) / 1e6, adm.get("ranking_source"),
      (pool.get("memory") or {}).get("psi_memory_withdraws")) + " rssw %s" % (pool.get("memory") or {}).get("rss_withheld")
      + "".join(" %s %d" % (c, sum(b["count"] for b in (pool.get("decisions") or {}).get("by_cause") or [] if b["cause"] == c))
                for c in ("cpu_psi", "outside_load", "own_demand", "rss_unsettled"))
      + " joined %d/%d" % (sum(d.get("decision") == "joined" and not d.get("refused") for d in r.get("jobserver_decisions") or []),
                           len(r.get("jobserver_decisions") or []))
      + " tickets %s" % ("-" if pool.get("tickets_booked") is None else pool["tickets_booked"]))' "$1"
}

binaries() {  # the heaviest element's top binaries by kernel-measured CPU (UX-69)
    python3 -c 'import json, sys
bc = json.load(open(sys.argv[1])).get("binary_cost") or {}
rows = [v for v in bc.values() if v.get("available")]
top = max(rows, key=lambda v: v["measured_cpu_us"], default=None)
print("bin " + ",".join("%s:%.0fs" % (b["binary"], b["cpu_us"] / 1e6) for b in top["by_cpu"][:3]) if top else "bin ?")' "$1"
}

elements() {  # per element: work span s / peak / mean width, and the traced wall span
    python3 -c 'import json, sys
r = json.load(open(sys.argv[1]))
print("span %.1fs " % (r.get("wall_span_s") or 0) + ",".join("%s:%.1f/%s/%.1f" % (
    e["element"].replace(".bst", ""), e.get("work_span_s") or 0, e.get("peak_work_concurrency"),
    e.get("mean_work_concurrency") or 0) for e in r.get("per_element_parallelism") or []))' "$1"
}

stamp() {  # each output line prefixed with seconds since the build started
    python3 -uc 'import sys, time
t0 = time.monotonic()
for line in sys.stdin:
    sys.stdout.write("%.1f %s" % (time.monotonic() - t0, line))'
}

tail_s() {  # wall before bst's first START and after its closing summary: the capture's own
    awk -v w="$2" '/ START / && !h {h=$1} /Pipeline Summary/ && !t {t=$1} END{printf "head %.1fs tail %.1fs", h ? h : -1, t ? w - t : -1}' "$1"
}

mode_in() {  # mode_in <mode...>: is $MODE one of them
    for _mode in "$@"; do [ "$MODE" != "$_mode" ] || return 0; done
    return 1
}

per_element() {  # the modes whose arms print every element's width
    mode_in pairs cap3 heavy width uneven noharm mixed mixed8 grant twogiants widechain memgiant latepeak memcap twomemgiants recc
}

used_mb() {
    awk '/^MemTotal:/{t=$2} /^MemAvailable:/{a=$2} END{print int((t-a)/1024)}' /proc/meminfo
}

spined() {  # the spine alone reports how processes ended
    python3 -c 'import json, sys; sys.exit(not json.load(open(sys.argv[1])).get("process_outcomes"))' "$1"
}

why() {  # a failed arm's cause as a notice: bst's own failure lines and the kernel's OOM kills
    echo "::notice title=$1 failed::$(grep -E ' FAILURE |Killed|rror' "$OUT/$1.log" | head -3 | cut -c1-200 | paste -sd'|' -) | oom: $(sudo -n dmesg 2>/dev/null | grep -ciE 'out of memory|oom-kill') kill(s), $(sudo -n dmesg 2>/dev/null | grep -iE 'killed process' | tail -1 | cut -c1-160)"
    pool_line "$1"
}

pool_line() {  # UX-1134: whether the pool's gate ran - the controller's ledger, copied beside the capture on failure too
    echo "::notice title=$1 pool::$(python3 -c 'import json, sys
rows = [r for r in map(json.loads, open(sys.argv[1])) if "action" in r and "pool" in r]
acts = [r["action"] for r in rows]
held = [str(r.get("reason", "")) for r in rows if r["action"] == "hold"]
pools = [r["pool"] for r in rows] or ["-"]
print("start", pools[0], "max", max(pools), "ticks", len(rows), "adds", acts.count("add"),
      "rss-holds", sum(h.startswith("rss ") for h in held), "idle-holds", sum(h.startswith("tokens idle") for h in held),
      "withdraws", acts.count("withdraw"))' "$OUT/$1.json.jobserver_ledger.jsonl" 2>/dev/null || echo "no ledger at $OUT/$1.json.jobserver_ledger.jsonl")"
}

build() {  # build <arm> <repeat> <plane2 path or -> -- <command...>
    arm=$1 i=$2 plane2=$3; shift 4
    [ "${KEEP:-}" = 1 ] || { wipe_own_cache; rm -rf .bga; }  # KEEP=1: a warm pass keeps the cache
    m0=$(used_mb); b0=$(busy)
    (while :; do used_mb; sleep 1; done) > "$OUT/mem" & sampler=$!
    { /usr/bin/time -f '%e' -o "$OUT/time" "$@" 2>&1 || echo "BGA-ARM-FAILED"; } | stamp > "$OUT/$arm-$i.log"
    ! grep -q '^[0-9.]* BGA-ARM-FAILED$' "$OUT/$arm-$i.log" || { kill $sampler; why "$arm-$i"; tail -40 "$OUT/$arm-$i.log"; exit 1; }
    b1=$(busy); kill $sampler; read -r wall < "$OUT/time"
    [ "$MODE" != noharm ] || [ "$i" != 1 ] || { echo "== $arm head"; sed -n '1,/ START /p' "$OUT/$arm-$i.log" | cut -c1-200; }
    ! mode_in memcap twomemgiants || pool_line "$arm-$i"
    [ "$MODE" != memcap ] || echo "::notice title=memcap $i::cgroup peak $(( $(cat /sys/fs/cgroup/bga-cap/memory.peak 2>/dev/null || echo 0) / 1048576 ))M, $(grep -E '^oom_kill ' /sys/fs/cgroup/bga-cap/memory.events 2>/dev/null)"
    ! mode_in mixed grant twogiants widechain memgiant latepeak memcap twomemgiants || [ "$i" != 1 ] || { echo "== $arm bst lines"; grep -E ' (START|SUCCESS|FAILURE) |Pipeline Summary' "$OUT/$arm-$i.log" | cut -c1-160; }
    mem=$(( $(sort -n "$OUT/mem" | tail -1) - m0 ))
    [ "$plane2" = - ] || plane2=$(ls $plane2 2>/dev/null | tail -1)
    case $plane2 in -|/*|"") ;; *) plane2=$PWD/$plane2 ;; esac  # `overhead` globs .bga/, and shares() reads from the repo root
    [ "$plane2" = - ] || traced "$plane2" || { echo "::error title=$arm::Plane 2 traced 0 processes"; exit 1; }
    case $arm in spine|all) spined "$plane2" || { echo "::error title=$arm::no process outcomes"; exit 1; } ;; esac
    p=$([ "$plane2" = - ] && echo - || peak "$plane2")
    cpu=$(python3 -c "print(f'{$b1 - $b0:.0f}')")
    js=$([ "$plane2" = - ] && echo - || (cd "$OLDPWD_REPO" && shares "$plane2"; binaries "$plane2"
        { ! per_element || elements "$plane2"; }) | paste -sd' ' -)
    case "$arm $js" in auto*" joined 0/"*) echo "::error title=$arm::no sandbox joined the jobserver ($js)"; exit 1 ;; esac  # UX-2354
    steps=$(sed -n 's/^[0-9.]* \(bga head: .*\)$/\1/p' "$OUT/$arm-$i.log" | tail -1)  # UX-2354: the capture's own line at bst's exec
    echo "$arm wall ${wall}s $(tail_s "$OUT/$arm-$i.log" "$wall") cpu ${cpu}s mem ${mem}M giant-peak $p $js ${steps:-bga head: none printed}" | tee -a "$OUT/builds.txt"
}

for i in 1 2 3; do
    [ "$MODE" != twomemgiants ] || [ "$i" != 3 ] || break  # two giants a build: two repeats fit the job's 90 minutes
    ! mode_in pairs heavy width uneven recc patched patchedcpu grant || [ "$i" -le "${REPEATS:-3}" ] || break
    case $MODE in
    pairs|cap3|heavy|noharm)
        for m in off auto; do
            build "$m" "$i" "$OUT/$m-$i.json" -- bga capture run --run-dir "$OUT/run-$m-$i" \
                --jobserver "$m" . "$OUT/$m-$i.json" -- bst $OPTS build all.bst
        done ;;
    width)  # UX-2502: what each further slot buys, and whether make's own -j buys the same
        for a in quarter:1 half:2 most:3 full:4; do
            m=${a%%:*} n=$((NCPU * ${a##*:} / 4)); [ "$n" -ge 1 ] || n=1
            build "$m" "$i" "$OUT/$m-$i.json" -- bga capture run --run-dir "$OUT/run-$m-$i" \
                --jobserver "$n" --jobserver-pool fixed . "$OUT/$m-$i.json" -- bst $OPTS build all.bst
        done
        build plain "$i" "$OUT/plain-$i.json" -- bga capture run --run-dir "$OUT/run-plain-$i" \
            --jobserver off . "$OUT/plain-$i.json" -- bst --max-jobs "$NCPU" $OPTS build all.bst ;;
    uneven)  # UX-2503: a fixed -j is right while four share the host or while one is left, never both
        HALF=$((NCPU / 2)); [ "$HALF" -ge 1 ] || HALF=1
        QUARTER=$((NCPU / 4)); [ "$QUARTER" -ge 1 ] || QUARTER=1
        for a in "j-quarter:off:--max-jobs $QUARTER" "j-half:off:--max-jobs $HALF" "j-full:off:--max-jobs $NCPU" \
                 "auto:auto:" "pool-half:$HALF --jobserver-pool fixed:"; do
            m=${a%%:*} j=$(echo "$a" | cut -d: -f2) b=${a##*:}
            build "$m" "$i" "$OUT/$m-$i.json" -- bga capture run --run-dir "$OUT/run-$m-$i" \
                --jobserver $j . "$OUT/$m-$i.json" -- bst $b --builders 4 build uneven.bst
        done ;;
    mixed)
        build off4 "$i" "$OUT/off4-$i.json" -- bga capture run --run-dir "$OUT/run-off4-$i" \
            --jobserver off . "$OUT/off4-$i.json" -- bst build all.bst
        build off32 "$i" "$OUT/off32-$i.json" -- bga capture run --run-dir "$OUT/run-off32-$i" \
            --jobserver off . "$OUT/off32-$i.json" -- bst --builders 32 build all.bst
        build auto32 "$i" "$OUT/auto32-$i.json" -- bga capture run --run-dir "$OUT/run-auto32-$i" \
            --jobserver auto . "$OUT/auto32-$i.json" -- bst --builders 32 build all.bst
        build patched32 "$i" "$OUT/patched32-$i.json" -- bga capture run --run-dir "$OUT/run-patched32-$i" \
            --jobserver auto --bst-patch jobserver . "$OUT/patched32-$i.json" -- "$(command -v bst)" --builders 32 build all.bst ;;  # UX-2009: the patch needs the venv's console script
    grant)  # UX-2141: four arms, interleaved; the patch refuses admission, so `patched` and `auto-adm` are separate
        BST=$(command -v bst); GB=${GRANT_BUILDERS:-32}
        build off "$i" "$OUT/off-$i.json" -- bga capture run --run-dir "$OUT/run-off-$i" \
            --jobserver off . "$OUT/off-$i.json" -- bst $OPTS --builders "$GB" build all.bst
        build auto "$i" "$OUT/auto-$i.json" -- bga capture run --run-dir "$OUT/run-auto-$i" \
            --jobserver auto . "$OUT/auto-$i.json" -- bst $OPTS --builders "$GB" build all.bst
        build auto-adm "$i" "$OUT/auto-adm-$i.json" -- env BGA_ADMISSION=1 bga capture run --run-dir "$OUT/run-auto-adm-$i" \
            --jobserver auto . "$OUT/auto-adm-$i.json" -- bst $OPTS --builders "$GB" build all.bst
        build patched "$i" "$OUT/patched-$i.json" -- bga capture run --run-dir "$OUT/run-patched-$i" \
            --jobserver auto --bst-patch jobserver . "$OUT/patched-$i.json" -- "$BST" $OPTS --builders "$GB" build all.bst ;;
    mixed8)  # bga's safe cap: 16 cores less the giant's 8
        build off8 "$i" "$OUT/off8-$i.json" -- bga capture run --run-dir "$OUT/run-off8-$i" \
            --jobserver off . "$OUT/off8-$i.json" -- bst --builders 8 build all.bst
        build auto8 "$i" "$OUT/auto8-$i.json" -- bga capture run --run-dir "$OUT/run-auto8-$i" \
            --jobserver auto . "$OUT/auto8-$i.json" -- bst --builders 8 build all.bst ;;
    twogiants|widechain|memgiant)  # the default under test against bst's own
        build off "$i" "$OUT/off-$i.json" -- bga capture run --run-dir "$OUT/run-off-$i" \
            --jobserver off . "$OUT/off-$i.json" -- bst $OPTS build all.bst
        build autocap "$i" "$OUT/autocap-$i.json" -- bga capture run --run-dir "$OUT/run-autocap-$i" \
            --jobserver auto . "$OUT/autocap-$i.json" -- bst $OPTS --builders "$SAFE" build all.bst ;;
    memcap)  # memgiant's autocap arm alone: `off` at 8 jobs may not fit 20G, and is not the question
        build autocap "$i" "$OUT/autocap-$i.json" -- bga capture run --run-dir "$OUT/run-autocap-$i" \
            --jobserver auto . "$OUT/autocap-$i.json" -- bst $OPTS --builders "$SAFE" build all.bst ;;
    twomemgiants)  # no --builders: the seed is cores - 1 before UX-1283, bst's max-jobs - 1 after
        build auto "$i" "$OUT/auto-$i.json" -- bga capture run --run-dir "$OUT/run-auto-$i" \
            --jobserver auto . "$OUT/auto-$i.json" -- bst $OPTS build both.bst ;;
    latepeak)  # memgiant's two arms, raw logs kept for the late-peak ratio
        for m in off autocap; do
            j=$([ "$m" = off ] && echo off || echo auto); b=$([ "$m" = off ] || echo "--builders $SAFE")
            build "$m" "$i" "$OUT/$m-$i.json" -- bga capture run --run-dir "$OUT/run-$m-$i" --raw-log "$OUT/$m-$i.trace.log" \
                --jobserver "$j" . "$OUT/$m-$i.json" -- bst $OPTS $b build all.bst
        done
        echo "::notice title=latepeak $i::$(for m in off autocap; do echo "$m $(python3 "$OLDPWD_REPO/examples/check_shape_property.py" \
            late-peak "$OUT/$m-$i.trace.log" giant.bst 3)"; done | paste -sd';' -)" ;;  # UX-2008: 3, under x64's 4.0
    recc)  # five builds; each recc arm's cold pass wipes the cache, its warm pass reuses it
        build js "$i" "$OUT/js-$i.json" -- bga capture run --run-dir "$OUT/run-js-$i" \
            --jobserver auto . "$OUT/js-$i.json" -- bst $OPTS --option recc off build all.bst
        for pair in recc:off both:auto; do
            a=${pair%%:*} j=${pair##*:}
            build "$a-cold" "$i" "$OUT/$a-cold-$i.json" -- bga capture run --run-dir "$OUT/run-$a-cold-$i" $RECC_CAPTURE \
                --jobserver "$j" . "$OUT/$a-cold-$i.json" -- bst $OPTS --option recc on build all.bst
            bst $OPTS --option recc on artifact delete giant.bst neighbour.bst
            KEEP=1
            build "$a-warm" "$i" "$OUT/$a-warm-$i.json" -- bga capture run --run-dir "$OUT/run-$a-warm-$i" $RECC_CAPTURE \
                --jobserver "$j" . "$OUT/$a-warm-$i.json" -- bst $OPTS --option recc on build all.bst
            KEEP=
        done ;;
    overhead)
        build none "$i" - -- bst build all.bst
        build capture "$i" ".bga/runs/*/plane2.json" -- bga snapshot --no-trace-opens -- bst build all.bst
        build trace "$i" ".bga/runs/*/plane2.json" -- bga snapshot --trace-opens -- bst build all.bst
        build spine "$i" ".bga/runs/*/plane2.json" -- bga snapshot --no-trace-opens --trace-spine on -- bst build all.bst
        build all "$i" ".bga/runs/*/plane2.json" -- bga snapshot --trace-opens --trace-spine on -- bst build all.bst ;;
    patched)  # UX-2216: three arms on two examples, interleaved; BST is the venv's console script the patch requires
        BST=$(command -v bst)
        for ex in 11-serial-giant:giant 13-mixed-graph:mixed; do
            cd "$PROJ/../${ex%%:*}"; e=${ex##*:}
            for a in off:off:"$SAFE" auto:auto:"$SAFE" patched:auto:"$NCPU"; do
                m=${a%%:*} j=$(echo "$a" | cut -d: -f2) b=${a##*:}
                p=$([ "$m" = patched ] && echo "--bst-patch jobserver" || true)
                build "$e-$m" "$i" "$OUT/$e-$m-$i.json" -- bga capture run --run-dir "$OUT/run-$e-$m-$i" \
                    --jobserver "$j" $p . "$OUT/$e-$m-$i.json" -- "$BST" --option giant_lines "${PATCHED_LINES:-9800}" --builders "$b" build all.bst
            done
        done
        cd "$PROJ"
        [ "$i" != 1 ] || echo "::notice title=patched builders::off/auto $SAFE (the safe cap), patched $NCPU" ;;
    patchedcpu)  # UX-2370: builders and the patch apart - off/auto at the safe cap and at cores, patched at cores
        BST=$(command -v bst)
        cd "$PROJ/../13-mixed-graph"
        for a in off:off:"$SAFE" off8:off:"$NCPU" auto:auto:"$SAFE" auto8:auto:"$NCPU" patched:auto:"$NCPU"; do
            m=${a%%:*} j=$(echo "$a" | cut -d: -f2) b=${a##*:}
            p=$([ "$m" = patched ] && echo "--bst-patch jobserver" || true)
            (cd "$OLDPWD_REPO" && exec python3 -m tools.patched_cpu sample "$OUT/mixed-$m-$i.procs.json") & smp=$!
            build "mixed-$m" "$i" "$OUT/mixed-$m-$i.json" -- bga capture run --run-dir "$OUT/run-mixed-$m-$i" \
                --jobserver "$j" $p . "$OUT/mixed-$m-$i.json" -- "$BST" --option giant_lines "${PATCHED_LINES:-9800}" --builders "$b" build all.bst
            kill "$smp"; wait "$smp" || true
        done
        cd "$PROJ"
        [ "$i" != 1 ] || echo "::notice title=patchedcpu builders::safe cap $SAFE, cores $NCPU" ;;
    diag)  # one small auto capture, its report's shape printed whole
        build diag 1 "$OUT/diag.json" -- bga capture run --run-dir "$OUT/run-diag" --jobserver auto \
            . "$OUT/diag.json" -- bst --option giant_lines 1800 build all.bst
        tail -60 "$OUT/diag-1.log"
        python3 -c 'import json, sys
r = json.load(open(sys.argv[1]))
print("keys", sorted(r))
for k in ("per_element_parallelism", "jobserver_decisions", "jobserver_pool"):
    print(k, json.dumps(r.get(k))[:1500])' "$OUT/diag.json"
        find "$OUT/run-diag" -maxdepth 2 | head -40
        exit 0 ;;
    *) echo "usage: $0 pairs|cap3|heavy|width|uneven|noharm|mixed|mixed8|grant|twogiants|widechain|memgiant|memcap|twomemgiants|latepeak|recc|gate|patched|patchedcpu|overhead|diag" >&2; exit 2 ;;
    esac
done

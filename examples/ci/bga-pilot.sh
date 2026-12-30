#!/usr/bin/env bash
# bga pilot kit (UX-1288): run bga in a team's CI, report-only, from one script.
#
#   bga-pilot.sh setup                 this job's own pinned install, then `bga doctor`
#   bga-pilot.sh capture [-- CMD ...]  the build under `bga capture run`, bundle kept
#   bga-pilot.sh report                `bga compare` against the kept builds, as a CI comment
#
# CI-agnostic: every switch is an environment variable with its default
# below, and docs/guides/pilot.md carries the one table of them. Report-only
# unless PILOT_ENFORCE=on: `report` exits 0 whatever the verdict.
#
# Safe where jobs share a machine or a kept directory, and where a machine is
# kept between jobs (UX-4120): each job works in a folder of its own.
set -uo pipefail

# --- switches: docs/guides/pilot.md "Every switch", one row each ---
: "${PILOT_BGA_COMMIT:=}"
: "${PILOT_BGA_REPO:=https://github.com/rmorozov/buildstream-graph-analysis}"
: "${PILOT_PROJECT:=.}"
: "${PILOT_TARGET:=}"
: "${PILOT_BUILD_TYPE:=review}"
: "${PILOT_BUILD_VARIANT:=}"
: "${PILOT_REVIEW_SAMPLE:=25}"
: "${PILOT_JOBSERVER:=off}"
: "${PILOT_ADMISSION:=off}"
: "${PILOT_TRACE_OPENS:=off}"
: "${PILOT_TRACE_SPINE:=off}"
: "${PILOT_BAND_WINDOW:=10}"
: "${PILOT_ELEMENT_WINDOW:=15}"
: "${PILOT_CROSS_HOST:=off}"
: "${PILOT_KEEP_DIR:=bga-pilot-kept}"
: "${PILOT_KEEP_LAST:=30}"
: "${PILOT_JOB:=}"
: "${PILOT_ENFORCE:=off}"
# --- end switches ---
WORK_ROOT="${TMPDIR:-/tmp}/bga-pilot-$(id -u)"
WORK_DIR=""        # this job's folder in it: `ready`, `venv`, and one `build-*` folder per class
STATE_DIR=""       # that class's folder: its snapshot and `candidate`, the snapshot's name
STALE_MINUTES=1440 # a folder that no step used for a day belongs to a job that never reached `report`

say() { printf 'bga-pilot: %s\n' "$*" >&2; }

on_off() {
    case "$2" in
        on | off) ;;
        *) say "$1=$2: expected on or off"; exit 2 ;;
    esac
}

check_switches() {
    on_off PILOT_ADMISSION "$PILOT_ADMISSION"
    on_off PILOT_TRACE_OPENS "$PILOT_TRACE_OPENS"
    on_off PILOT_CROSS_HOST "$PILOT_CROSS_HOST"
    on_off PILOT_ENFORCE "$PILOT_ENFORCE"
    case "$PILOT_TRACE_SPINE" in off | on | auto) ;; *) say "PILOT_TRACE_SPINE=$PILOT_TRACE_SPINE: expected off, on or auto"; exit 2 ;; esac
    case "$PILOT_JOBSERVER" in off | auto | [1-9] | [1-9][0-9] | [1-9][0-9][0-9]) ;; *) say "PILOT_JOBSERVER=$PILOT_JOBSERVER: expected off, auto or a token count"; exit 2 ;; esac
    if [ "$PILOT_ADMISSION" = on ] && [ "$PILOT_JOBSERVER" != off ]; then say "PILOT_ADMISSION=on: BGA_ADMISSION=1 was removed (UX-2611); set PILOT_ADMISSION=off"; exit 2; fi
    case "$PILOT_REVIEW_SAMPLE" in [0-9] | [1-9][0-9] | 100) ;; *) say "PILOT_REVIEW_SAMPLE=$PILOT_REVIEW_SAMPLE: expected a percentage, 0-100"; exit 2 ;; esac
    case "$PILOT_BAND_WINDOW" in [3-9] | [1-9][0-9]) ;; *) say "PILOT_BAND_WINDOW=$PILOT_BAND_WINDOW: expected 3-99 runs"; exit 2 ;; esac
    case "$PILOT_ELEMENT_WINDOW" in [1-9][0-9]) ;; *) say "PILOT_ELEMENT_WINDOW=$PILOT_ELEMENT_WINDOW: expected 10-99 runs"; exit 2 ;; esac
    case "$PILOT_KEEP_LAST" in [1-9] | [1-9][0-9] | [1-9][0-9][0-9]) ;; *) say "PILOT_KEEP_LAST=$PILOT_KEEP_LAST: expected a count of bundles"; exit 2 ;; esac
    if [ -z "$PILOT_BUILD_TYPE" ]; then say "PILOT_BUILD_TYPE is empty: name the build (night, review, ...)"; exit 2; fi
}

slug() { printf '%s' "$1" | tr ',=/ ' '_-__'; }

# One kept directory per comparison class, so a band never reads another class's bundles.
class_dir() { printf '%s/%s/%s' "$PILOT_KEEP_DIR" "$PILOT_BUILD_TYPE" "$(slug "${PILOT_BUILD_VARIANT:-default}")"; }

# The three steps of a job share its project directory and two jobs do not: its path and its inode, for
# containers that share a /tmp may each have a /workspace. PILOT_JOB says it where that does not hold.
name_work() {
    local job="$PILOT_JOB"
    if [ -z "$job" ]; then
        job="$(cd -P -- "$PILOT_PROJECT" 2>/dev/null && pwd -P && stat -c %d:%i .)" || job="$PWD/$PILOT_PROJECT"
    fi
    WORK_DIR="$WORK_ROOT/$(printf '%s' "$job" | sha256sum | cut -c1-16)"
    STATE_DIR="$WORK_DIR/build-$(slug "$PILOT_BUILD_TYPE")-$(slug "${PILOT_BUILD_VARIANT:-default}")"
}

# /tmp is anyone's, and `ready` names a program to run: a folder that somebody else made under this name is not used.
work_is_ours() {
    if [ -L "$WORK_ROOT" ] || [ ! -O "$WORK_ROOT" ]; then say "$WORK_ROOT is not this user's"; return 1; fi
}

open_work() {
    (umask 077 && mkdir -p "$WORK_ROOT") && work_is_ours || return 1
    mkdir -p "$WORK_DIR" && touch "$WORK_DIR/used"
}

# hold FD FILE [-s]: a lock until this script ends. No build inherits it (`8>&- 9>&-`): a daemon it leaves would hold it.
hold() {
    if ! eval "exec $1>>\"\$2\""; then return 1; fi
    if command -v flock >/dev/null; then flock -n ${3:+"$3"} "$1"; fi
}

sweep_work() {
    local folder
    for folder in "$WORK_ROOT"/*/; do
        # Asked and deleted under the folder's lock, or a job that comes back to it could begin in between.
        if [ -e "${folder}used" ]; then
            # shellcheck disable=SC2016 # the inner bash expands these
            flock -n "${folder}used" bash -c 'if [ -n "$(find "$1used" -mmin "+$2")" ]; then rm -rf "$1"; fi' _ "$folder" "$STALE_MINUTES"
        fi
    done
}

# One line per build, captured or plain: the plain review builds are the overhead control.
ledger_build() {
    if ! { mkdir -p "$PILOT_KEEP_DIR" \
        && printf '%s\t%s\t%s\t%s\t%s\t%s\n' "$1" "$PILOT_BUILD_TYPE" "${PILOT_BUILD_VARIANT:-default}" "$2" "$3" "$4" \
            >>"$PILOT_KEEP_DIR/builds.tsv"; }; then
        say "cannot write $PILOT_KEEP_DIR/builds.tsv; this build's wall is not kept"
    fi
}

cmd_setup() {
    case "$PILOT_BGA_COMMIT" in
        *[!0-9a-f]* | "") say "PILOT_BGA_COMMIT must be a full 40-character commit sha, got '$PILOT_BGA_COMMIT'"; exit 2 ;;
    esac
    if [ "${#PILOT_BGA_COMMIT}" -ne 40 ]; then
        say "PILOT_BGA_COMMIT must be a full 40-character commit sha, got ${#PILOT_BGA_COMMIT} characters"
        exit 2
    fi
    open_work || { say "no working folder: the build will run without bga"; exit 1; }
    sweep_work
    if ! hold 9 "$WORK_DIR/used"; then
        say "another job builds in the same project directory now: set PILOT_JOB to a name that only this job has"
        exit 1
    fi
    rm -rf "$WORK_DIR/ready" "$WORK_DIR/venv" "$WORK_DIR"/build-*
    # An environment of this job's own: a shared one keeps an older commit of the same version, and an install
    # there replaces files under a capture of another job. pip is the machine's, so no python3-venv is needed.
    local venv="$WORK_DIR/venv" pip
    if ! { pip="$(python3 -c 'import os, pip; print(os.path.dirname(pip.__file__))')" \
        && python3 -m venv --without-pip "$venv" \
        && run bga "$venv/bin/python" "$pip" install --quiet --disable-pip-version-check --ignore-installed \
            "bga @ git+$PILOT_BGA_REPO@$PILOT_BGA_COMMIT" \
        && [ -x "$venv/bin/bga" ]; }; then
        say "install failed"
        exit "${STOPPED:-1}"
    fi
    # A failed doctor fails this step and leaves no `ready`: `capture` then runs the plain build.
    run bga "$venv/bin/bga" doctor "$PILOT_PROJECT" || { say "bga doctor failed: the build will run without bga"; exit "${STOPPED:-1}"; }
    printf '%s\n' "$venv/bin/bga" >"$WORK_DIR/ready"
}

# --- the programs that a step runs, and the signals that end them ---
STOPPED="" # the first signal's exit code
SIGNALS=0
CHILD=""  # the program's pid while it runs
PASSED="" # whether it got the signal
MARK="BGA_PILOT_BUILD=$$-$RANDOM"

on_signal() {
    STOPPED="${STOPPED:-$2}"
    SIGNALS=$((SIGNALS + 1))
    if [ -n "$CHILD" ]; then pass_on "$1"; fi
}

# bga ends its build itself, by the signal it gets. A second signal makes `stop_plain` hurry.
pass_on() {
    if [ "$ARM" = bga ]; then
        PASSED=1
        kill -s "$1" "$CHILD" 2>/dev/null
    elif [ -z "$PASSED" ]; then
        PASSED=1
        stop_plain
    fi
}

# The processes of a plain build, by the mark in their environment: a script's death leaves its `bst` to nobody.
marked() { grep -lzxF -- "$MARK" /proc/[0-9]*/environ 2>/dev/null | cut -d/ -f3; }

# `bst` itself or the interpreter that runs it, and not the `timeout 3600 bst` around it
is_bst() {
    local -a argv=()
    mapfile -d '' -t argv 2>/dev/null <"/proc/$1/cmdline"
    local word name="${argv[0]:-}"
    case "${name##*/}" in
        python* | bash | sh)
            for word in "${argv[@]:1}"; do
                name="$word"
                if [ "${word#-}" = "$word" ]; then break; fi
            done
            ;;
    esac
    case "${name##*/}" in bst | .bst-wrapped) ;; *) return 1 ;; esac
}

running_bst() {
    local pid
    for pid in $(marked); do if is_bst "$pid"; then echo "$pid"; fi; done
}

# What runs PID, up to this script: the script or the `timeout` around a `bst`.
around() {
    local pid="$1"
    while pid="$(sed 's/.*) //' "/proc/$pid/stat" 2>/dev/null | cut -d' ' -f2)" && [ "${pid:-1}" -gt 1 ] && [ "$pid" != $$ ]; do
        if ! is_bst "$pid"; then echo "$pid"; fi
    done
}

# within CMD ...: up to 20 s for CMD to say nothing, and 2 s once a second signal came
within() {
    local tries
    for ((tries = 0; tries < (SIGNALS > 1 ? 10 : 100); tries++)); do
        if [ -z "$("$@")" ]; then return; fi
        sleep 0.2
    done
    return 1
}

left() {
    marked
    if kill -0 "$CHILD" 2>/dev/null; then echo "$CHILD"; fi
}

# A `bst` gets the SIGINT of a Ctrl-C: it ends its jobs and its cache daemon, which SIGTERM leaves running. What is around it
# stands still meanwhile, or a script would go on to its next step and a `timeout` would pass its own signal on.
stop_plain() {
    local signal pid tries running
    for tries in 1 2 3 4 5 6 7 8 9 10; do # the mark is there from the command's own exec on
        if grep -qx "$CHILD" < <(marked) || ! kill -0 "$CHILD" 2>/dev/null; then break; fi
        sleep 0.1
    done
    running="$(running_bst)"
    for pid in $(for tries in $running; do around "$tries"; done); do kill -s STOP "$pid" 2>/dev/null; done
    for pid in $running; do kill -s INT "$pid" 2>/dev/null; done
    within running_bst
    for signal in TERM KILL; do
        for pid in $(left); do kill -s "$signal" "$pid" 2>/dev/null; done
        for pid in $(left); do kill -s CONT "$pid" 2>/dev/null; done
        if within left; then return; fi
    done
}

# run plain|bga CMD ...: in the background, for bash runs a trap only once a foreground command ended.
run() {
    local rc
    ARM="$1"
    shift
    PASSED=""
    trap 'on_signal HUP 129' HUP
    trap 'on_signal INT 130' INT
    trap 'on_signal TERM 143' TERM
    if [ "$ARM" = plain ]; then
        # `trap -`: POSIX starts a background command with SIGINT ignored, which ends `bst` cleanly; bash 5.2 does not here
        (trap - HUP INT QUIT TERM && cd "$PILOT_PROJECT" && exec env "$MARK" "$@") <&0 7>&- 8>&- 9>&- &
    else
        (trap - HUP INT QUIT TERM && exec "$@") <&0 7>&- 8>&- 9>&- &
    fi
    CHILD=$!
    if [ -n "$STOPPED" ] && [ -z "$PASSED" ]; then pass_on TERM; fi
    while :; do
        rc=0
        wait "$CHILD" || rc=$?
        if ! kill -0 "$CHILD" 2>/dev/null; then break; fi
    done
    CHILD=""
    trap - HUP INT TERM
    return "${STOPPED:-$rc}"
}

CLAIM="" # this build's name in the kept directory

# The build's name: its second, and a number where another build of the class has that one, on any machine that
# shares the kept directory. The claim is a directory there, so two builds cannot both make it.
claim_name() {
    local kept="$1" base number=0 taken
    base="$(date -u +%Y%m%dT%H%M%SZ)"
    NAME="$base"
    if mkdir -p "$kept" && [ -w "$kept" ]; then
        find "$kept" -maxdepth 1 -name '.building-*' -mmin +10080 -exec rm -rf {} + 2>/dev/null
        # After the last one of this second: the name of a bundle that was deleted would sort before it.
        for taken in "$kept/.building-$base"* "$kept/$base"*.bga-bundle.tar.gz; do
            taken="${taken##*/}" taken="${taken#.building-}" taken="${taken%.bga-bundle.tar.gz}"
            case "$taken" in
                "$base") taken=0 ;;
                "$base"-[0-9][0-9]) taken="$((10#${taken##*-}))" ;;
                *) continue ;;
            esac
            if [ "$taken" -ge "$number" ]; then number=$((taken + 1)); fi
        done
        for (( ; number < 100; number++)); do
            if [ "$number" -gt 0 ]; then NAME="$(printf '%s-%02d' "$base" "$number")"; fi
            if mkdir "$kept/.building-$NAME" 2>/dev/null; then
                CLAIM="$kept/.building-$NAME"
                if [ ! -e "$kept/$NAME.bga-bundle.tar.gz" ]; then return; fi
                drop_claim
            fi
        done
    fi
    NAME="$base"
    say "cannot write in $kept; this build is not kept"
}

drop_claim() {
    if [ -n "$CLAIM" ]; then rm -rf "$CLAIM"; fi
    CLAIM=""
}

# What the build itself came to: its exit code, `began` where nothing says, and nothing where bga never started it.
build_end() {
    if [ -e "$STATE_DIR/end" ]; then
        grep . "$STATE_DIR/end" || echo began
    elif grep -qm1 'INFO: bga-clocks start ' "$STATE_DIR/build.log" 2>/dev/null; then
        tail -n 1 "$STATE_DIR/build.log" | sed -n 's/.* INFO: Return code: \([0-9]*\)$/\1/p' | grep . || echo began
    fi
}

plain_build() {
    local arm="$1" began=$SECONDS rc=0
    shift
    run plain "$@" || rc=$?
    ledger_build "$NAME" "$arm" $((SECONDS - began)) "$rc"
    return "$rc"
}

cmd_capture() {
    local -a build
    if [ "$#" -gt 0 ]; then
        build=("$@")
    elif [ -n "$PILOT_TARGET" ]; then
        build=(bst build "$PILOT_TARGET")
    else
        say "nothing to build: set PILOT_TARGET or pass the command after --"
        exit 2
    fi

    local kept why="" arm=unready
    kept="$(class_dir)"
    trap drop_claim EXIT
    claim_name "$kept"
    local snapshot="$STATE_DIR/$NAME"
    if ! open_work; then
        why="no working folder"
    elif ! hold 9 "$WORK_DIR/used" -s || ! hold 8 "$STATE_DIR.lock"; then
        why="another job builds this class in the same project directory; set PILOT_JOB to a name that only this job has"
        touch "$STATE_DIR/mixed" 2>/dev/null # `report` cannot tell whose result that is, then
    else
        rm -rf "$STATE_DIR" # an earlier build's result is not this one's, whatever becomes of this one
        if [ ! -s "$WORK_DIR/ready" ]; then
            why="setup did not pass, or ran in another checkout: then set PILOT_JOB"
        elif [ "$PILOT_BUILD_TYPE" = review ] && [ $((RANDOM % 100)) -ge "$PILOT_REVIEW_SAMPLE" ]; then
            why="not in the ${PILOT_REVIEW_SAMPLE}% review sample"
            arm=plain
        elif ! mkdir -p "$snapshot"; then
            why="no working folder"
        fi
    fi
    if [ -n "$why" ]; then
        say "building without bga: $why"
        plain_build "$arm" "${build[@]}"
        return
    fi

    export BGA_BUILD_TYPE="$PILOT_BUILD_TYPE"
    export BGA_BUILD_VARIANT="$PILOT_BUILD_VARIANT"
    unset BGA_ADMISSION

    local -a capture=(--run-dir "$snapshot/run" --host-samples "$snapshot/host-samples.jsonl"
        --wrapped-log "$STATE_DIR/build.log" --jobserver "$PILOT_JOBSERVER" --trace-spine "$PILOT_TRACE_SPINE")
    if [ "$PILOT_TRACE_OPENS" = on ]; then capture+=(--trace-opens); fi
    local -a recorded=("${build[@]}")
    # The log of a `bst` says that it began and how it ended; a script has none, so it says so itself.
    if [[ "${build[0]}" != bst && "${build[0]}" != */bst ]]; then
        # shellcheck disable=SC2016 # the inner bash expands these
        recorded=(bash -c ': >"$0" || exit; "$@"; rc=$?; echo "$rc" >"$0"; exit "$rc"' "$STATE_DIR/end" "${build[@]}")
    fi

    local began=$SECONDS rc=0 end
    run bga "$(cat "$WORK_DIR/ready")" capture run "${capture[@]}" "$PILOT_PROJECT" "$snapshot/plane2.json" \
        -- "${recorded[@]}" || rc=$?
    if [ -n "$STOPPED" ]; then
        ledger_build "$NAME" captured $((SECONDS - began)) "$rc"
        say "cancelled; this build is not kept"
        rm -rf "$STATE_DIR"
        return "$rc"
    fi
    end="$(build_end)"
    if [ "$rc" -ne 0 ] && [ -z "$end" ]; then
        rm -rf "$STATE_DIR"
        say "building without bga: the recording did not begin (exit $rc)"
        plain_build unready "${build[@]}"
        return
    fi
    case "$end" in
        "" | *[!0-9]* | "$rc") ;;
        *)
            say "bga exited $rc after a build that exited $end; this step exits with the build's"
            rc="$end"
            ;;
    esac
    ledger_build "$NAME" captured $((SECONDS - began)) "$rc"
    keep_bundle "$kept" "$snapshot"
    if [ -n "$STOPPED" ]; then
        say "cancelled; this build is not kept"
        rm -rf "$STATE_DIR"
        return "$STOPPED"
    fi
    rm -f "$STATE_DIR/build.log" "$STATE_DIR/end"
    touch "$WORK_DIR/used"
    return "$rc"
}

# Keeping the bundle never fails the job; the build's own exit code does.
keep_bundle() {
    local kept="$1" snapshot="$2"
    if [ ! -d "$snapshot/run" ]; then
        say "the capture wrote no run directory; nothing to keep"
    elif [ -z "$CLAIM" ]; then
        say "this build is not kept"
    # beside its place, so a report of another job never reads half of it
    elif run bga "$(cat "$WORK_DIR/ready")" bundle --export "$snapshot" -o "$CLAIM/bundle.tar.gz" >"$CLAIM/bundle.out" \
        && mv "$CLAIM/bundle.tar.gz" "$kept/$NAME.bga-bundle.tar.gz"; then
        # Not its lines that name the path beside the bundle's place, which is gone now.
        grep -vF '/.building-' "$CLAIM/bundle.out" >&2
        say "kept $kept/$NAME.bga-bundle.tar.gz"
        printf '%s\n' "$NAME" >"$STATE_DIR/candidate"
        drop_old "$kept"
        return
    else
        say "bundle export failed; this build is not kept"
    fi
    rm -rf "$snapshot"
}

drop_old() {
    local -a all=()
    # Not under another job's comparison, which opens each of them: after a minute the next build does it.
    if exec 7>>"$1/.lock" && command -v flock >/dev/null; then
        flock -w 60 -E 75 7
        if [ $? -eq 75 ]; then return; fi
    fi
    # By the name alone: with its extension `...Z-01` sorts before `...Z`.
    mapfile -t all < <(find "$1" -maxdepth 1 -name '*.bga-bundle.tar.gz' -printf '%f\n' | sed 's/\.bga-bundle\.tar\.gz$//' | LC_ALL=C sort)
    local drop=$((${#all[@]} - PILOT_KEEP_LAST)) i
    for ((i = 0; i < drop; i++)); do rm -f "$1/${all[$i]}.bga-bundle.tar.gz"; done
    exec 7>&-
}

cmd_report() {
    local bga candidate kept stamp rc=0
    if [ -e "$WORK_ROOT" ] && ! work_is_ours; then return 0; fi
    if [ -e "$STATE_DIR/mixed" ]; then
        say "two jobs built this class in one project directory; no comment, for it could be the other's: set PILOT_JOB"
        return 0
    fi
    if [ ! -s "$STATE_DIR/candidate" ]; then
        say "no capture this build; no comment"
        return 0
    fi
    bga="$(cat "$WORK_DIR/ready")"
    stamp="$(cat "$STATE_DIR/candidate")"
    candidate="$STATE_DIR/$stamp"
    kept="$(class_dir)"
    judge || rc=$?
    # The bundle is the copy that stays. The install does too, for the job may build another class.
    rm -rf "$STATE_DIR"
    return "$rc"
}

# `cmd_report`'s own variables: the candidate against the kept builds, and the comment.
judge() {
    local -a all=()
    mapfile -t all < <(find "$kept" -maxdepth 1 -name '*.bga-bundle.tar.gz' ! -name "$stamp.bga-bundle.tar.gz" | sort)
    if [ "${#all[@]}" -eq 0 ]; then
        not_judged "This is the first kept build of the class $PILOT_BUILD_TYPE/${PILOT_BUILD_VARIANT:-default}: there is no earlier one to judge it by."
        say "first kept build of class $PILOT_BUILD_TYPE/${PILOT_BUILD_VARIANT:-default}; nothing to judge it by yet"
        return 0
    fi

    # `@class`: bga takes the baseline and the band by one rule, so a build that failed is neither.
    local comment="$STATE_DIR/comment.md" errors="$STATE_DIR/compare.err"
    local -a compare=(@class "$candidate/run" --bundles "$kept" --format ci-comment -o "$comment"
        --band-from-class "$PILOT_BAND_WINDOW" --elements-from-class "$PILOT_ELEMENT_WINDOW"
        --fail-on-regression --fail-on-efficiency-regression)
    if [ "$PILOT_CROSS_HOST" = on ]; then compare+=(--allow-cross-host); fi
    if [ "$PILOT_TRACE_OPENS" = on ] && [ -s "$candidate/plane2.json" ]; then
        compare+=(--native-report "$candidate/plane2.json")
    fi

    local rc=0 judged=none
    rm -f "$comment"
    if exec 7>>"$kept/.lock" && command -v flock >/dev/null; then flock -s -w 60 -E 75 7 || rc=$?; fi
    if [ "$rc" -eq 75 ]; then
        echo "another job was deleting old builds of this class for over a minute" >"$errors"
    else
        rc=0 # a disk without locks: compared as it is
        run bga "$bga" compare "${compare[@]}" 2>"$errors" || rc=$?
    fi
    cat "$errors" >&2
    exec 7>&-
    if [ -n "$STOPPED" ]; then return "$STOPPED"; fi
    if [ ! -s "$comment" ]; then
        not_judged "$(printf '~~~text\n%s\n~~~' "$(sed '/^[[:space:]]*$/d; /^Baseline: /d' "$errors" | head -n 20)")" " (exit $rc)" >"$comment"
    elif gate_read 'Wall-clock regression' FAIL && ! gate_read 'Element times' FAIL; then
        judged=band # the elements may have passed: the total is what failed
    elif gate_read 'Element times'; then
        judged=elements
    elif gate_read 'Wall-clock regression'; then
        judged=band
    fi
    printf '%s\t%s\t%s\t%s\t%s\n' "$stamp" "$PILOT_BUILD_TYPE" "${PILOT_BUILD_VARIANT:-default}" "$judged" "$rc" \
        >>"$PILOT_KEEP_DIR/verdicts.tsv"
    local fails=""
    # Where nothing was judged by more than one earlier build, exit 5 is one build against one, a coin toss (UX-899).
    if [ "$PILOT_ENFORCE" = on ] && { [ "$rc" -eq 4 ] || [ "$rc" -eq 5 ]; }; then
        if [ "$judged" != none ]; then
            fails=1
        else
            printf '\nThis does not fail the job: too little history of this class to know what is usual.\n' >>"$comment"
        fi
    fi
    cat "$comment"
    local by
    case "$judged" in
        elements) by="judged by its elements" ;;
        band) by="judged by its total" ;;
        *) by="not judged" ;;
    esac
    if gate_read 'Whole-build efficiency' FAIL; then by="$by; its efficiency failed"; fi
    say "verdict exit $rc ($by); PILOT_ENFORCE=$PILOT_ENFORCE"
    if [ -n "$fails" ]; then return "$rc"; fi
    return 0
}

# gate_read GATE [RESULT]: whether the comment's row of this gate is a verdict; `not applied` and `refused` are none.
gate_read() { grep -qE "^\\| $1 \\| (${2:-pass|FAIL}) \\|" "$comment"; }

# not_judged WHY [EXIT]: what the reviewer reads where no gate judged; a job that only passed would say that all is well.
not_judged() { printf '<!-- bga-ci-comment -->\n\n### Build efficiency\n\n**NOT JUDGED**%s\n\n%s\n' "${2:-}" "$1"; }

main() {
    local sub="${1:-}"
    [ "$#" -gt 0 ] && shift
    check_switches
    name_work
    case "$sub" in
        setup) cmd_setup ;;
        capture)
            [ "${1:-}" = "--" ] && shift
            cmd_capture "$@"
            ;;
        report) cmd_report ;;
        *)
            say "usage: bga-pilot.sh setup | capture [-- CMD ...] | report"
            exit 2
            ;;
    esac
}

main "$@"

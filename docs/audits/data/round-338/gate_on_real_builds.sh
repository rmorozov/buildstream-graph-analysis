#!/usr/bin/env bash
# gate_on_real_builds.sh build OUT          19 real BuildStream builds through the pilot kit, about 8 min
# gate_on_real_builds.sh judge OUT KIT      the kit's `report`, PILOT_ENFORCE=on, on five histories of them
#
# OUT is short (casd puts a socket under it). BST_BIN is the bin directory of BuildStream 2.8.2; bga, bwrap and a static busybox are on PATH; KIT is a bga-pilot.sh.
# A build is slow because its commands hash more, not because a clock was edited (UX-4000, UX-4020).
set -euo pipefail
mode=$1 out=$2
export HOME=$out/home PATH=$BST_BIN:$PATH TMPDIR=$out/tmp PILOT_REVIEW_SAMPLE=100 PILOT_TARGET=all.bst PILOT_PROJECT=$out/proj
mkdir -p "$HOME" "$TMPDIR/bga-pilot" "$out/proj/elements" "$out/proj/files/bin"
here=$(cd "$(dirname "$0")/../../../.." && pwd) work=$TMPDIR/bga-pilot

project() {
    cd "$out/proj"
    cp "$(command -v busybox)" files/bin/
    for tool in sh head sha256sum sleep; do ln -sf busybox "files/bin/$tool"; done
    printf 'name: gate\nmin-version: 2.0\nelement-path: elements\n' >project.conf
    printf 'kind: import\nsources:\n- kind: local\n  path: files\n' >elements/base.bst
    printf 'kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands: [head -c 500000000 /dev/zero | sha256sum]\n' >elements/tools.bst
    for name in lib app; do
        mkdir -p "src/$name"
        printf 'kind: manual\nbuild-depends: [%s]\nsources:\n- kind: local\n  path: src/%s\nconfig:\n  build-commands: [sh build.sh]\n' \
            "$([ "$name" = lib ] && echo 'base.bst, tools.bst' || echo 'base.bst, lib.bst')" "$name" >"elements/$name.bst"
    done
    printf 'kind: stack\ndepends: [tools.bst, lib.bst, app.bst]\n' >elements/all.bst
}

# build NAME MB [fail]: one commit that changes lib and app, whose builds hash MB each; `fail` stops lib after a fifth.
build() {
    local rc=0 name
    for name in lib app; do printf '# %s\nhead -c %s000000 /dev/zero | sha256sum\n' "$1" "$2" >"$out/proj/src/$name/build.sh"; done
    if [ "${3:-}" = fail ]; then printf '# %s\nhead -c %s000000 /dev/zero | sha256sum\nexit 1\n' "$1" $(($2 / 5)) >"$out/proj/src/lib/build.sh"; fi
    PILOT_KEEP_DIR=$out/all "$here/examples/ci/bga-pilot.sh" capture -- bst --no-interactive --on-error quit build all.bst >"$out/$1.log" 2>&1 || rc=$?
    printf '%s\t%s\t%s\n' "$1" "$(basename "$(cat "$work/candidate")")" "$rc" | tee -a "$out/builds.tsv"
    sleep 1
}

if [ "$mode" = build ]; then
    project
    touch "$work/ready"
    rm -f "$out/builds.tsv"
    build cold "$MB"
    for i in 1 2 3 4 5; do build "whole$i" "$MB"; done
    for i in 1 2 3 4 5; do build "failed$i" "$MB" fail; build "whole$((i + 5))" "$MB"; done
    build failed-last "$MB" fail
    build unchanged "$MB"
    build slower $((MB * 3 / 2))
    exit
fi

kit=$3
# judge WHAT CANDIDATE GLOB...: a kept directory with the builds whose names match, and the job's exit code.
judge() {
    local what=$1 candidate=$2 keep rc=0 name stamp kind
    shift 2
    keep=$(mktemp -d "$out/keep.XXXXXX")
    mkdir -p "$keep/review/default"
    while IFS=$'\t' read -r name stamp _; do
        for kind in "$@" "$candidate"; do
            # shellcheck disable=SC2254 # the names are patterns
            case $name in $kind) cp "$out/all/review/default/$stamp.bga-bundle.tar.gz" "$keep/review/default/" ;; esac
        done
        if [ "$name" = "$candidate" ]; then echo "$work/$stamp" >"$work/candidate"; fi
    done <"$out/builds.tsv"
    PILOT_KEEP_DIR=$keep PILOT_ENFORCE=on "$kit" report >"$keep/comment.md" 2>"$keep/err" || rc=$?
    printf '%-40s job exit %s | %s | %s\n' "$what" "$rc" "$(cut -f4,5 "$keep/verdicts.tsv" | tr '\t' ' ')" \
        "$(grep -m1 -E '^\*\*|[Rr]egress' "$keep/comment.md" || echo 'no comment')"
    if [ -n "${SHOW:-}" ]; then cat "$keep/comment.md" "$keep/err"; fi
}
judge 'unchanged, all finished' unchanged 'whole*'
judge 'slower, all finished' slower 'whole*'
judge 'slower, 5 of the last 10 failed' slower 'whole*' 'failed[1-5]'
judge 'unchanged, last one failed' unchanged 'whole*' failed-last
judge 'slower, last one failed' slower 'whole*' failed-last
judge 'slower, and the class began cold' slower cold 'whole[1-9]'

#!/usr/bin/env bash
# shared_machine.sh OUT COMMIT OLDER     the pilot kit as two jobs of one agent, on real BuildStream builds (UX-4120): about 2 min
#
# OUT is short (casd puts a socket under it) and is emptied. The kit's `setup` installs OLDER on the machine first, then COMMIT. BST_BIN is a
# directory with BuildStream 2.8.2's `bst` alone; bwrap and a static busybox are on PATH; KIT is another bga-pilot.sh to run.
set -uo pipefail
out=$1 here=$(cd "$(dirname "$0")/../../../.." && pwd)
kit=${KIT:-$here/examples/ci/bga-pilot.sh}
rm -rf "$out" && mkdir -p "$out/home" "$out/tmp"
export HOME=$out/home TMPDIR=$out/tmp PATH=$BST_BIN:$PATH PILOT_BGA_COMMIT=$2 PILOT_TARGET=all.bst PILOT_KEEP_DIR=$out/kept PILOT_REVIEW_SAMPLE=100

project() {
    mkdir -p "$out/$1/elements" "$out/$1/files/bin"
    cp "$(command -v busybox)" "$out/$1/files/bin/"
    for tool in sh sleep; do ln -sf busybox "$out/$1/files/bin/$tool"; done
    printf 'name: pilot\nmin-version: 2.0\nelement-path: elements\n' >"$out/$1/project.conf"
    printf 'kind: import\nsources:\n- kind: local\n  path: files\n' >"$out/$1/elements/base.bst"
    printf 'kind: stack\ndepends: [one.bst]\n' >"$out/$1/elements/all.bst"
    PILOT_PROJECT=$out/$1 bash "$kit" setup >"$out/$1.setup" 2>&1 || echo "setup of $1 failed"
}
# change JOB SECONDS: a commit whose build takes that long
change() { printf "kind: manual\nbuild-depends: [base.bst]\nvariables: {n: '%s'}\nconfig:\n  build-commands: ['sleep %s # %%{n}']\n" "$RANDOM$RANDOM" "$2" >"$out/$1/elements/one.bst"; }
capture() { PILOT_PROJECT=$out/$1 bash "$kit" capture >"$out/$1.log" 2>&1; }
report() { echo "  $1: $(PILOT_PROJECT=$out/$1 bash "$kit" report 2>/dev/null | grep -o 'wall-clock.*')"; }
review() { change "$1" "$2"; sleep "$3"; capture "$1"; local rc=$?; sleep "$4"; echo "  $1: build of $2 s, exit $rc"; report "$1"; }

installed() { grep -ho '"commit_id": "[0-9a-f]*' "$out"/tmp/bga-pilot*/*/venv/lib/python3*/site-packages/bga-*/direct_url.json | cut -d'"' -f4 | sort | uniq -c; }

PILOT_BGA_COMMIT=$3 project a; echo "a newer commit on a kept machine"; echo " $(installed)"
project a & project b & wait
echo " $(installed)"
echo "one build each, for a baseline"; review a 1 0 0 >/dev/null; review b 1 0 0 >/dev/null
echo "two reviews overlap"; { review a 1 0 9 & review b 6 1 0 & wait; }
echo "two start in one second"
while [ "$(date +%N | cut -c1)" != 0 ]; do sleep 0.02; done
{ review a 2 0 0 & review b 2 0 0 & wait; }
echo "the recording cannot begin"; change a 1; CC=/no/cc capture a; echo "  exit $?, $(tail -n 1 "$out/kept/builds.tsv" | cut -f4)"
cancel() { # SAMPLE [CMD ...]
    change a 40
    PILOT_PROJECT=$out/a PILOT_REVIEW_SAMPLE=$1 setsid bash "$kit" capture "${@:2}" >"$out/cancel.log" 2>&1 </dev/null &
    sleep 6; kill -TERM $!; wait $!; rc=$?
    echo "cancelled, $(tail -n 1 "$out/kept/builds.tsv" | cut -f4)${2:+, $2}: exit $rc, left running: $(pgrep -fc "$out/(tmp|home)")"
}
for sample in 100 0; do cancel "$sample"; cancel "$sample" timeout 3600 bst build all.bst; done
echo "bundles: $(find "$out/kept" -name '*.bga-bundle.tar.gz' -printf '%f\n' | cut -d. -f1 | sort | tr '\n' ' ')"
echo "left in the temporary directory: $(du -sh "$out/tmp/bga-pilot"* | cut -f1), $(find "$out/tmp" -name plane2.json | wc -l) snapshots"

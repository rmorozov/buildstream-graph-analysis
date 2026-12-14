#!/bin/sh
# Re-records makefile.trace, eval.trace and expand.trace: examples/20-forced-width/files/job/Makefile.in run once
# per spelling of -j8 under the shipped hook (64 `burn` jobs each, ITERS=20000, `BST_TRACE_ELEMENT` the element's
# name), with this host's make. Widths under the hook, not gate arms. Usage: capture.sh [OUTDIR]
set -eu
HERE=$(cd "$(dirname "$0")" && pwd)
REPO=$(cd "$HERE/../../.." && pwd)
OUT=${1:-$HERE}
JOB=$REPO/examples/20-forced-width/files/job
WORK=$(mktemp -d)
(cd "$REPO" && python3 -c 'import subprocess, sys
from tools.native_trace import prebuilt
cc, why = prebuilt.compiler()
assert cc, why
subprocess.run(prebuilt.hook_argv(cc, sys.argv[1]), check=True)' "$WORK/hook.so")
cp "$JOB/Makefile.in" "$WORK/Makefile.in"
printf 'MAKEFLAGS += -j8\ninclude Makefile.in\n' > "$WORK/Makefile"
run() {  # run <element> <make arguments...>
    element=$1; shift
    : > "$OUT/${element%.bst}.trace"
    (cd "$WORK" && BST_TRACE_LOG="$OUT/${element%.bst}.trace" BST_TRACE_ELEMENT="$element" BST_TRACE_INVOCATION=fixture \
        LD_PRELOAD="$WORK/hook.so" make ITERS=20000 "$@" > /dev/null)
}
run makefile.bst all
run eval.bst -f Makefile.in --eval=MAKEFLAGS+=-j8 all
run expand.bst -f Makefile.in 'MAKEFLAGS=-j$(N)' N=8 all

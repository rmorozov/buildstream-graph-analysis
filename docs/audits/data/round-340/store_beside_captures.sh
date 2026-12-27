# store_beside_captures.sh OUT : TREE the repository to read, PY a Python 3, V a venv with BuildStream 2.8.2; needs bwrap, unshare and a
# static busybox. Makes its own project in OUT/proj. Each cell holds one capture with round 337's hold.py while two newer ones end.
export HOME=$1/home PATH=$V/bin:$PATH PYTHONPATH=$TREE; HOLD=$(realpath "$(dirname "$0")")/../round-337/hold.py
mkdir -p "$1/home" "$1/proj/elements" "$1/proj/files/bin"; cd "$1/proj" || exit 1
cp "$(command -v busybox)" files/bin/; ln -sf busybox files/bin/sh; ln -sf busybox files/bin/sleep
printf 'name: r340\nmin-version: 2.0\nelement-path: elements\n' > project.conf
printf 'kind: import\nsources:\n- kind: local\n  path: files\n' > elements/base.bst
for n in 1 2 3; do printf 'kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands: [sleep %s]\n' $n > elements/e$n.bst; done
printf 'kind: manual\nbuild-depends: [base.bst]\nconfig:\n  build-commands: [sleep 12]\n' > elements/elong.bst
bga() { $PY -m bga.cli "$@"; }
build() { date +%s%N > files/note; $PY "$HOLD" "$1" -- --no-progress -- bst --no-colors build e$2.bst; }
cell() { # NAME POINT PRUNE...
  echo "== $1"; point=$2; shift 2; rm -rf .bga; build none 3 > ../0.log 2>&1; sleep 1
  build $point 1 > ../A.log 2>&1 & sub=$!
  for i in $(seq 200); do sleep .2; pid=$(pgrep -P $sub); [ "$(ps -o stat= -p "${pid:-0}" | cut -c1)" = T ] && break; done
  a=$(ls .bga/runs | tail -1); before=$(ls .bga/runs | head -1)
  bga snapshot --list | grep "$a" | cut -c1-140
  build none 2 > ../B.log 2>&1; sleep 1; build none 3 > ../C.log 2>&1
  "$@"; kill -CONT "$pid"; wait $sub; code=$?
  echo "exit $code; kept: capture $([ -d .bga/runs/$a/run ] && echo yes || echo no), its baseline $([ -d .bga/runs/$before ] && echo yes || echo no), marker $(ls .bga/runs/*/capture.pid 2>/dev/null | wc -l)"
  grep -hE '^(\$ bga compare|Comparing against|No comparison|Error)|baseline directory|^This snapshot|the baseline when' ../A.log | cut -c1-200; }
prune() { bga snapshot prune --keep 2; }
elsewhere() { unshare --pid --fork --mount-proc $PY -m bga.cli snapshot prune --keep 2; }
by_hand() { rm -rf ".bga/runs/$before"; }
cell "held before its analysis" before:analyze prune
cell "held in its extraction" after:graph.json prune
cell "held before its analysis, prune in another container" before:analyze elsewhere
cell "held before its analysis, the baseline removed by hand" before:analyze by_hand
echo "== an older build ends while this one is held"; rm -rf .bga; build none 3 > ../0.log 2>&1; sleep 1
build none long > ../Y.log 2>&1 & older=$!; sleep 4; build before:analyze 1 > ../A.log 2>&1 & sub=$!; wait $older; sleep 1
build none 2 > ../B.log 2>&1; sleep 1; build none 3 > ../C.log 2>&1
bga snapshot prune --keep 2; kill -CONT "$(pgrep -P $sub)"; wait $sub; echo "exit $?; left: $(ls .bga/runs | tr '\n' ' ')"
grep -hE '^(\$ bga compare|Comparing against|No comparison|Error)|the baseline when' ../A.log | cut -c1-200

# prune_race.sh : `prune --keep 2` while an older capture is held; the environment of race.sh
export HOME=$PWD/home PATH=$V/bin:$PATH; cd proj; rm -rf .bga
build() { echo "$2" > files/note; $PY ../hold.py $1 -- --no-progress -- bst --no-colors --option secs 1 build e$3.bst; }
one() { # HOLD
build none x$1$RANDOM 3 > ../0.log 2>&1; sleep 1; build $1 y$RANDOM 1 > ../A.log 2>&1 & sub=$!
for i in $(seq 200); do sleep .2; pid=$(pgrep -f "hold.py $1" | head -1); [ -n "$pid" ] && [ "$(ps -o stat= -p $pid | cut -c1)" = T ] && break; done
echo "== A held at $1: $(ls .bga/runs/ | tail -1), capture.pid $(ls .bga/runs/*/capture.pid 2>/dev/null | wc -l)"
build none z$RANDOM 2 > ../B.log 2>&1; build none w$RANDOM 3 > ../C.log 2>&1
bga snapshot prune --keep 2; kill -CONT $pid; wait $sub; echo "A exit $?"; tail -12 ../A.log | cut -c1-260; ls .bga/runs; }
one before:analyze; rm -rf .bga; one after:graph.json

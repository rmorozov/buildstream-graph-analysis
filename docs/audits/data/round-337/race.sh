# race.sh POINT : TREE the repository, PY a Python with bga, V a venv with BuildStream; run beside proj/ (three elements, e1 to e3) and hold.py
export HOME=$PWD/home PATH=$V/bin:$PATH; mkdir -p $HOME; cd proj
build() { echo "$2" > files/note; $PY ../hold.py $1 -- --no-progress -- bst --no-colors --option secs 1 build e$3.bst; }
rm -rf .bga; build none base-$1 3 > ../0.log 2>&1; echo "first: exit $?"
sleep 1; build "$1" a-$1 1 > ../A.log 2>&1 & 
sub=$!
for i in $(seq 200); do sleep .2; pid=$(pgrep -f "hold.py $1" | head -1); [ -n "$pid" ] && [ "$(ps -o stat= -p $pid | cut -c1)" = T ] && break; done
a=$(ls .bga/runs | tail -1); echo "A held at $1: $a: $(cd .bga/runs/$a; ls . run | tr '\n' ' ')"
build none b-$1 2 > ../B.log 2>&1; echo "B exit $?: $(grep -hE '^\$ bga compare|Comparing against|No comparison|^Error|^Verdict|Traceback' ../B.log | cut -c1-170 | tr '\n' '|')"
bga snapshot --list | cut -c1-140; bga snapshot --aggregate | sed -n 2,6p; bga analyze @last >/dev/null 2>../an.log; echo "analyze @last exit $?"; bga compare @prev @last 2>&1 | grep -E '^Error|^Verdict' | cut -c1-200
bga snapshot prune --keep 0 --dry-run | cut -c1-150
kill -CONT $pid; wait $sub; echo "A exit $?: $(grep -hE '^\$ bga compare|Comparing against|No comparison|^Error|^Verdict' ../A.log | cut -c1-170| tr '\n' '|')"
bga snapshot --list | cut -c1-140

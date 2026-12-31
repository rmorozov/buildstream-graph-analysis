#!/bin/bash
# UX-4600 to UX-4602: the six mutations, each in a worktree of HEAD, and what its test says.
set -eu
top=$(git rev-parse --show-toplevel)
tree=$(mktemp -d)
git -C "$top" worktree add -q --detach "$tree" HEAD
trap 'git -C "$top" worktree remove --force "$tree"' EXIT
cd "$tree"
walk=tests/unit/test_every_open_lands_in_the_window_its_memory_installed.py
relay=tests/unit/test_a_make_that_mints_its_own_pool_is_fed_from_ours.py
page=tests/unit/test_the_browser_is_the_library.py
try() { # NAME FILE OLD NEW TEST [-k EXPR]
    echo "== $1"
    python3 - "$2" "$3" "$4" <<'P'
import pathlib, sys
path, old, new = pathlib.Path(sys.argv[1]), sys.argv[2], sys.argv[3]
text = path.read_text()
assert old in text, f"{path} has no {old!r}"
path.write_text(text.replace(old, new))
P
    shift 4
    PYTHONPATH=$tree python3 -m pytest -q -p no:cacheprovider -n4 "$@" 2>&1 | grep -E '^E +(seed|Fail|Assert)|(passed|failed).* in ' | cut -c1-200 || true
    git checkout -q .
}
try "the walk on the disk" "$walk" 'dir="/dev/shm") as held' 'dir="/tmp") as held' "$walk" -k off_the_disk
install='static void install_window(struct window **where, struct window *expected) {'
end='        munmap(fresh, sizeof(*fresh));
    }
'
for ms in 1000 150; do
    python3 - "$end" <<'P'
import pathlib, sys
path = pathlib.Path("tools/native_trace/hook.c")
text = path.read_text()
assert text.count(sys.argv[1]) == 1
path.write_text(text.replace(sys.argv[1], sys.argv[1] + "    __atomic_store_n(&g_flying, 0, __ATOMIC_RELEASE);\n"))
P
    try "an install waits up to $ms ms for one in flight" tools/native_trace/hook.c "$install" "static int g_flying;
$install
    for (int i = 0; __atomic_load_n(&g_flying, __ATOMIC_ACQUIRE) && i < $ms; i++) {
        struct timespec q = {0, 1000000};
        syscall(SYS_nanosleep, &q, NULL);
    }
    __atomic_store_n(&g_flying, 1, __ATOMIC_RELEASE);" "$walk"
done
answer="    if (poll(&p, 1, 0) != 1 || r_read(done[0], &said, 1) != 1 || said != 'r')"
for ms in 200 120; do
    try "the gate waits $ms ms past its deadline" tools/jobserver/client/jsgate.c "$answer" "    if (ms_since(&t0) >= ANSWER_MS)
        poll(NULL, 0, $ms);
$answer" "$relay" -k "not_answer_r and (held or late) and 4.4.1"
done
try "content-visibility gone" bga/viewer/style.css 'content-visibility: auto' 'content-visibility: visible' "$page" -k layout_cost

"""UX-3292: a pair nobody was seen to read is no candidate where a process of the element was killed before it said what it read.

The real hook under a killed shell, a threaded `_exit` and an exec, then hand-written logs.
"""

import os
import shutil
import signal
import subprocess

import pytest

from tests.unit.test_a_consumer_says_what_it_read_of_a_dependency import HEADER, _block, _ran, _spine, _start
from tools import bst_native_build_tracer as tracer
from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
LIB = "/usr/lib/libbar.so"
LEFT = " stdio=1 left=1"  # `_start` says start=1
#: Reads argv[1], then: "exit" leaves by `_exit` with a thread behind it, "exec" becomes argv[3], "fork" has a child read and
#: leave by `_exit`, and any but "exit" dies.
PROGRAM = r"""
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <string.h>
#include <sys/wait.h>
#include <unistd.h>
static void *idle(void *at) { return at; }
int main(int argc, char **argv) {
    pthread_t one;
    int fd = open(argv[1], O_RDONLY);
    if (strcmp(argv[2], "exit") == 0) { pthread_create(&one, 0, idle, 0); pthread_join(one, 0); _exit(fd < 0); }
    if (strcmp(argv[2], "exec") == 0) execl(argv[3], argv[3], (char *)0);
    if (strcmp(argv[2], "fork") == 0 && fork() == 0) { open("/etc/group", O_RDONLY); _exit(0); }
    wait(0);
    raise(SIGKILL);
}
"""


def _pair(log, dep="bar.bst"):
    """The one list the unread dependency stands in, and why."""
    opens = tracer.parse_open_lines(log.splitlines(keepends=True))
    staged = {"foo.bst": {"/usr/include/foo.h", "/usr/lib/libfoo.so"}, "bar.bst": {LIB, "/usr/include/bar.h"}}
    verdict = tracer.compute_declared_vs_used(opens, {"app.bst": sorted(staged)}, staged)
    found = [
        (name, row.get("reason"))
        for name in ("unused_candidates", "used", "skipped")
        for row in verdict[name]
        if row["dependency"] == dep
    ]
    (one,) = found
    return one


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if CC is None:
        pytest.skip("no C compiler on PATH")
    top = tmp_path_factory.mktemp("built")
    (top / "p.c").write_text(PROGRAM)
    (top / "still.c").write_text("int main(void) { return 0; }\n")
    subprocess.run([CC, "-pthread", "-o", top / "p", top / "p.c"], check=True)
    subprocess.run([CC, "-static", "-o", top / "still", top / "still.c"], check=True)
    cc, reason = prebuilt.compiler()
    assert cc, reason
    subprocess.run(prebuilt.hook_argv(cc, str(top / "hook.so")), check=True, capture_output=True)
    return top


@pytest.mark.parametrize(
    ("how", "status", "where"),
    [
        (("exit",), 0, "unused_candidates"),
        (("kill",), -signal.SIGKILL, "skipped"),
        (("fork",), -signal.SIGKILL, "skipped"),
        (("exec", "{top}/still"), 0, "skipped"),
        (("exec", "/nowhere"), -signal.SIGKILL, "skipped"),
    ],
    ids=[
        "a-threaded-exit",
        "a-kill",
        "a-fork-childs-exit-then-a-kill",
        "a-static-program-after-it",
        "a-failed-exec-then-a-kill",
    ],
)
def test_the_hook_says_who_left(built, tmp_path, how, status, where):
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=str(built / "hook.so"), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="app.bst")
    env.update(BST_TRACE_INVOCATION="1", BST_TRACE_OPENS="1")
    argv = [str(built / "p"), "/etc/passwd", *(word.format(top=built) for word in how)]
    assert subprocess.run(argv, env=env, check=False).returncode == status
    assert _pair(HEADER + log.read_text())[0] == where
    assert (" left=" in log.read_text()) == (how == ("exit",))


@pytest.mark.parametrize(
    ("log", "lost"),
    [
        (_start(4, "sh c"), 1),
        (_start(4, "sh c") + _block(4, "/x/a"), 1),
        (_start(4, "sh c").replace("start=1", "start=7") + _block(4, "/x/a", stdio=LEFT), 1),
        (_start(4, "sh c").replace("start=1", "start=7") + _start(4, "lld") + _block(4, "/x", stdio=LEFT), 1),
        (_start(4, "sh c") + _start(5, "sh c", inv="2"), 2),
        (_spine("END", 9, "sh c", "exit=signal:9 "), 1),
        (_spine("END", 9, "sh c", "exit=signal:9 ") + _block(9, "/x/a"), 1),
        (_start(4, "sh c").replace("start=1 ", "") + _block(4, "/x/a"), 1),
    ],
    ids=["killed", "after-a-full-window", "its-pid-in-a-fork-child", "its-pid-again", "two", "a-fork-child-under-the-spine", "its-window-by-a-child-of-it", "a-start-that-names-no-start"],
)  # fmt: skip
def test_a_process_that_never_said_it_left_withholds_the_pair(log, lost):
    where, reason = _pair(HEADER + log)
    assert where == "skipped"
    assert reason.startswith(f"{lost} process{'es' if lost > 1 else ''} of app.bst ended without saying what")


def test_a_pair_that_was_read_stands():
    assert _pair(HEADER + _start(4, "sh c"), dep="foo.bst")[0] == "used"


@pytest.mark.parametrize(
    "log",
    [
        _start(4, "ld.lld a.o") + _block(4, "/x/lld", stdio=LEFT),
        _ran(4, "true", "/x/true"),
        _start(4, "sh c", element="other.bst"),
    ],
    ids=["a-threaded-linker", "an-end", "another-elements"],
)
def test_one_that_said_so_leaves_the_candidate_and_the_mark(log):
    assert _pair(HEADER + log)[0] == "unused_candidates"
    opens = tracer.parse_open_lines((HEADER + log).splitlines(keepends=True))
    assert opens["app.bst"]["unended"] == 0

"""UX-3002: a program under `ulimit -f` keeps its exit and its own SIGXFSZ, whatever the hook's log or table weigh."""

import os
import pathlib
import resource
import shutil
import signal
import subprocess

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

LIMIT = 100_000

#: What a program does about the signal itself, then an open and a failed exec: a write of the hook's in mid-run.
ACTOR = r"""
#include <errno.h>
#include <fcntl.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <unistd.h>

static volatile sig_atomic_t got;
static void take(int sig) { got += sig == SIGXFSZ; }

static void looks(int sig) { /* the mask a handler would leave or exec with */
    sigset_t mask;
    sigprocmask(SIG_BLOCK, NULL, &mask);
    _exit(sigismember(&mask, SIGXFSZ) ? 9 : sig == SIGUSR1 ? 0 : 8);
}

int main(int argc, char **argv) {
    sigset_t only, mask;
    signal(SIGUSR1, looks);
    if (!strcmp(argv[1], "nudged")) setenv("NUDGE", "1", 1);
    sigemptyset(&only);
    sigaddset(&only, SIGXFSZ);
    int own = open(argv[2], O_WRONLY | O_CREAT, 0600);
    lseek(own, 100000, SEEK_SET);
    if (!strcmp(argv[1], "handles")) {
        signal(SIGXFSZ, take);
    } else if (!strcmp(argv[1], "pending")) { /* blocked, and its own write already past the limit */
        sigprocmask(SIG_BLOCK, &only, NULL);
        if (write(own, "x", 1) != -1 || errno != EFBIG) return 3;
    } else if (!strcmp(argv[1], "blocks")) {
        sigprocmask(SIG_BLOCK, &only, NULL);
    }
    close(open(argv[0], O_RDONLY));
    execl("/no/such", "such", NULL);
    sigprocmask(SIG_BLOCK, NULL, &mask);
    int blocked = sigismember(&mask, SIGXFSZ);
    sigpending(&mask);
    printf("got=%d blocked=%d pending=%d\n", (int)got, blocked, sigismember(&mask, SIGXFSZ));
    fflush(stdout);
    if (!strcmp(argv[1], "dies")) (void)!write(own, "x", 1);
    if (!strcmp(argv[1], "handles")) return write(own, "x", 1) == -1 && got == 1 ? 0 : 4;
    return argc < 3;
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("limit")
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", where / "hook.so", HOOK, "-ldl"], check=True)
    (where / "actor.c").write_text(ACTOR)
    subprocess.run([CC, "-O2", "-o", where / "actor", where / "actor.c"], check=True)
    return where


def run(built, at, *argv, size=2 * LIMIT, limited=True):
    log = at / "log"
    log.write_bytes(b"\n" * size)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(built / "hook.so"), "BST_TRACE_LOG": str(log), "BST_TRACE_OPENS": "1"}
    env |= {"BST_TRACE_OPENS_SEEN": str(at / "table"), "BST_TRACE_OPENS_REFUSED": str(at / "refused")}

    def limit():
        resource.setrlimit(resource.RLIMIT_FSIZE, (LIMIT, LIMIT))
        signal.signal(signal.SIGXFSZ, signal.SIG_DFL)  # Python ignores it, and an ignored signal ends nobody

    done = subprocess.run(argv, env=env, capture_output=True, text=True, preexec_fn=limit if limited else None)
    return done, log


def test_a_log_past_the_limit_ends_no_step_and_the_refusal_is_said(built, tmp_path):
    (tmp_path / "dep1").write_text("x")
    done, log = run(built, tmp_path, "cat", str(tmp_path / "dep1"))  # its table is past the limit too
    assert (done.returncode, done.stdout) == (0, "x"), done
    assert log.stat().st_size == 2 * LIMIT and (tmp_path / "refused").exists()


def test_a_shell_that_sets_its_own_limit_leaves_as_it_would(built, tmp_path):
    done, _ = run(built, tmp_path, "sh", "-c", "ulimit -f 1; echo done; exit 5", limited=False)
    assert (done.returncode, done.stdout) == (5, "done\n"), done


@pytest.mark.parametrize(
    "how, said, status",
    [
        ("dies", "got=0 blocked=0 pending=0", -signal.SIGXFSZ),
        ("handles", "got=0 blocked=0 pending=0", 0),
        ("blocks", "got=0 blocked=1 pending=0", 0),
        ("pending", "got=0 blocked=1 pending=1", 0),
    ],
)
def test_the_programs_own_signal_is_the_programs(built, tmp_path, how, said, status):
    done, _ = run(built, tmp_path, str(built / "actor"), how, str(tmp_path / "own"))
    assert (done.returncode, done.stdout.strip()) == (status, said), done


def test_a_log_under_the_limit_is_written(built, tmp_path):
    (tmp_path / "dep1").write_text("x")
    _, log = run(built, tmp_path, "cat", str(tmp_path / "dep1"), size=0)
    assert all(word in log.read_text() for word in ("START ", "END ", "OPENS ", str(tmp_path / "dep1")))


def test_no_handler_runs_with_the_hooks_mask(built, tmp_path):
    """One that lands beside the write and longjmps or execs would keep SIGXFSZ blocked for good."""
    source = HOOK.read_text().replace(
        "    long written = syscall(SYS_writev",
        '    if (getenv("NUDGE") && g_end_taken == 0 && n > 1) raise(SIGUSR1);\n    long written = syscall(SYS_writev',
        1,
    )
    source = source.replace("static pid_t g_pid = 0;", "static pid_t g_pid = 0;\nstatic int g_end_taken;", 1)
    assert "NUDGE" in source
    (tmp_path / "hook.c").write_text(source)
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", tmp_path / "hook.so", tmp_path / "hook.c", "-ldl"], check=True)
    done, _ = run(tmp_path, tmp_path, str(built / "actor"), "nudged", str(tmp_path / "own"))
    assert done.returncode == 0, done

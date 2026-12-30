"""UX-3003: every path threads open at once is in the log, across a full window and an exit, and nobody waits for it.

The real hook, built with its own window and with a small one; a path counts once its `open` has returned.
"""

import mmap
import os
import pathlib
import re
import shutil
import struct
import subprocess
import sys

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from tools.bst_native_build_tracer import read_opens
from tools.native_trace import prebuilt

HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
pytestmark = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

ACTOR = r"""
#define _GNU_SOURCE
#include <fcntl.h>
#include <pthread.h>
#include <signal.h>
#include <stdatomic.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/mman.h>
#include <sys/wait.h>
#include <unistd.h>

static _Atomic long *done; /* per thread: opens that have returned */
static int files;
static pthread_barrier_t start;

static void *opens(void *arg) {
    long me = (long)arg;
    char path[64];
    pthread_barrier_wait(&start);
    for (int i = 0; i < files; i++) {
        snprintf(path, sizeof(path), "/no/t%ld/f%d", me, i);
        open(path, O_RDONLY);
        atomic_store(&done[me], i + 1);
    }
    return NULL;
}

static void opens_then_leaves(int sig) {
    _exit(open("/no/handler", O_RDONLY) >= 0 || sig != SIGUSR1);
}

static char wide[65536];
static size_t frame;
static void measures(int sig) {
    char here;
    frame = (size_t)(wide + sizeof(wide) - &here) + (size_t)(sig != SIGUSR1);
}

static size_t frame_size(void) { /* what the kernel itself takes of a signal stack: AT_MINSIGSTKSZ may be thrice that */
    stack_t on = {.ss_sp = wide, .ss_size = sizeof(wide)};
    struct sigaction act = {.sa_handler = measures, .sa_flags = SA_ONSTACK};
    sigaltstack(&on, NULL);
    sigaction(SIGUSR1, &act, NULL);
    raise(SIGUSR1);
    return frame;
}

static void opens_relative(int sig) {
    for (int i = 0; i < 40; i++) open("no/../relative", O_RDONLY); /* more than the pages it may keep */
    (void)sig;
}

static void *sleeps(void *arg) {
    pause();
    return arg;
}

static void leaves_at_once(int sig) { _exit(sig == SIGUSR1 ? 0 : 1); }

static void *relative(void *arg) {
    char path[64];
    pthread_barrier_wait(&start);
    for (int i = 0; i < files; i++) {
        snprintf(path, sizeof(path), "no/../t%ld/f%d", (long)arg, i);
        open(path, O_RDONLY);
        if (i % 2 == 0) open(path, O_RDONLY);
    }
    return NULL;
}

static void *fails(void *arg) { /* its exec fails while another thread's is about to succeed */
    usleep(100000);
    execl("/no/such", "such", NULL);
    open("/no/after-a-failed-exec", O_RDONLY);
    return arg;
}

static void *first(void *arg) {
    open("/no/pause-here", O_RDONLY);
    return arg;
}

static void *second(void *arg) {
    usleep(400000);
    open("/no/pause-here", O_RDONLY);
    return arg;
}

static pthread_barrier_t cancelled;

static void *leaves(void *arg) { /* bare, none of the three ends a thread */
    open("/no/before-the-cancel", O_RDONLY);
    pthread_barrier_wait(&cancelled);
    pthread_barrier_wait(&cancelled);
    if (!strcmp(arg, "exit")) exit(7);
    if (!strcmp(arg, "exec")) execl("/bin/sh", "sh", "-c", "exit 7", NULL);
    _exit(7);
}

static void *one_open(void *arg) {
    char path[64];
    snprintf(path, sizeof(path), "/no/c%ld", (long)arg);
    pthread_cancel(pthread_self());
    open(path, O_RDONLY);
    return arg;
}

int main(int argc, char **argv) {
    if (!strcmp(argv[1], "cancelled-leave")) {
        pthread_t one;
        pthread_barrier_init(&cancelled, NULL, 2);
        pthread_create(&one, NULL, leaves, argv[2]);
        pthread_barrier_wait(&cancelled);
        pthread_cancel(one);
        pthread_barrier_wait(&cancelled);
        pthread_join(one, NULL);
        return 1;
    }
    if (!strcmp(argv[1], "cancelled-opens")) { /* one of these finds the window full */
        for (long i = 0; i < 200; i++) {
            pthread_t one;
            pthread_create(&one, NULL, one_open, (void *)i);
            pthread_join(one, NULL);
        }
        for (int i = 0; i < 300; i++) open("/no/again", O_RDONLY);
        return 0;
    }
    if (!strncmp(argv[1], "small-stack", 11)) { /* 8 KiB, or argv[2] past the kernel's own frame; a page nobody may touch below it */
        size_t size = argc > 2 ? frame_size() + (size_t)atoi(argv[2]) : 8192;
        close(open("/dev/null", O_RDONLY)); /* the first open resolves its symbol */
        long page = sysconf(_SC_PAGESIZE);
        char *low = mmap(NULL, 9 * page, PROT_NONE, MAP_PRIVATE | MAP_ANONYMOUS, -1, 0);
        mprotect(low + page, 8 * page, PROT_READ | PROT_WRITE);
        stack_t small = {.ss_sp = low + page, .ss_size = size};
        struct sigaction act = {.sa_handler = opens_then_leaves, .sa_flags = SA_ONSTACK};
        if (!strcmp(argv[1], "small-stack-relative")) act.sa_handler = opens_relative;
        if (!strncmp(argv[1], "small-stack-leave", 17)) act.sa_handler = leaves_at_once;
        pthread_t beside;
        if (!strcmp(argv[1], "small-stack-leave-beside")) pthread_create(&beside, NULL, sleeps, NULL);
        if (sigaltstack(&small, NULL)) return 3;
        sigaction(SIGUSR1, &act, NULL);
        raise(SIGUSR1);
        return 0;
    }
    if (!strcmp(argv[1], "relative")) {
        pthread_t at[64];
        int threads = atoi(argv[2]);
        files = atoi(argv[3]);
        pthread_barrier_init(&start, NULL, (unsigned)threads);
        for (long i = 0; i < threads; i++) pthread_create(&at[i], NULL, relative, (void *)i);
        for (int i = 0; i < threads; i++) pthread_join(at[i], NULL);
        return 0;
    }
    if (!strcmp(argv[1], "two-leave") || !strcmp(argv[1], "same-path")) {
        pthread_t one, two;
        int twice = !strcmp(argv[1], "same-path");
        pthread_create(&one, NULL, twice ? first : fails, NULL);
        if (twice) {
            pthread_create(&two, NULL, second, NULL);
            usleep(100000);
        }
        execl("/bin/true", "true", NULL);
    }
    int threads = atoi(argv[2]);
    files = atoi(argv[3]);
    done = mmap(NULL, 4096, PROT_READ | PROT_WRITE, MAP_SHARED, open(argv[4], O_RDWR), 0);
    pthread_t at[64];
    pthread_barrier_init(&start, NULL, (unsigned)threads + 1);
    for (long i = 0; i < threads; i++) pthread_create(&at[i], NULL, opens, (void *)i);
    pthread_barrier_wait(&start);
    if (strcmp(argv[1], "join")) {
        while (atomic_load(&done[0]) < files / 8) usleep(50);
        if (!strcmp(argv[1], "exec")) execl("/bin/true", "true", NULL);
        if (!strcmp(argv[1], "failed-exec")) execl("/no/such", "such", NULL);
        if (!strcmp(argv[1], "_exit")) _exit(0);
        if (!strcmp(argv[1], "exit")) exit(0);
    }
    for (int i = 0; i < threads; i++) pthread_join(at[i], NULL);
    return argc < 5;
}
"""


BUILDS = {"whole": [], "small": ["-DOPEN_ARENA_BYTES=4096"], "few": ["-DOPEN_SLOTS=64"], "page": ["-DPATH_PAGES=1"]}


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    where = tmp_path_factory.mktemp("threads")
    for name, defines in BUILDS.items():
        subprocess.run([CC, "-shared", "-fPIC", "-O2", *defines, "-o", where / f"{name}.so", HOOK, "-ldl"], check=True)
    (where / "actor.c").write_text(ACTOR)
    subprocess.run([CC, "-O2", "-pthread", "-Wl,-z,now", "-o", where / "actor", where / "actor.c"], check=True)
    return where


def log_of(built, at, hook, *argv, preload="", opens="1", status=0, table=True):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": f"{built / hook}.so{preload}", "BST_TRACE_LOG": str(at / "log"), "BST_TRACE_OPENS": opens}
    env |= {
        "BST_TRACE_ELEMENT": "e.bst",
        "BST_TRACE_INVOCATION": "7",
        "BST_TRACE_OPENS_SEEN": str(at / "table") if table else "",
    }
    done = subprocess.run([str(arg) for arg in argv], env=env, timeout=60)
    assert done.returncode == status, done.returncode
    return (at / "log").read_text()


def run(built, at, how, threads, files, hook, table=True):
    """The paths whose open returned, what the reader takes from the log, and the log's own lines."""
    count, log = at / "count", at / "log"
    count.write_bytes(bytes(4096))
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    env |= {"LD_PRELOAD": str(built / f"{hook}.so"), "BST_TRACE_LOG": str(log), "BST_TRACE_OPENS": "1"}
    env |= {"BST_TRACE_ELEMENT": "e.bst", "BST_TRACE_INVOCATION": "7"}
    if table:
        env["BST_TRACE_OPENS_SEEN"] = str(at / "table")
    done = subprocess.run([str(built / "actor"), how, str(threads), str(files), str(count)], env=env, timeout=60)
    assert done.returncode == 0
    with open(count, "rb") as handle, mmap.mmap(handle.fileno(), 0, prot=mmap.PROT_READ) as shared:
        each = struct.unpack(f"{threads}q", shared[: 8 * threads])
    with open(log, encoding="utf-8") as handle:
        entry = read_opens(handle).finish()["e.bst"]
    assert entry["dropped"] == 0
    if (
        how == "join"
    ):  # the kernel ends a dying thread's long write early: said as a cut, the paths in the leaver's copy
        assert entry["cut"] == 0, "a block was torn"
    return {f"/no/t{t}/f{i}" for t in range(threads) for i in range(each[t])}, set(entry["paths"]), log


@pytest.mark.parametrize("table", [True, False], ids=["table", "no table"])
@pytest.mark.parametrize(
    "threads, files, hook", [(4, 1000, "whole"), (8, 40, "whole"), (4, 400, "small"), (4, 400, "few")]
)
def test_every_path_is_in_the_log(built, tmp_path, threads, files, hook, table):
    for attempt in range(5):
        at = tmp_path / str(attempt)
        at.mkdir()
        opened, logged, _ = run(built, at, "join", threads, files, hook, table)
        assert len(opened) == threads * files
        assert opened <= logged, f"{len(opened - logged)} of {len(opened)} gone"
        assert {path for path in logged if path.startswith("/no/")} <= opened, "a path nobody opened"


@pytest.mark.parametrize("hook", ["whole", "small"])
@pytest.mark.parametrize("how", ["exec", "failed-exec", "_exit", "exit"])
def test_a_path_opened_while_the_process_leaves_is_in_the_log(built, tmp_path, how, hook):
    for attempt in range(8):
        at = tmp_path / str(attempt)
        at.mkdir()
        opened, logged, _ = run(built, at, how, 4, 4000, hook)
        assert opened <= logged, f"{len(opened - logged)} of {len(opened)} gone"


def test_a_window_somebody_never_gave_back_holds_nobody_and_loses_nothing(built, tmp_path, monkeypatch):
    """The holder is a vfork child killed there: every later open writes its own line, and the leaver its copy."""
    source = tmp_path / "held.c"
    held = 'g_first.pidns = my_pidns();\n    if (getenv("HELD")) g_first.busy = 1;'
    source.write_text(HOOK.read_text().replace("g_first.pidns = my_pidns();", held, 1))
    assert "HELD" in source.read_text()
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", tmp_path / "held.so", source, "-ldl"], check=True)
    shutil.copy(built / "actor", tmp_path / "actor")
    monkeypatch.setenv("HELD", "1")
    opened, logged, log = run(tmp_path, tmp_path, "join", 2, 50, "held")
    assert opened <= logged
    lines = log.read_text().splitlines()
    assert sum(line.startswith("OPENS ") for line in lines) >= 100
    run(tmp_path, tmp_path, "join", 2, 50, "held")
    assert log.read_text().splitlines().count("/no/t0/f0") == 1, "a line of its own is in the sandbox's table too"


def test_one_threads_opens_are_one_block(built, tmp_path):
    """The path alone in its block is for a lost race: it costs three calls."""
    _, _, log = run(built, tmp_path, "join", 1, 1000, "whole")
    assert sum(line.startswith("OPENS ") for line in log.read_text().splitlines()) == 1


#: Where a thread stops for a moment: before its line is in the window, after it, and before an exec that succeeds.
PAUSES = {
    "kept = !has_left(w) && keep_line(": 'kept = !has_left(w) && PAUSE("pause-here", 200000) && keep_line(',
    "    if (!kept || has_left(w)) {": '    if (kept) PAUSE("pause-here", 900000);\n    if (!kept || has_left(w)) {',
    "exec_returned(g_real_execv(path, argv))": 'PAUSE("/true", 700000) ? exec_returned(g_real_execv(path, argv)) : 0',
}


@pytest.fixture(scope="module")
def paused(built):
    source = HOOK.read_text().replace(
        "static pid_t g_pid = 0;",
        "static pid_t g_pid = 0;\n#define PAUSE(at, us) (strstr(path, at) == NULL || usleep(us) == 0)",
        1,
    )
    for plain, stopping in PAUSES.items():
        assert plain in source, plain
        source = source.replace(plain, stopping, 1)
    (built / "paused.c").write_text(source)
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", built / "paused.so", built / "paused.c", "-ldl"], check=True)
    return built


@pytest.mark.parametrize("how, path", [("two-leave", "/no/after-a-failed-exec"), ("same-path", "/no/pause-here")])
def test_a_path_opened_past_the_leaving_write_is_in_the_log(paused, tmp_path, how, path):
    """One thread's failed exec does not call back another's; a path in the window is in the log only if the write saw it."""
    assert path in log_of(paused, tmp_path, "paused", paused / "actor", how).splitlines()


def test_an_open_counted_after_the_hooks_own_end_is_said(built, tmp_path):
    late = '#include <fcntl.h>\n__attribute__((destructor)) static void late(void) {\n'
    late += '    open("/no/late", O_RDONLY);\n    openat(-1, "late", O_RDONLY);\n}\n'
    (tmp_path / "late.c").write_text(late)
    subprocess.run([CC, "-shared", "-fPIC", "-o", tmp_path / "late.so", tmp_path / "late.c"], check=True)
    log = log_of(built, tmp_path, "whole", "true", preload=f":{tmp_path / 'late.so'}")
    assert log.index("\nEND ") < log.index("\n/no/late\n"), "the library's destructor ran before the hook's"
    assert re.search(r"^OPENS .* dirfd=1 ", log, re.M), log


@pytest.mark.parametrize("opens", ["1", ""], ids=["opens on", "opens off"])
def test_a_handler_that_opens_a_file_on_a_small_stack_lives(built, tmp_path, opens):
    """UX-3008: `open` needs no buffer of its own on the program's stack."""
    log = log_of(built, tmp_path, "whole", built / "actor", "small-stack", opens=opens)
    assert ("/no/handler" in log.splitlines()) == bool(opens)


@pytest.mark.parametrize("opens", ["1", ""], ids=["opens on", "opens off"])
@pytest.mark.parametrize("how", ["_exit", "exec", "exit"])
def test_a_thread_leaves_with_a_cancel_pending(built, tmp_path, how, opens):
    """The hook adds no place where a cancel takes effect: the process keeps its status and its path."""
    log = log_of(built, tmp_path, "whole", built / "actor", "cancelled-leave", how, opens=opens, status=7)
    assert ("/no/before-the-cancel" in log.splitlines()) == bool(opens)


def test_a_cancelled_thread_gives_the_window_back(built, tmp_path):
    lines = log_of(built, tmp_path, "few", built / "actor", "cancelled-opens").splitlines()
    assert {f"/no/c{i}" for i in range(200)} | {"/no/again"} <= set(lines)
    assert sum(line.startswith("OPENS ") for line in lines) < 20


@pytest.mark.parametrize("opens", ["1", ""], ids=["opens on", "opens off"])
def test_a_relative_path_and_a_leave_need_no_more_stack_than_an_absolute_path(built, tmp_path, opens):
    """UX-3012: linked as a capture links it, with a little room past the kernel's own signal frame."""
    subprocess.run(prebuilt.hook_argv([CC], str(built / "linked.so")), check=True)
    log = log_of(built, tmp_path, "linked", built / "actor", "small-stack-relative", 1536, opens=opens)
    assert any(line.endswith("/relative") for line in log.splitlines()) == bool(opens)
    log_of(built, tmp_path, "linked", built / "actor", "small-stack-leave", 2048, opens=opens)
    log = log_of(built, tmp_path, "linked", built / "actor", "small-stack-leave-beside", 2048, opens=opens)
    assert " src=leave" in log  # UX-4321: and no more beside a live thread
    log_of(built, tmp_path, "linked", built / "actor", "small-stack-relative", opens=opens)  # 8,192 bytes


@pytest.mark.parametrize("hook", ["whole", "page"])
def test_more_openers_than_pages_lose_no_relative_path(built, tmp_path, hook):
    log = log_of(built, tmp_path, hook, built / "actor", "relative", 24, 200)
    here = str(pathlib.Path.cwd())
    assert {f"{here}/t{t}/f{i}" for t in range(24) for i in range(200)} <= set(log.splitlines())
    assert not re.search(r" dropped=[1-9]", log)


def test_a_kept_lock_costs_a_block_a_path_and_not_one_an_open(built, tmp_path):
    """With no table of the sandbox's: the window's own says which paths are in the log."""
    source = tmp_path / "held.c"
    source.write_text(
        HOOK.read_text().replace("g_first.pidns = my_pidns();", "g_first.pidns = my_pidns(); g_first.busy = 1;", 1)
    )
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", tmp_path / "held.so", source, "-ldl"], check=True)
    log = log_of(tmp_path, tmp_path, "held", built / "actor", "relative", 1, 100, table=False)
    blocks = sum(line.startswith("OPENS ") for line in log.splitlines())
    assert 100 <= blocks < 120, "each path is opened up to twice"

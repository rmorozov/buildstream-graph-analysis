"""UX-2283: END says how long a single-threaded image ran and waited for a CPU; the reader sums it per element.

holds: run + wait <= span on every record, by `exit` and `_exit`; a spinner beside four others waits near half its
wall, a sleeper is off the CPU; a second thread, an unread or malformed schedstat and a moved time namespace give no
words; no exit makes a call a KILL filter newly refuses; the words pass pairing, the join, the shards and the
anonymizer, and a capture without them prints unmeasured, never 0.
"""

import contextlib
import os
import re
import shutil
import subprocess
import warnings

import pytest

from bga import anonymize, bundle, disclosure
from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")
CPUS = sorted(os.sched_getaffinity(0))[:2]
WORDS = ("run_ns", "runq_ns", "span_ns", "life_runq_ns")

PROBE_C = r"""
#define _GNU_SOURCE
#include <dlfcn.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <stddef.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/resource.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <time.h>
#include <unistd.h>
typedef int (*create_fn)(pthread_t *, const pthread_attr_t *, void *(*)(void *), void *);
static double secs;
static int is(const char *a, const char *b) { while (*a && *a == *b) a++, b++; return *a == *b; }
static double now(void) { struct timespec t; clock_gettime(CLOCK_MONOTONIC, &t); return t.tv_sec + t.tv_nsec / 1e9; }
static void spin(double s) { double end = now() + s; while (now() < end); }
static double cpu(void) { /* the caller's CPU by the call the gate makes for the group's */
    struct rusage r; getrusage(RUSAGE_THREAD, &r);
    return r.ru_utime.tv_sec + r.ru_stime.tv_sec + (r.ru_utime.tv_usec + r.ru_stime.tv_usec) / 1e6;
}
/* CPU, not wall: a thread off the CPU, or under a coarse scheduler clock's tick, passes the time with none. */
static void burn(double s) { double end = cpu() + s; while (cpu() < end); }
static long threads(void) { /* field 20 of /proc/self/stat */
    char b[1024]; int fd = open("/proc/self/stat", O_RDONLY); long n = read(fd, b, sizeof b - 1); close(fd);
    b[n > 0 ? n : 0] = 0; char *p = strrchr(b, ')');
    for (int f = 2; p && f < 20; f++) p = strchr(p + 1, ' ');
    return p ? strtol(p + 1, 0, 10) : -1;
}
static void *spins(void *a) { burn(secs); return a; }
static void *exits(void *a) { spin(secs); exit(0); return a; }
static void *idles(void *a) { for (;;) pause(); return a; }
static void *execs(void *a) { char *v[] = {"/proc/self/exe", "spin", "0.02", "exit", 0}; execv(v[0], v); return a; }
/* `direct` is past the PLT, where the hook's pthread_create never sees it. */
static pthread_t spawn(const char *how, void *(*fn)(void *)) {
    create_fn make = pthread_create; pthread_t t;
    if (is(how, "direct")) make = (create_fn)dlsym(dlopen("libc.so.6", RTLD_LAZY | RTLD_NOLOAD), "pthread_create");
    if (!make || make(&t, 0, fn, 0)) _exit(77);
    return t;
}
static void refuse(int nr) {
    struct sock_filter f[] = {BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
                              BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, nr, 0, 1),
                              BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS),
                              BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW)};
    struct sock_fprog p = {4, f};
    if (prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0) || prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &p)) _exit(2);
}
int main(int argc, char **argv) { /* <mode> <seconds> <exit|_exit|direct|plt> [path] */
    const char *mode = argv[1], *how = argv[3];
    secs = atof(argv[2]);
    if (is(mode, "spin")) spin(secs);
    if (is(mode, "sleep")) usleep(secs * 1e6);
    if (is(mode, "join")) { pthread_join(spawn(how, spins), 0); while (threads() != 1) usleep(50); }
    if (is(mode, "live")) spawn(how, idles);
    if (is(mode, "texit")) { spawn(how, exits); for (;;) pause(); }
    if (is(mode, "pexit")) { spawn(how, exits); pthread_exit(0); }
    if (is(mode, "texec")) { burn(secs); spawn(how, execs); for (;;) pause(); }
    if (is(mode, "joinexec")) { pthread_join(spawn(how, spins), 0); execs(0); }
    if (is(mode, "kill_clock")) { refuse(SYS_clock_gettime); now(); } /* no vDSO clock: dead hooked or not */
    if (is(mode, "kill_gettid")) refuse(SYS_gettid);
    if (is(mode, "rewrite")) { int fd = open(argv[4], O_WRONLY | O_TRUNC); if (write(fd, "boottime 9 0\n", 13) != 13) _exit(77); close(fd); }
    if (is(mode, "forks")) { /* the child spins as the hooked parent's image, then execs */
        pid_t p = fork();
        if (p == 0) { spin(secs); char *v[] = {argv[0], "spin", "0.01", "exit", 0}; execv(v[0], v); }
        waitpid(p, 0, 0); printf("child=%d\n", p);
    }
    if (is(how, "_exit")) { fflush(stdout); _exit(3); }
    errno = 7;
    exit(3);
    (void)argc;
}
"""

#: Its destructor runs after the hook's and says the errno it finds; its strcmp ends whoever imports one.
LATE_C = r"""
#include <errno.h>
#include <stdio.h>
#include <stdlib.h>
int strcmp(const char *a, const char *b) { (void)a; (void)b; __builtin_trap(); }
__attribute__((destructor)) static void late(void) { int e = errno; if (getenv("SAY_ERRNO")) { printf("errno=%d\n", e); fflush(stdout); } }
"""

#: A program's own getrusage, exported because libc has the name, answers only once main has run.
OWN_C = r"""
#include <sys/time.h>
struct rusage { struct timeval ut, st; long rest[14]; };
static struct rusage *ready, zero;
int getrusage(int who, struct rusage *r) { (void)who; if (!ready) __builtin_trap(); *r = *ready; return 0; }
int main(void) { ready = &zero; return 3; }
"""

#: The test build: the group-CPU gate opened, so a refusal is the gate named, and both /proc files from the environment.
GATES_OPEN = [
    "-DSCHED_SLACK_NS=1000000000000",
    '-DSCHEDSTAT_PATH=({static int n; const char *a = getenv("T_SCHEDSTAT"), *b = getenv("T_SCHEDSTAT_B"); '
    'b && n++ % 2 ? b : a ? a : "/proc/self/schedstat";})',
    '-DTIMENS_PATH=(getenv("T_TIMENS")?getenv("T_TIMENS"):"/proc/self/timens_offsets")',
]


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if CC is None:
        pytest.skip("no C compiler on PATH")
    where = tmp_path_factory.mktemp("sched")
    (where / "probe.c").write_text(PROBE_C)
    (where / "late.c").write_text(LATE_C)
    shared = [CC, "-shared", "-fPIC", "-O2"]
    builds = [subprocess.Popen([*shared, "-o", str(where / "hook.so"), tracer._HOOK_C, "-ldl"])]
    builds.append(subprocess.Popen([*shared, *GATES_OPEN, "-o", str(where / "open.so"), tracer._HOOK_C, "-ldl"]))
    (where / "own.c").write_text(OWN_C)
    subprocess.run([CC, "-O2", "-fno-builtin", "-o", str(where / "own"), str(where / "own.c")], check=True)
    late = [*shared, "-fno-builtin", "-o", str(where / "liblate.so"), str(where / "late.c")]
    subprocess.run(late, check=True)
    probe = [CC, "-O2", "-pthread", "-o", str(where / "probe"), str(where / "probe.c"), f"-L{where}"]
    subprocess.run([*probe, "-Wl,--no-as-needed", "-llate", f"-Wl,-rpath,{where}", "-ldl"], check=True)
    assert [build.wait() for build in builds] == [0, 0]
    return where


def _env(built, log, hook="hook.so", **extra):
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    if hook is not None:
        env.update(LD_PRELOAD=str(built / hook), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="e.bst")
    return {**env, **{k: str(v) for k, v in extra.items()}}


def _pin():
    os.sched_setaffinity(0, CPUS)


def _run(built, log, *argv, hook="hook.so", pin=False, **extra):
    """The run, and each END it added as `(line, its four words or None)`."""
    log.unlink(missing_ok=True)
    argv = [str(built / "probe"), *map(str, argv)] if argv[0] not in ("dash", "unshare") else list(argv)
    env = _env(built, log, hook, **extra)
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60, preexec_fn=_pin if pin else None)
    return done, _ends(log)


def _ends(log):
    lines = [line for line in log.read_text().splitlines() if line.startswith("END ")] if log.exists() else []
    found = [[re.search(rf" {word}=(\d+) ", line) for word in WORDS] for line in lines]
    assert all(all(row) or not any(row) for row in found), lines
    return [(line, tuple(int(m[1]) for m in row) if all(row) else None) for line, row in zip(lines, found)]


@contextlib.contextmanager
def _four_spinners(built):
    """Four CPU-bound neighbours on the two CPUs `_pin` leaves."""
    if len(CPUS) < 2:
        pytest.skip("fewer than two usable CPUs: no spinner has a second CPU to leave")
    argv = [str(built / "probe"), "spin", "120", "exit"]
    spinners = [subprocess.Popen(argv, preexec_fn=_pin) for _ in range(4)]
    try:
        yield
    finally:
        for spinner in spinners:
            spinner.kill()
        for spinner in spinners:
            spinner.wait()


def _until(measure, holds):
    """Three tries: steal and a throttled runner are off_cpu too, and no try of a wrong reading holds."""
    seen = []
    for _ in range(3):
        seen.append(measure())
        if holds(*seen[-1]):
            return
    pytest.fail(f"(run, runq, span, life) {seen}")


def test_a_hundred_short_spinners_all_carry_a_window_that_holds_their_run_and_wait(built, tmp_path):
    def measure():
        log = tmp_path / "trace.log"
        log.unlink(missing_ok=True)
        with _four_spinners(built):
            for at in range(0, 100, 4):
                argv = [[str(built / "probe"), "spin", "0.006", "_exit" if (at + i) % 2 else "exit"] for i in range(4)]
                batch = [subprocess.Popen(each, env=_env(built, log), preexec_fn=_pin) for each in argv]
                assert [each.wait(60) for each in batch] == [3] * 4
        ends = _ends(log)
        words = [each for _, each in ends if each]
        moved = [line for line, _ in ends if " sched=moved " in line]  # UX-3084: off the CPU across all eight tries
        if moved:
            warnings.warn(f"{len(moved)} of 100 left the CPU at every try", stacklevel=1)
        assert len(moved) <= 2 and (len(ends), len(words)) == (100, 100 - len(moved)), ends
        assert [each for each in words if each[0] + each[1] > each[2]] == []
        return tuple(sum(column) for column in zip(*words))

    # UX-3826: how a spinner's wall splits is the scheduler's; that run and wait fill it is the hook's
    _until(measure, lambda run, runq, span, _life: runq >= 0.1 * span and span - run - runq <= 0.1 * span)


def test_a_spinner_beside_four_waits_near_half_its_wall(built, tmp_path):
    def measure():
        return _run(built, tmp_path / "trace.log", "spin", 2, "exit", pin=True)[1][0][1]

    with _four_spinners(built):
        _until(measure, lambda run, runq, span, _life: runq >= 0.45 * span and span - run - runq <= 0.1 * span)


def test_a_sleeper_is_off_the_cpu(built, tmp_path):
    def measure():
        return _run(built, tmp_path / "trace.log", "sleep", 1, "exit")[1][0][1]

    _until(measure, lambda run, runq, span, _life: span - run - runq >= 0.9 * span)


def test_a_fork_childs_wait_before_its_exec_is_in_its_life_and_not_its_window(built, tmp_path):
    with _four_spinners(built):
        done, ends = _run(built, tmp_path / "trace.log", "forks", 0.2, "exit", pin=True)
    child = done.stdout.split("child=")[1].split()[0]
    ((_run_ns, runq, _span, life),) = [words for line, words in ends if f" pid={child} " in line]
    assert life - runq > 10_000_000, ends


@pytest.mark.parametrize("hook", ["hook.so", "open.so"])
@pytest.mark.parametrize("made", ["plt", "direct"])
@pytest.mark.parametrize("mode", ["texit", "pexit", "live"])
def test_a_thread_that_leaves_or_lives_gives_no_words(built, tmp_path, mode, made, hook):
    _done, ends = _run(built, tmp_path / "trace.log", mode, 0.02, made, hook=hook)
    assert [words for _, words in ends] == [None], ends


@pytest.mark.parametrize(
    ("made", "hook", "words"),
    [("plt", "hook.so", False), ("plt", "open.so", False), ("direct", "hook.so", False), ("direct", "open.so", True)],
)
@pytest.mark.parametrize("seconds", [1, 0.00002])
def test_a_joined_threads_cpu_is_no_part_of_a_measured_window(built, tmp_path, seconds, made, hook, words):
    """The open build measures a direct one, so its default refusal is the group-CPU gate's and `plt`'s the flag's."""
    if seconds < 0.001 and (made, hook) == ("direct", "hook.so"):
        seconds = 0.0005  # a thread under 10 us is the named residual
    _done, ends = _run(built, tmp_path / "trace.log", "join", seconds, made, hook=hook)
    assert [each is not None for _, each in ends] == [words], ends


@pytest.mark.parametrize("mode", ["texec", "joinexec"])
def test_threads_before_the_last_exec_give_no_words(built, tmp_path, mode):
    """The life word is one task's; the open build measures it, so the default's refusal is the since-fork CPU gate's."""
    for hook, words in (("hook.so", False), ("open.so", True)):
        _done, ends = _run(built, tmp_path / "trace.log", mode, 0.01, "plt", hook=hook)
        assert [each is not None for _, each in ends] == [words], (hook, ends)


def test_start_never_calls_a_programs_own_getrusage(built, tmp_path):
    env = _env(built, tmp_path / "trace.log")
    assert subprocess.run([str(built / "own")], env=env, timeout=60).returncode == 3


def test_both_dash_levels_carry_words(built, tmp_path):
    if shutil.which("dash") is None:
        pytest.skip("this shell is not installed on the host")
    inner = f"{built / 'probe'} spin 0.02 exit; true"
    _done, ends = _run(built, tmp_path / "trace.log", "dash", "-c", f"dash -c '{inner}'; true")
    assert [words is not None for _, words in ends] == [True] * 3, ends


@pytest.mark.parametrize("how", ["exit", "_exit"])
@pytest.mark.parametrize("mode", ["kill_clock", "kill_gettid"])
def test_a_kill_filter_after_start_leaves_the_status_alone(built, tmp_path, mode, how):
    """Hooked against unhooked, so a host with no vDSO clock or no seccomp still compares."""
    bare, _ = _run(built, tmp_path / "trace.log", mode, 0, how, hook=None)
    done, ends = _run(built, tmp_path / "trace.log", mode, 0, how)
    assert done.returncode == bare.returncode, ends
    if bare.returncode == 3:
        assert [words is not None for _, words in ends] == [True], ends


@pytest.mark.parametrize(
    ("text", "words"),
    [
        ("12 3 4\n", True),
        (None, False),
        ("0 0 0\n", False),
        ("12a 3 4\n", False),
        ("12:3 4\n", False),
        ("9" * 24 + " 3 4\n", False),
    ],
)
def test_a_schedstat_that_is_absent_zero_or_malformed_gives_no_words(built, tmp_path, text, words):
    path = tmp_path / "schedstat"
    if text is not None:
        path.write_text(text)
    _done, ends = _run(built, tmp_path / "trace.log", "spin", 0.001, "exit", hook="open.so", T_SCHEDSTAT=path)
    assert [each is not None for _, each in ends] == [words] and " nivcsw=" in ends[0][0], ends
    assert words or " sched=unread start=" in ends[0][0], "UX-3084: a missing reading says why"
    general, fast = tracer._parse_event_head(ends[0][0]), tracer._parse_event_head_fast(ends[0][0])
    assert general == fast and general[7] and tracer._start_word(general[1]), "the reader steps over the word"


@pytest.mark.parametrize(("after", "words"), [("12 3 4\n", True), ("12 4 4\n", False), ("12 3 5\n", False)])
def test_a_wait_or_an_arrival_across_the_clock_read_gives_no_words(built, tmp_path, after, words):
    """Every second read is the one after the clock, on each of the eight tries; END says it is that (UX-3084)."""
    (tmp_path / "a").write_text("12 3 4\n")
    (tmp_path / "b").write_text(after)
    paths = {"T_SCHEDSTAT": tmp_path / "a", "T_SCHEDSTAT_B": tmp_path / "b"}
    _done, ends = _run(built, tmp_path / "trace.log", "spin", 0.001, "exit", hook="open.so", **paths)
    assert [each is not None for _, each in ends] == [words], ends
    assert (" sched=moved start=" in ends[0][0]) is not words, ends


def test_a_time_namespace_that_moved_gives_no_words_and_an_absent_one_moves_nothing(built, tmp_path):
    path, log = tmp_path / "timens", tmp_path / "trace.log"
    path.write_text("boottime 0 0\n")
    for mode, words in (("spin", True), ("rewrite", False)):
        _done, ends = _run(built, log, mode, 0.001, "exit", path, hook="open.so", T_TIMENS=path)
        assert [each is not None for _, each in ends] == [words], (mode, ends)
        assert (" sched=other start=" in ends[0][0]) is not words, ends
    done, ends = _run(built, log, "spin", 0.001, "exit", hook="open.so", T_TIMENS=tmp_path / "none", SAY_ERRNO=1)
    assert (done.stdout, ends[0][1] is not None) == ("errno=7\n", True), "the destructor after the hook's reads errno"


def test_pid_ones_destructor_writes_its_end_without_words(built, tmp_path):
    """A CLONE_VM|CLONE_NEWPID child reads pid 1 in its own /proc, so pid 1 is measured by `_exit` alone."""
    for flags in ("-pf", "-Urpf"):
        unshare = ["unshare", flags, "--mount-proc"]
        if shutil.which("unshare") and subprocess.run([*unshare, "true"], capture_output=True).returncode == 0:
            break
    else:
        pytest.skip("unshare cannot make a pid namespace on this host")
    for how, words in (("exit", False), ("_exit", True)):
        _done, ends = _run(built, tmp_path / "trace.log", *unshare, str(built / "probe"), "spin", "0.001", how)
        assert [each is not None for line, each in ends if " pid=1 " in line] == [words], ends


SCHED = "run_ns=4000000 runq_ns=5000000 span_ns=10000000 life_runq_ns=6000000"
FIELDS = {"run_ns": 4000000, "runq_ns": 5000000, "span_ns": 10000000, "life_runq_ns": 6000000, "off_cpu_ns": 1000000}


def _process(pid, sched=SCHED, element="e.bst", spine=False, box="inv-a"):
    head = f"pid={pid} ppid=1 ts={{}} element={element} inv={box}"
    rusage = "utime=0.004000 stime=0.001000 cutime=0.0 cstime=0.0 maxrss_kb=9 cmaxrss_kb=0"
    rusage += " inblock=0 oublock=8 majflt=0 minflt=90 nvcsw=1 nivcsw=2"
    lines = [f"START {head.format(pid)} argv=whole cmd=cc a.c"]
    lines.append(f"END {head.format(pid + 0.5)} {rusage} {sched + ' ' if sched else ''}argv=whole cmd=cc a.c")
    if spine:
        lines.append(f"START {head.format(pid)} src=spine cmd=cc a.c")
        lines.append(f"END {head.format(pid + 0.5)} src=spine exit=0 utime=0.01 stime=0.0 maxrss_kb=9 cmd=cc a.c")
    return "".join(line + "\n" for line in lines)


def _records(tmp_path, *processes):
    (tmp_path / "plane2.log").write_text("".join(processes))
    return tracer.load_records(str(tmp_path / "plane2.log"))


@pytest.mark.parametrize("spine", [False, True], ids=["hook-only", "joined"])
def test_a_record_keeps_the_words_through_pairing_and_the_join(tmp_path, spine):
    (record,) = _records(tmp_path, _process(5, spine=spine))
    assert record["coverage"] == (tracer.COVERAGE_BOTH if spine else "hook-only")
    assert {key: record.get(key) for key in FIELDS} == FIELDS


@pytest.mark.parametrize(
    "sched",
    ["", SCHED.rpartition(" ")[0], SCHED.replace("run_ns=4", "run_ns=6", 1)],
    ids=["old-hook", "three-words", "over-span"],
)
def test_a_record_short_of_a_word_or_over_its_span_is_counted_unmeasured(tmp_path, sched):
    records = _records(tmp_path, _process(5), _process(6, sched))
    assert [set(FIELDS) & set(record) for record in records] == [set(FIELDS), set()]
    entry = tracer.compute_cpu_time(records)["per_element"]["e.bst"]
    assert (entry["runq_us"], entry["runq_cpu_us"], entry["runq_measured"], entry["runq_unmeasured"]) == (
        6000,
        5000,
        1,
        1,
    )
    assert (entry["cpu_us"], entry["measured"]) == (10000, 2)


def test_two_partial_folds_absorb_to_the_serial_wait(tmp_path):
    records = _records(tmp_path, _process(5), _process(6), _process(7, ""), _process(8, element="f.bst"))
    folds = [tracer._CpuTime(), tracer._CpuTime()]
    for at, record in enumerate(records):
        folds[at != 0].add(record)  # e.bst is in both, f.bst in the second alone
    folds[0].absorb(folds[1])
    merged = folds[0].finish()
    assert merged == tracer.compute_cpu_time(records)
    assert [merged["per_element"][name]["runq_us"] for name in ("e.bst", "f.bst")] == [12000, 6000]
    totals = ("total_runq_us", "total_runq_cpu_us", "runq_measured_processes", "runq_unmeasured_processes")
    assert [merged[key] for key in totals] == [18000, 15000, 3, 1]


def test_the_report_prints_the_wait_and_an_unmeasured_element(tmp_path):
    records = _records(tmp_path, _process(5), _process(6, element="f.bst"), _process(7, "", element="old.bst"))
    text = "\n".join(tracer._format_cpu_time(tracer.compute_cpu_time(records)))
    assert "Wait for a CPU: 0.01s beside 0.01s CPU of the same 2 of 3 processes" in text
    assert text.count("0.01s waiting for a CPU beside 0.01s CPU, 1 of 1 processes") == 2, text
    assert text.count("wait for a CPU unmeasured") == 1, text


def test_an_old_capture_prints_one_unmeasured_line_and_no_zero(tmp_path):
    cpu_time = tracer.compute_cpu_time(_records(tmp_path, _process(5, ""), _process(6, "", element="f.bst")))
    before = {key: value for key, value in cpu_time.items() if "runq" not in key}  # a report saved before the keys
    for report in (cpu_time, before):
        lines = [line for line in tracer._format_cpu_time(report) if "ait for a CPU" in line or "waiting" in line]
        assert len(lines) == 1 and lines[0].startswith("Wait for a CPU: unmeasured"), lines
    entry = cpu_time["per_element"]["e.bst"]
    assert (entry["runq_us"], entry["runq_cpu_us"], entry["runq_measured"], entry["runq_unmeasured"]) == (
        None,
        None,
        0,
        1,
    )
    assert (cpu_time["total_runq_us"], cpu_time["total_runq_cpu_us"]) == (None, None)


def test_an_anonymized_log_reads_back_the_words(tmp_path):
    pmap = anonymize.PseudonymMap(str(tmp_path / "map.json"))
    allowed = disclosure.VOCABULARIES["binary"].allowed
    log = _process(5, SCHED + " start=77").splitlines(keepends=True)
    (record,) = _records(
        tmp_path, *(anonymize.tokenize_line(line, b"k" * 32, pmap, allowed, bundle._public_words()) for line in log)
    )
    assert {key: record.get(key) for key in FIELDS} == FIELDS
    ended = f"{log[-1].split(' argv=')[0]} sched=moved argv=whole cmd=x\n"
    assert " sched=moved " in anonymize.tokenize_line(ended, b"k" * 32, pmap, allowed, bundle._public_words())

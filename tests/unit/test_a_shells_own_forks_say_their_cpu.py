"""UX-4463, UX-4540: the CPU of a shell's own forks is in its element's figures, and what they started is in the right phase.

holds: live, in each shell, within 5% of the kernel's count, once; only a shell's fork writes the line, and not a vfork child, a raw
clone, one with threads or one that execs; a line refused marks no open as lost; a pool escape is not aged by them; the owner is found by pid and start while it is open, a killed one and an exec chain too; `forks_cpu_us`
is the part, 0 where none forked, null in an older capture; shards and one pass agree; `configure` keeps what its forks started.
"""

import os
import re
import resource
import shutil
import subprocess
from pathlib import Path

import pytest

from tools import bga_timeline
from tools import bst_native_build_tracer as tracer
from tools.native_trace import bwrap_shim

CC = shutil.which("cc") or shutil.which("gcc")
START = "START pid={pid} ppid={ppid} ts={ts:.9f} element={element} inv={inv} start={start} argv=whole cmd={cmd}\n"
END = (
    "END pid={pid} ppid={ppid} ts={ts:.9f} element={element} inv={inv} utime={cpu} stime=0.0 cutime={waited} cstime=0.0 "
    "maxrss_kb=5 start={start} argv=whole cmd={cmd}\n"
)
FORK = "END pid={pid} ppid={ppid} ts={ts:.9f} element={element} inv={inv} utime={cpu} stime=0.0 of={of} start={start} src=fork cmd=\n"


def _line(shape, ts, cmd="sh", **said):
    row = {"pid": 5, "ppid": 1, "start": 7, "cpu": 0.0, "waited": 0.0, "element": "e.bst", "inv": "1", "of": 5}
    return shape.format(ts=ts, cmd=cmd, **{**row, **said})


def _read(tmp_path, *lines):
    log = tmp_path / "t.log"
    log.write_text("".join(lines))
    return tracer.load_records(str(log))


def _said(records):
    return [(r["cmd"], r.get("cpu_us"), r.get("forks_cpu_us")) for r in records]


def _figures(records, element="e.bst"):
    row = tracer.compute_cpu_time(records)["per_element"][element]
    return row["cpu_us"], row["forks_cpu_us"], row["kernel_cpu_us"], row["missed_cpu_us"]


def _fork(ts, pid=6, cpu=1.0, **said):
    return _line(FORK, ts, pid=pid, ppid=said.pop("ppid", 5), cpu=cpu, **said)


def test_a_forks_cpu_is_its_programs_and_is_said_apart(tmp_path):
    records = _read(tmp_path, _line(START, 1), _fork(2), _fork(3, 7, 2.0), _line(END, 4, cpu=1.0, waited=3.0))
    assert _said(records) == [("sh", 1_000_000, 3_000_000)]
    assert _figures(records) == (4_000_000, 3_000_000, 4_000_000, 0)
    (row,) = tracer.compute_binary_cost(records)["e.bst"]["binaries"]
    assert (row["binary"], row["count"], row["cpu_us"], row["forks_cpu_us"]) == ("sh", 1, 4_000_000, 3_000_000)


@pytest.mark.parametrize(("own", "said"), [(1.0, 4_000_000), (None, 3_000_000)], ids=["ended", "killed"])
def test_a_slice_of_the_timeline_says_what_the_report_does(tmp_path, own, said):
    end = [] if own is None else [_line(END, 4, cpu=own)]
    (record,) = _read(tmp_path, _line(START, 1), _fork(2, cpu=3.0), *end)
    assert dict(bga_timeline._plane2_annotations(record))["cpu_us"] == said


def test_a_fork_of_a_fork_is_the_same_programs(tmp_path):
    lines = [_line(START, 1), _fork(2, 7, ppid=6), _fork(3, 6), _line(END, 4)]
    assert _said(_read(tmp_path, *lines)) == [("sh", 0, 2_000_000)]


@pytest.mark.parametrize(
    "late",
    [
        [_line(START, 1), _line(END, 2), _fork(3)],
        [_line(START, 1), _line(END, 2), _line(START, 3, start=9), _fork(4), _line(END, 5, start=9)],
        [_line(START, 1), _fork(2, inv="2"), _line(END, 3)],
        [_fork(1)],
    ],
    ids=["its owner ended first", "the pid is another's now", "another sandbox", "no owner in the log"],
)
def test_a_fork_with_no_open_owner_is_nobodys(tmp_path, late):
    assert all(r.get("forks_cpu_us") is None for r in _read(tmp_path, *late))


def test_a_killed_owner_and_the_one_before_the_pids_next_holder_keep_theirs(tmp_path):
    lines = [_line(START, 1), _fork(2), _line(START, 3, "cc", start=9), _fork(4, cpu=2.0, start=9)]
    assert _said(_read(tmp_path, *lines)) == [("sh", None, 1_000_000), ("cc", None, 2_000_000)]


def test_forks_before_an_exec_are_the_last_programs_as_its_own_cpu_is(tmp_path):
    lines = [_line(START, 1), _fork(2), _line(START, 3, "make"), _fork(4), _line(END, 5, "make", cpu=1.0)]
    assert _said(_read(tmp_path, *lines)) == [("make", 1_000_000, 2_000_000)]


@pytest.mark.parametrize("ended", [True, False], ids=["both saw its end", "the spine alone"])
def test_the_record_joined_with_the_spines_has_them(tmp_path, ended):
    spine = [_line(START, 1).replace(" start=7", " src=spine")]
    spine += [_line(END, 5, cpu=0.5).replace(" start=7", " src=spine exit=0")]
    records = _read(tmp_path, _line(START, 1.001), _fork(2), *([_line(END, 4.999, cpu=0.5)] if ended else []), *spine)
    assert _said(records) == [("sh", 500_000, 1_000_000)]


def test_a_fork_is_no_end_without_a_start(tmp_path):
    text = _line(START, 1) + _fork(2) + _line(END, 3)
    assert tracer.count_unmatched_ends(tracer.parse_trace_log(text)) == {"fork_only": 0, "unmatched": 0}


def test_what_a_shell_blocked_stays_an_upper_bound(tmp_path):
    """`fn | cat`, then 4 s of sleep: the fork ran while the recorded child was alive, so its CPU is in that time already."""
    cat = {"pid": 8, "ppid": 5, "start": 8}
    lines = [_line(START, 1), _line(START, 1, "cat", **cat), _fork(3, cpu=2.0), _line(END, 3, "cat", **cat)]
    log = tmp_path / "t.log"
    log.write_text("".join([*lines, _line(END, 7, waited=2.0)]))
    rows = tracer.load_and_summarize(str(log))["binary_cost"]["e.bst"]["binaries"]
    assert next(row["blocked_us"] for row in rows if row["binary"] == "sh") == 4_000_000


@pytest.mark.parametrize(
    ("rows", "said"), [([True, True], 0), ([True, False], None), ([False], None), ([], None)], ids=str
)
def test_a_capture_that_met_none_says_0_and_one_that_could_not_says_null(tmp_path, rows, said):
    log, rows_log = tmp_path / "t.log", tmp_path / "invocations.jsonl"
    log.write_text(_line(START, 1) + _line(END, 3, cpu=2.0))
    for at, new in enumerate(rows, 1):
        bwrap_shim.record_invocation(str(rows_log), at, "e.bst", **({} if new else {"forks_read": "no"}))
    report = tracer.load_and_summarize(str(log), invocation_log_path=str(rows_log))
    assert report["cpu_time"]["per_element"]["e.bst"]["forks_cpu_us"] == said


def test_the_text_says_the_part_from_a_tenth_on():
    def lines(forked):
        record = {
            "pid": 5,
            "ppid": 1,
            "element": "e.bst",
            "invocation": "1",
            "start_ts": 1.0,
            "end_ts": 9.0,
            "open": False,
        }
        record.update(cmd="sh", cpu_us=100_000_000 - forked, forks_cpu_us=forked)
        return [ln for ln in tracer._format_cpu_time(tracer.compute_cpu_time([record])) if "in forks" in ln]

    assert not lines(9_000_000) and "10.00s of it (10%)" in lines(10_000_000)[0]


def test_sandboxes_read_apart_give_the_records_of_one_pass(tmp_path):
    lines = []
    for at in range(40):
        said = {"inv": str(at % 5), "pid": 5 + at % 3, "start": at}
        lines += [_line(START, at + 1, "sh" if at % 3 else "configure", **said)]
        lines += [_line(START, at + 1.1, "sed", pid=90, ppid=80, inv=said["inv"], start=at)]
        lines += [_fork(at + 1.2, 80, 0.25, ppid=said["pid"], of=said["pid"], inv=said["inv"], start=at)]
        lines += [_line(END, at + 1.3, "sed", pid=90, ppid=80, inv=said["inv"], start=at, cpu=0.5)]
        lines += [_line(END, at + 1.5, "sh" if at % 3 else "configure", cpu=1.0, **said)] if at % 4 else []
    log = tmp_path / "t.log"
    log.write_text("".join(lines))
    for kind in (tracer._CpuTime, tracer._ConfigurePhase):
        whole, parts = kind(), [kind() for _ in range(3)]
        for record in tracer.load_records(str(log)):
            whole.add(record)
        for shard, part in enumerate(parts):
            for record in tracer.shard_records(str(log), shard, 3)[0].merged():
                part.add(record)
        if kind is tracer._CpuTime:
            for part in parts[1:]:
                parts[0].absorb(part)
            assert parts[0].finish() == whole.finish()
            assert whole.finish()["per_element"]["e.bst"]["forks_cpu_us"] == 10_000_000
        else:
            total = whole.totals().per_element["e.bst"]
            each = [part.totals().per_element.get("e.bst") or {} for part in parts]
            assert total["configure_cpu_us"] > 0
            assert total["configure_cpu_us"] == sum(one.get("configure_cpu_us", 0) for one in each)


def _phase(records):
    row = tracer.classify_configure_phase(records)["per_element"]["e.bst"]
    return row["configure_cpu_us"], row["build_cpu_us"]


def _under_a_fork(*fork, cmd="configure", **sed):
    said = {"pid": 8, "ppid": 6, "start": 8, **sed}
    own = [_line(START, 1, cmd), _line(START, 2, "sed", **said), _line(END, 3, "sed", cpu=4.0, **said)]
    return [*own, *fork, _line(END, 9, cmd, cpu=1.0)]


@pytest.mark.parametrize(
    ("lines", "phase"),
    [
        (_under_a_fork(_fork(4)), (6_000_000, 0)),
        (_under_a_fork(_fork(4), cmd="sh"), (0, 6_000_000)),
        (_under_a_fork(_fork(4, 7), _fork(5, 6, ppid=7), ppid=6), (7_000_000, 0)),
        (_under_a_fork(), (1_000_000, 4_000_000)),
        (_under_a_fork(_fork(4, 1), ppid=1), (2_000_000, 4_000_000)),
    ],
    ids=[
        "configure's fork",
        "another shell's",
        "a fork of a fork",
        "a fork that was killed",
        "an orphan, and a fork that is pid 1 inside",
    ],
)
def test_what_a_fork_started_is_in_the_phase_of_its_program(tmp_path, lines, phase):
    assert _phase(_read(tmp_path, *lines)) == phase


def test_a_pid_with_a_record_of_its_own_keeps_its_parent(tmp_path):
    """6 was configure's fork, and later a program under make."""
    make = {"pid": 3, "start": 3}
    lines = _under_a_fork(_fork(4)) + [_line(START, 10, "make", **make)]
    cc, cc1 = {"pid": 6, "ppid": 3, "start": 11}, {"pid": 7, "ppid": 6, "start": 11}
    lines += [_line(START, 11, "cc", **cc), _line(START, 11, "cc1", **cc1)]
    lines += [_line(END, 12, "cc1", cpu=8.0, **cc1), _line(END, 12, "cc", **cc)]
    lines += [_line(END, 13, "make", cpu=1.0, **make)]
    configure, build = _phase(_read(tmp_path, *lines))
    assert (configure, build) == (2_000_000, 13_000_000)  # `sed` too: the pid's last holder is its parent, as before


@pytest.fixture(scope="module")
def hook(tmp_path_factory):
    if CC is None:
        pytest.skip("no C compiler on PATH")
    built = tmp_path_factory.mktemp("forks") / "hook.so"
    subprocess.run([CC, "-shared", "-fPIC", "-O2", "-o", str(built), tracer._HOOK_C, "-ldl"], check=True)
    return built


def _run(hook, where, *command, **more):
    """The log as in a sandbox, and the kernel's count from outside."""
    log = where / "t.log"
    log.touch()  # a static program loads no hook
    env = {**os.environ, "LD_PRELOAD": str(hook), "BST_TRACE_LOG": str(log), **more}
    env.update(BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="7")
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    subprocess.run(command, env=env, cwd=where, check=True, stdout=subprocess.DEVNULL)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    log.write_text(log.read_text().replace(f" ppid={os.getpid()} ", " ppid=1 "))
    return log, (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e6


#: A substitution, a pipe's builtin side, a fork of a fork and a subshell nobody but `wait` waits for, each a burn.
FORKS = """
burn() { i=0; while [ $i -lt 60000 ]; do i=$((i+1)); done; echo x; }
x=$(burn); burn | cat; x=$( (burn; burn); burn ); burn & wait
"""


@pytest.mark.parametrize("shell", ["bash", "dash", "busybox"])
def test_a_shells_forks_are_in_its_figure_by_the_kernels_count(hook, tmp_path, shell):
    if shutil.which(shell) is None:
        pytest.skip("the shell this case needs is not on PATH")
    command = [shell, "sh", "-c", FORKS] if shell == "busybox" else [shell, "-c", FORKS]
    log, outside = _run(hook, tmp_path, *command)
    if not log.read_text():
        pytest.skip("the shell this case needs is static here, so no hook is in it")
    cpu, forked, kernel, missed = _figures(tracer.load_records(str(log)))
    assert cpu == pytest.approx(outside, rel=0.05), (cpu, forked, kernel, outside)
    assert forked > 0.8 * cpu and kernel - 0.1 * kernel < cpu <= kernel, (cpu, kernel, missed)
    assert " src=fork cmd=" in log.read_text()


def test_what_a_configure_scripts_forks_started_is_configure_work(hook, tmp_path):
    burn = 'i=0; while [ $i -lt 60000 ]; do i=$((i+1)); done; echo x'
    (tmp_path / "burner").write_text(f"#!/bin/sh\n{burn}\n")
    (tmp_path / "configure").write_text("#!/bin/sh\nx=$(echo a | ./burner)\nx=$( (./burner; echo) | cat)\nexit 0\n")
    for name in ("burner", "configure"):
        (tmp_path / name).chmod(0o755)
    log, _outside = _run(hook, tmp_path, "/bin/sh", "-c", "./configure; ./burner; true")
    configure, build = _phase(tracer.load_records(str(log)))
    assert configure > build, (configure, build)  # twice the work: 1.3 to 2.5 times the CPU over 200 runs


CHILDREN = r"""
#define _GNU_SOURCE
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <pthread.h>
#include <sched.h>
#include <signal.h>
#include <stddef.h>
#include <string.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
static void *idle(void *a) { for (;;) pause(); return a; }
static void started(void) { pthread_t t; pthread_create(&t, 0, idle, 0); }
int main(int argc, char **argv) {
    const char *how = argv[1];
    pid_t child;
    if (!strcmp(how, "beside threads")) started();
    if (!strcmp(how, "vfork")) { child = vfork(); if (child == 0) _exit(0); }
    else if (!strcmp(how, "raw")) { child = syscall(SYS_clone, SIGCHLD, 0, 0, 0, 0); if (child == 0) _exit(0); }
    else {
        child = fork();
        if (child == 0) {
            if (!strcmp(how, "raw under a fork")) {
                pid_t inner = syscall(SYS_clone, SIGCHLD, 0, 0, 0, 0);
                if (inner == 0) _exit(0);
                waitpid(inner, 0, 0);
            }
            if (!strcmp(how, "threads")) started();
            if (!strcmp(how, "filter")) {
                struct sock_filter only[] = {
                    BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr)),
                    BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, SYS_exit_group, 0, 1),
                    BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW), BPF_STMT(BPF_RET | BPF_K, 0x80000000U)};
                struct sock_fprog filter = {4, only};
                prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
                if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &filter)) _exit(0);
            }
            if (!strcmp(how, "exec")) execl("/bin/true", "true", (char *)0);
            if (!strcmp(how, "killed")) kill(getpid(), SIGKILL);
            if (!strcmp(how, "exit")) return 0;
            _exit(0);
        }
    }
    int status = 0;
    waitpid(child, &status, 0);
    (void)argc;
    return WIFSIGNALED(status) && strcmp(how, "killed") ? 9 : 0;
}
"""


@pytest.mark.parametrize(
    ("how", "lines"),
    [
        ("_exit", 1),
        ("exit", 1),
        ("beside threads", 0),
        ("raw under a fork", 1),
        ("vfork", 0),
        ("raw", 0),
        ("threads", 0),
        ("exec", 0),
        ("killed", 0),
    ],
)
def test_only_a_shells_fork_that_leaves_with_no_program_of_its_own_writes_the_line(hook, tmp_path, how, lines):
    (tmp_path / "c.c").write_text(CHILDREN)
    subprocess.run([CC, "-O1", "-o", str(tmp_path / "sh"), str(tmp_path / "c.c"), "-lpthread"], check=True)
    shutil.copy(tmp_path / "sh", tmp_path / "c")
    for name, said in (("sh", lines), ("c", 0)):
        log, _outside = _run(hook, tmp_path, str(tmp_path / name), how)
        text = log.read_text()
        assert text.count(" src=fork ") == said, text
        owner = next(r for r in tracer.load_records(str(log)) if r["cmd"].endswith(how))
        assert ("forks_cpu_us" in owner) is bool(said) and not owner["open"]
        log.unlink()


def test_a_program_that_shuts_its_fork_in_a_filter_goes_on(hook, tmp_path):
    """An openssh child: a call the hook made there would end it."""
    (tmp_path / "c.c").write_text(CHILDREN)
    subprocess.run([CC, "-O1", "-o", str(tmp_path / "c"), str(tmp_path / "c.c"), "-lpthread"], check=True)
    _run(hook, tmp_path, str(tmp_path / "c"), "filter")


@pytest.mark.parametrize("opens", [{}, {"BST_TRACE_OPENS": "1"}], ids=["no opens", "opens"])
def test_a_line_refused_marks_no_open_as_lost(hook, tmp_path, opens):
    refused = tmp_path / "refused"
    log, _outside = _run(
        hook, tmp_path, "/bin/sh", "-c", "(ulimit -f 0; :); :", BST_TRACE_OPENS_REFUSED=str(refused), **opens
    )
    assert not refused.exists() and " src=fork " not in log.read_text()


@pytest.mark.parametrize("forks", [0, 3])
def test_forks_age_no_escape_from_the_pool(tmp_path, forks):
    """The fold lets a sandbox go after so many lines of others, and a fork's are not among them."""
    make = {"pid": 2, "start": 2}
    lines = [_line(START, 1, "make -j8", **make).replace(" start=", " jsauth=fifo:/p start=")]
    lines += [_line(START, 1.1, "gcc -c a.c", pid=10 + at, ppid=2, start=3) for at in range(8)]
    for at in range(20_000):
        other, ts = {"inv": "2", "element": "f.bst", "ppid": 9, "start": at}, 2 + at / 1e4
        lines += [_line(START, ts, "sed", pid=100 + at, **other)]
        lines += [_line(FORK, ts, pid=50_000 + at, of=9, **other)] * forks
        lines += [_line(END, ts, "sed", pid=100 + at, **other)]
    lines += [_line(END, 5, "gcc", pid=10 + at, ppid=2, start=3, cpu=1.0) for at in range(8)]
    log = tmp_path / "t.log"
    log.write_text("".join([*lines, _line(END, 5.1, "make -j8", **make)]))
    (row,) = tracer.read_jobserver_escapes(str(log), None, 4)["e.bst"]
    assert (row["descendant_cpu_us"], row["wall_us"]) == (8_000_000, 4_100_000)


def test_the_constructor_reads_no_argument_that_musl_never_passes():
    """musl calls a constructor with nothing: `argv` there is whatever the register held, and every `sh` died of it."""
    source = (Path(tracer.__file__).parent / "native_trace" / "hook.c").read_text()
    body = source.split("static void bst_trace_start(int argc, char **argv, char **envp) {")[1].split("\n}\n")[0]
    used = [line.strip() for line in body.splitlines() if re.search(r"\b(argc|argv|envp)\b", line)]
    assert used == ["find_loader(argc, argv, envp);"]  # which compares them with the stack first

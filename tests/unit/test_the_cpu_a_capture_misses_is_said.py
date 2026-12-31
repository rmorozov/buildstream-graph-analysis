"""UX-4320: beside each element's CPU, what the kernel charged its sandboxes and how much of that no record holds.

holds: `kernel_cpu_us` is the first process's own CPU and its children's, for each sandbox, with the spine or not; no
figure where a first process has none or was not seen, or where a pid namespace inside would count twice; a process
nobody waited for makes no negative; shards add up to the whole; the text says it from 10% on. Live: a static child
is missed, a threaded `_exit` (UX-4321) and a shell's fork (UX-4463) are not, and the kernel's count, read from outside, is the published one.
"""

import os
import resource
import shutil
import subprocess

import pytest

from tools import bst_native_build_tracer as tracer

CC = shutil.which("cc") or shutil.which("gcc")


def _record(pid, ppid, cpu, children, *, inv="1", element="e.bst", at=1.0, **more):
    record = {
        "pid": pid,
        "ppid": ppid,
        "element": element,
        "invocation": inv,
        "start_ts": at,
        "end_ts": at + 9,
        "open": False,
    }
    if cpu is not None:
        record.update(cpu_us=cpu, children_cpu_us=children)
    return {**record, **more}


def _figures(records, element="e.bst"):
    entry = tracer.compute_cpu_time(records)["per_element"][element]
    return entry["cpu_us"], entry["kernel_cpu_us"], entry["missed_cpu_us"]


SPINE = {"coverage": "spine+hook"}
CASES = {
    # sh waited for a make that waited for 70 of static work
    "a static child": ([_record(2, 1, 5, 95), _record(3, 2, 25, 70)], (30, 100, 70)),
    "all recorded": ([_record(2, 1, 5, 95), _record(3, 2, 95, 0)], (100, 100, 0)),
    "under the spine": ([_record(3, 2, 5, 95, **SPINE), _record(4, 3, 25, 70), _record(5, 3, 0, 0)], (30, 100, 70)),
    "two sandboxes": (
        [_record(2, 1, 5, 95), _record(3, 1, 0, 10, inv="2"), _record(4, 3, 10, 0, inv="2")],
        (15, 110, 95),
    ),
    "two sandboxes with other parents": (
        [_record(3, 2, 5, 95, **SPINE), _record(8, 7, 0, 10, inv="2", **SPINE)],
        (5, 110, 105),
    ),
    "nobody waited for it": ([_record(2, 1, 5, 0), _record(3, 2, 95, 0)], (100, 5, 0)),
    "left to pid 1": ([_record(2, 1, 5, 0), _record(3, 1, 40, 50)], (45, 95, 50)),
    "the first was killed": ([_record(2, 1, None, None), _record(3, 2, 25, 70)], (25, None, None)),
    "the first is the spine's alone": (
        [_record(3, 2, None, None, cpu_us=5, **SPINE), _record(4, 3, 25, 70)],
        (30, None, None),
    ),
    "the first is static, and only its child is seen": ([_record(3, 2, 5, 0), _record(4, 2, 25, 0)], (30, None, None)),
    "a log that names no sandbox": (
        [_record(2, 1, 5, 95, inv=None), _record(3, 2, 95, 0, inv=None), _record(3, 2, 100, 0, inv=None, at=20.0)],
        (200, None, None),
    ),
    "a pid namespace inside": ([_record(2, 1, 5, 95), _record(1, 0, 90, 0)], (95, None, None)),
    "one that the spine knows by other pids": (
        [_record(3, 2, 5, 95, **SPINE), _record(4, 3, 90, 0, **SPINE), _record(2, 1, 90, 0, coverage="hook-only")],
        (185, None, None),
    ),
    "the first is pid 1": ([_record(1, 0, 5, 95), _record(2, 1, 25, 70)], (30, 100, 70)),
}


@pytest.mark.parametrize("name", CASES)
def test_the_first_process_and_all_it_waited_for_is_the_whole(name):
    records, figures = CASES[name]
    assert _figures(records) == figures


def test_shards_add_up_to_the_whole():
    records = CASES["two sandboxes"][0]
    whole, parts = tracer._CpuTime(), [tracer._CpuTime(), tracer._CpuTime()]
    for record in records:
        whole.add(record)
        parts[int(record["invocation"]) - 1].add(record)
    parts[0].absorb(parts[1])
    assert parts[0].finish()["per_element"] == whole.finish()["per_element"]


@pytest.mark.parametrize(("static", "said"), [(9, False), (10, True)])
def test_the_text_says_it_from_a_tenth_on(static, said):
    second = 1_000_000
    records = [_record(2, 1, 0, 100 * second), _record(3, 2, (100 - static) * second, static * second)]
    lines = tracer._format_cpu_time(tracer.compute_cpu_time(records))
    assert [line.split("(")[1][:3] for line in lines if "by the kernel's count" in line] == (["10%"] if said else [])


BURN = r"""
#include <pthread.h>
#include <sys/resource.h>
#include <unistd.h>
static void *burn(void *a) {
    struct rusage r;
    do getrusage(RUSAGE_THREAD, &r);
    while (r.ru_utime.tv_sec * 1000000L + r.ru_utime.tv_usec + r.ru_stime.tv_usec < 300000);
    return a;
}
int main(int argc, char **argv) {
    pthread_t t;
    if (argc < 2) { burn(0); return 0; }
    pthread_create(&t, 0, burn, 0);
    pthread_join(t, 0);
    _exit(0);
}
"""


@pytest.fixture(scope="module")
def built(tmp_path_factory):
    if CC is None:
        pytest.skip("no C compiler on PATH")
    where = tmp_path_factory.mktemp("missed")
    (where / "burn.c").write_text("#define _GNU_SOURCE\n" + BURN)
    hook = [CC, "-shared", "-fPIC", "-O2", "-o", str(where / "hook.so"), tracer._HOOK_C, "-ldl"]
    subprocess.run(hook, check=True)
    subprocess.run([CC, "-O2", "-o", str(where / "burn"), str(where / "burn.c"), "-lpthread"], check=True)
    static = [CC, "-O2", "-static", "-o", str(where / "static"), str(where / "burn.c"), "-lpthread"]
    subprocess.run(static, check=False, capture_output=True)
    return where


@pytest.mark.parametrize(
    ("command", "missed"),
    [
        ("./burn; true", False),
        ("./static; true", True),
        ("./burn threaded; true", False),
        ("x=$(i=0; while [ $i -lt 200000 ]; do i=$((i+1)); done); true", False),
    ],
    ids=["dynamic", "static", "threaded _exit", "a shell's fork"],
)
def test_what_the_hook_cannot_see_is_missed_and_said(built, command, missed):
    if "./static" in command and not (built / "static").exists():
        pytest.skip("no libc.a to link a static program with")
    log = built / "t.log"
    log.write_text("")
    env = {**os.environ, "LD_PRELOAD": str(built / "hook.so"), "BST_TRACE_LOG": str(log)}
    env.update(BST_TRACE_ELEMENT="e.bst", BST_TRACE_INVOCATION="7")
    before = resource.getrusage(resource.RUSAGE_CHILDREN)
    subprocess.run(["/bin/sh", "-c", command], env=env, cwd=built, check=True)
    after = resource.getrusage(resource.RUSAGE_CHILDREN)
    outside = (after.ru_utime + after.ru_stime - before.ru_utime - before.ru_stime) * 1e6
    log.write_text(log.read_text().replace(f" ppid={os.getpid()} ", " ppid=1 "))  # as in a sandbox
    recorded, kernel, lacking = _figures(tracer.load_records(str(log)))
    assert kernel == pytest.approx(outside, abs=20_000)  # the shell's own way out is past its END
    assert lacking == kernel - recorded
    assert (lacking > 0.6 * kernel) is missed, (recorded, kernel)

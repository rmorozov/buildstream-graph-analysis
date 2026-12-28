"""UX-3013: `bga doctor` names each system call the hook makes in the program it watches."""

import os
import pathlib
import re
import shutil
import subprocess

import pytest

from tools import bga_doctor
from tools.native_trace import prebuilt

REPO = pathlib.Path(__file__).resolve().parents[2]
HOOK = REPO / "tools" / "native_trace" / "hook.c"
CC = shutil.which("cc") or shutil.which("gcc")
needs_cc = pytest.mark.skipif(CC is None, reason="no C compiler on PATH")

#: The libc names the hook binds that make a call of the same name, and those that make none of their own.
CALLS = {"clock_gettime", "fstat", "getpid", "madvise", "mmap", "munmap", "readlink", "stat"}
NO_CALL = re.compile(r"_r_debug|_ITM_\w+|__\w+|_?(mem|str)\w+|dlerror|dlopen|dlsym|getenv|syscall|sysconf")

ACTOR = r"""
#include <linux/filter.h>
#include <linux/seccomp.h>
#include <stddef.h>
#include <sys/prctl.h>
#include <sys/syscall.h>
#include <sys/wait.h>
#include <unistd.h>
int main(int argc, char **argv) { /* kills on what the doctor says is made only with opens recorded, here and past an exec */
    int status = 1;
    if (argc > 1) { /* a program that starts under the filter, and its child */
        if (fork() == 0) _exit(0);
        wait(&status);
        return status;
    }
    static const int refused[] = {REFUSED};
    enum { N = sizeof(refused) / sizeof(refused[0]) };
    struct sock_filter f[2 * N + 2];
    int at = 0;
    f[at++] = (struct sock_filter)BPF_STMT(BPF_LD | BPF_W | BPF_ABS, offsetof(struct seccomp_data, nr));
    for (int i = 0; i < N; i++) {
        f[at++] = (struct sock_filter)BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, refused[i], 0, 1);
        f[at++] = (struct sock_filter)BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_KILL_PROCESS);
    }
    f[at++] = (struct sock_filter)BPF_STMT(BPF_RET | BPF_K, SECCOMP_RET_ALLOW);
    struct sock_fprog all = {(unsigned short)at, f};
    prctl(PR_SET_NO_NEW_PRIVS, 1, 0, 0, 0);
    if (prctl(PR_SET_SECCOMP, SECCOMP_MODE_FILTER, &all)) return 3;
    return execl(argv[0], argv[0], "started", (char *)0);
}
"""


def named():
    return {call for _who, calls in bga_doctor.HOOK_CALLS for call in calls.split()}


def test_every_raw_call_in_the_source_is_named():
    raw = set(re.findall(r"\bSYS_(\w+)", HOOK.read_text()))
    assert len(raw) > 15 and raw <= named(), sorted(raw - named())


@needs_cc
def test_every_libc_name_that_makes_a_call_is_named(tmp_path):
    subprocess.run(prebuilt.hook_argv([CC], str(tmp_path / "hook.so")), check=True)
    listing = subprocess.run(["nm", "-D", "-u", tmp_path / "hook.so"], capture_output=True, text=True, check=True)
    bound = {line.split()[-1].split("@")[0] for line in listing.stdout.splitlines()}
    calls = {name for name in bound if not NO_CALL.fullmatch(name)}
    assert calls <= CALLS, f"a libc name nobody judged: {sorted(calls - CALLS)}"
    assert calls <= named(), sorted(calls - named())


@needs_cc
def test_a_step_that_records_no_opens_makes_none_of_the_others(tmp_path):
    subprocess.run(prebuilt.hook_argv([CC], str(tmp_path / "hook.so")), check=True)
    refused = ", ".join(f"SYS_{call}" for call in bga_doctor.HOOK_CALLS[1][1].split())
    (tmp_path / "actor.c").write_text(ACTOR.replace("REFUSED}", f"{refused}}}"))
    subprocess.run([CC, "-o", tmp_path / "actor", tmp_path / "actor.c"], check=True)
    env = {k: v for k, v in os.environ.items() if not k.startswith("BST_TRACE")}
    assert subprocess.run([tmp_path / "actor"], env=env).returncode == 0, "the filter ends it with no hook at all"
    env |= {"LD_PRELOAD": str(tmp_path / "hook.so"), "BST_TRACE_LOG": str(tmp_path / "log")}
    assert subprocess.run([tmp_path / "actor"], env=env).returncode == 0
    log = (tmp_path / "log").read_text()
    assert log.count("START ") == 2 and "\nEND " in log


def test_the_doctor_prints_them():
    text = bga_doctor.format_text([bga_doctor.check_hook_calls()], None)
    assert "rt_sigprocmask" in text and "writev" in text and "exit 159" in text

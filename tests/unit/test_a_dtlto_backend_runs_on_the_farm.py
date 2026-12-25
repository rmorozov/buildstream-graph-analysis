"""UX-3180: a ThinLTO backend on the build farm, by the trexe beside the project's recc, on a seat of bga's lender.

`bga-token dtlto` over UX-3182's `Rig` (a real pool, controller and lender) with a stand-in trexe that runs the action it was
told, with that action's environment and no other, and a stand-in clang whose object names all it read. Both attack passes of
the row's design are inputs here. The books at the end and the bytes are the assertion.
"""

import contextlib
import json
import os
import pty
import random
import signal
import socket
import subprocess
import sys
import tempfile
import time

import pytest

from bga import disclosure
from tests import token_fault
from tests.unit.test_a_compile_on_the_farm_lends_its_token import (
    WRAPPER,
    Rig,
    _asks,
    _bench,
    _gone,
    _loan,
    _rows,
    balanced,
    until,
)
from tools.jobserver import controller, lender
from tools.jobserver.ledger import farm_line, summarize_farm
from tools.native_trace import bwrap_shim, prebuilt

pytestmark = pytest.mark.timeout(120)
#: `--no-wait` keeps the action beside its log; `--wait` runs it; `--cancel` marks it
TREXE = """#!{python} -SE
import json, os, subprocess, sys, time
log, env = {log!r}, os.environ
def say(what, **more):
    with open(log, "a") as out:
        out.write(json.dumps({{"what": what, "pid": os.getpid(), "t": time.monotonic(), **more}}) + "\\n")
argv, told = sys.argv[1:], {{}}
while argv and argv[0].startswith("--"):
    name, _, value = argv.pop(0)[2:].partition("=")
    told.setdefault(name, []).append(value)
os.makedirs(log + ".now", exist_ok=True)
open(log + ".now/" + str(os.getpid()), "w").close()
named = int(env.get("OP_LEN", "0"))
def run(op):
    act = json.load(open(op))
    cut = act["told"]
    where = op + ".d" + "/" + cut["working-dir"][0]
    os.makedirs(where)
    for path in cut["input-path"]:
        here, there = path.split(":")
        there = op + ".d" + there
        os.makedirs(os.path.dirname(there), exist_ok=True)
        with open(here, "rb") as a, open(there, "wb") as b:
            b.write(a.read())
    for path in cut["output-path"]:  # as a worker does
        os.makedirs(os.path.dirname(where + "/" + path), exist_ok=True)
    told_env = dict(one.split("=", 1) for one in cut["env"])
    rc = subprocess.run(act["argv"], cwd=where, env={{**told_env, "ON": "farm"}}, stderr=subprocess.DEVNULL).returncode
    if rc:
        return rc
    for path in cut["output-path"]:
        os.makedirs(os.path.dirname(told["d"][0] + "/" + path), exist_ok=True)
        with open(where + "/" + path, "rb") as a, open(told["d"][0] + "/" + path, "wb") as b:
            b.write(a.read())
    return 0
if "no-wait" in told:
    op = log + ".op" + str(os.getpid())
    say("submit", op=op, told=told, argv=argv)
    time.sleep(float(env.get("SUBMIT_S", "0")))
    json.dump({{"told": told, "argv": argv}}, open(op, "w"))
    if env.get("CACHED"):
        sys.exit(run(op))
    print((op + "#").ljust(named, "x") if named else op, flush=True)
    sys.exit(int(env.get("SUBMIT_CODE", "0")))
[op] = told["operation"]
assert not named or len(op) == named
op = op.partition("#")[0]
if "cancel" in told:
    say("cancel", op=op)
    time.sleep(float(env.get("CANCEL_S", "0")))
    say("cancelled", op=op)
    sys.exit(0)
say("wait", op=op, told=told)
time.sleep(float(env.get("FARM_S", "0")))
sys.exit(run(op) or int(env.get("WAIT_CODE", "0")))
"""
#: its object: each input's text, the flags, and every variable of the element a compiler or its wrapper may read
CLANG = """#!/bin/sh
echo "$$ ${{ON:-here}} start $(date +%s%N)" >>{log}.cc
flags=
while [ $# -gt 0 ]; do
    case $1 in
        -o) out=$2; shift ;;
        *.bc) in=$1 ;;
        *) flags="$flags $1" ;;
    esac
    shift
done
[ -n "$ON" ] || case $DEAF in child) (trap '' TERM; exec sleep "$HERE_S") & ;; itself) trap : TERM ;; stopped) kill -STOP $$ ;; esac
[ -n "$ON" ] || [ "${{HERE_S:-0}}" = 0 ] || sleep "$HERE_S"
if [ -n "$ALONE" ] && [ -z "$ON" ]; then for p in {log}.now/*; do kill -0 "${{p##*/}}" 2>/dev/null && exit 1; done; fi
if [ -n "$LATE" ] && [ -z "$ON" ]; then setsid sh -c 'sleep 0.6; echo late >"$0"' "$out" & fi
if [ -n "$ONCE" ] && [ -z "$ON" ] && mkdir {log}.once 2>/dev/null; then kill -"$ONCE" $$; exit 1; fi
[ -z "$TALKS" ] || echo compiling
[ -n "$ON" ] && [ -n "$EMPTY" ] && : >"$out" || {{ cat "$in"; echo "$flags|$CCC_OVERRIDE_OPTIONS|$EXTRA_CFLAGS|$ODD"; }} >"$out"
echo "$$ ${{ON:-here}} end $(date +%s%N)" >>{log}.cc
[ -z "$ON" ] || exit "${{FARM_CC:-0}}"
"""


@pytest.fixture(scope="module")
def token():
    helper = token_fault.build_helper()
    assert helper, "this tree's token.c did not build"
    return helper


#: `NO_FORK=,3,4,`: the distributor's third and fourth fork fail, as at pids.max; `DIES`: it is KILLed just after it reaped a copy
FAULTS = """#include <errno.h>
#include <signal.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <sys/types.h>
#include <sys/wait.h>
#include <unistd.h>
pid_t __real_fork(void), __real_waitpid(pid_t, int *, int);
int __real_kill(pid_t, int), __real_waitid(idtype_t, id_t, siginfo_t *, int);
int __wrap_waitid(idtype_t type, id_t id, siginfo_t *info, int options) {
    if (!getenv("NO_WAITID")) return __real_waitid(type, id, info, options);
    errno = EPERM;
    return -1;
}
pid_t __wrap_fork(void) {
    static int nth;
    char one[16];
    snprintf(one, sizeof one, ",%d,", ++nth);
    if (!getenv("NO_FORK") || !strstr(getenv("NO_FORK"), one)) return __real_fork();
    errno = EAGAIN;
    return -1;
}
int __wrap_kill(pid_t pid, int sig) {
    if (pid < 0 && __real_kill(-pid, 0) != 0) fprintf(stderr, "a signal to a group whose pid is free\\n");
    return __real_kill(pid, sig);
}
pid_t __wrap_waitpid(pid_t pid, int *status, int options) {
    int copy = pid > 0 && getpgid(pid) == pid;
    pid = __real_waitpid(pid, status, options);
    if (copy && getenv("DIES")) raise(SIGKILL);
    return pid;
}
"""


@pytest.fixture(scope="module")
def faulty(tmp_path_factory):
    """This tree's client with four of libc's calls behind `FAULTS`, as no limit on processes binds root, and a trap on a read
    past a table."""
    at = tmp_path_factory.mktemp("faulty")
    (at / "faults.c").write_text(FAULTS)
    wrap = [f"-Wl,--wrap={name}" for name in ("fork", "kill", "waitpid", "waitid")]
    argv = [*prebuilt.token_argv(prebuilt.compiler()[0], str(at / "bga-token")), str(at / "faults.c"), *wrap]
    argv += ["-fsanitize=bounds", "-fsanitize-undefined-trap-on-error"]
    assert subprocess.run(argv).returncode == 0
    return str(at / "bga-token")


class Link(Rig):
    """`Rig` with a link of `jobs` backends in a build directory of its own."""

    def __init__(self, tmp, token, **kwargs):
        super().__init__(tmp, token, **kwargs)
        self.build, self.trexes = tmp / "build", tmp / "trexe.log"
        for name, script in (("trexe", TREXE), ("clang", CLANG)):
            (tmp / "bin" / name).write_text(script.format(python=sys.executable, log=str(self.trexes)))
            (tmp / "bin" / name).chmod(0o755)
        self.trexes.touch()

    def env(self, **more):
        """An element's: what the caller has of its own is not this test's."""
        env = super().env(
            **{"PATH": f"{self.tmp}/bin:/usr/bin:/bin", "BST_TRACE_JOBSERVER_LEDGER": self.ledger, **more}
        )
        kept = {
            "PATH",
            "HOME",
            "MAKEFLAGS",
            "BGA_LEND",
            "BGA_TOKEN",
            "BST_TRACE_ELEMENT",
            "BST_TRACE_JOBSERVER_LEDGER",
            *more,
        }
        return {name: value for name, value in env.items() if name in kept}

    def left(self):
        """What the link started and is still there, whoever its parent is: its environment names this test."""
        mine = []
        for pid in filter(str.isdigit, os.listdir("/proc")):
            with contextlib.suppress(OSError), open(f"/proc/{pid}/environ", "rb") as said:
                if f"HOME={self.tmp}".encode() in said.read().split(b"\0"):
                    mine.append(int(pid))
        return mine

    def job_file(self, jobs, args=("-c", "-O2"), clang=None, common=(), **more):
        self.build.mkdir(exist_ok=True)
        (self.build / "sub").mkdir(exist_ok=True)
        rows = []
        for k in range(jobs):
            (self.build / f"m{k}.bc").write_text(f"module {k}\n")
            out = [f"sub/x.{k}.o"]
            rows.append({"args": [f"m{k}.bc", "-o", *out], "inputs": [f"m{k}.bc"], "outputs": out} | more)
        args = [clang or str(self.tmp / "bin" / "clang"), *args]
        common = {"linker_output": "x.so", "args": args, "inputs": [], **dict(common)}
        path = self.tmp / "jobs.json"
        path.write_text(json.dumps({"common": common, "jobs": rows}))
        return str(path)

    def link(self, jobs=4, *options, slots=1, file=None, **env):
        env = {"RECC_SERVER": "http://farm:1", "RECC_FALLBACK_TO_LOCAL": "1", **env}
        file = file or self.job_file(jobs)
        argv = [self.token, "dtlto", f"--slots={slots}", *options, file]
        with open(self.tmp / "err", "a") as err:
            one = subprocess.Popen(argv, env=self.env(**env), cwd=self.build, stderr=err, start_new_session=True)
        self.clients.append(one)
        return one

    def err(self):
        return (self.tmp / "err").read_text()

    def calls(self, *what):
        return [row for row in _rows(self.trexes) if row["what"] in what]

    def compiled(self, on):
        """Its starts there."""
        with contextlib.suppress(FileNotFoundError):
            lines = [line.split() for line in open(f"{self.trexes}.cc")]
            return [pid for pid, where, what, _ in lines if where == on and what == "start"]
        return []

    def objects(self):
        return {path.name: path.read_text() for path in sorted((self.build / "sub").iterdir())}

    def leftover(self):
        return [name for name in os.listdir(self.build) if "bga" in name]


@pytest.fixture
def rig(tmp_path, token, monkeypatch):
    monkeypatch.setattr(controller, "JOBSERVER_POOL_INTERVAL_S", 0.05)
    monkeypatch.setattr(lender, "CALM_TICKS", (10**9,) * 2)
    monkeypatch.setattr(lender, "STRAINED_TICKS", 10**9)
    made = []

    def make(**kwargs):
        made.append(Link(tmp_path, token, **kwargs))
        return made[-1]

    yield make
    for one in made:
        if one.pool.stopped is None:
            one.stop()


def expected(jobs, flags=" -c -O2", variables="||"):
    return {f"x.{k}.o": f"module {k}\n{flags}|{variables}\n" for k in range(jobs)}


def seats_closed(r):
    assert until(lambda: len(r.rows("seat")) == len(r.rows("seat_end"))), r.rows("seat", "seat_end")
    return balanced(r.stop())


def test_each_backend_runs_on_the_farm_and_the_link_reads_what_it_would_have_made(rig):
    r = rig()
    r.take(3)  # one slot, and no token to be had: a wait takes neither
    assert r.link(6, FARM_S="0.3", HERE_S="9").wait(30) == 0, r.err()
    assert r.objects() == expected(6) and not r.leftover() and not r.err()
    assert len(r.calls("submit")) == len(r.rows("seat")) == 6 and len(r.compiled("farm")) >= 5
    assert max(row["out"] for row in r.rows("seat")) >= 3, "the next one is sent while the first waits"
    r.give(3)
    assert seats_closed(r)


@pytest.mark.parametrize("talks", ["", "1"])
def test_a_result_the_farm_had_needs_no_wait(rig, talks):
    """trexe hands on what a cached action printed, where it would name an operation."""
    r = rig()
    assert r.link(3, CACHED="1", TALKS=talks).wait(30) == 0
    assert r.objects() == expected(3) and not r.calls("wait", "cancel") and not r.compiled("here")
    assert seats_closed(r)


def test_a_seat_ends_with_its_backend_and_not_with_the_link(rig):
    r = rig(farm=1)
    r.take(3)
    assert r.link(8, FARM_S="0.05", HERE_S="0.4").wait(30) == 0
    assert len(r.rows("seat")) >= 2, "one seat, used again"
    r.give(3)
    assert seats_closed(r)


# What the farm is told


def test_every_input_is_sent_from_where_lld_names_it(rig):
    r = rig()
    file = r.job_file(1, common={"inputs": ["all.idx"]}.items(), inputs=["m0.bc", str(r.tmp / "far.idx")])
    for path in (r.build / "all.idx", r.tmp / "far.idx"):
        path.write_text("index\n")
    assert r.link(1, file=file, CACHED="1").wait(30) == 0 and not r.err()
    [sent] = r.calls("submit")
    here = [f"{r.build}/all.idx", f"{r.build}/m0.bc", f"{r.tmp}/far.idx"]
    names = ["all.idx", "m0.bc", f"{r.tmp}/far.idx"]
    assert sent["told"]["input-path"] == [f"{name}:{path}" for name, path in zip(names, here, strict=True)]


def test_bgas_own_recc_is_passed_by(rig):
    r = rig()
    assert r.link(1, CACHED="1", PATH=f"{WRAPPER.parent}:{r.tmp}/bin:/usr/bin:/bin").wait(30) == 0
    assert len(r.calls("submit")) == 1 and not r.err()


def test_a_wait_is_not_bounded_by_what_bounds_one_answer(rig):
    r = rig()
    assert r.link(1, FARM_S="0.1", HERE_S="9", RECC_REQUEST_TIMEOUT="5", RECC_RETRY_LIMIT="3").wait(30) == 0
    [sent], [waited] = r.calls("submit"), r.calls("wait")
    assert sent["told"]["request-timeout"] == ["5"] and "request-timeout" not in waited["told"]
    assert waited["told"]["retry-limit"] == ["3"]


@pytest.mark.parametrize(
    "value",
    ["", "=", "a=b=c", "two\nlines", " spaced ", "--env=X=1", "x" * 100_000, "'\"$(id)`\\", "é—𝄞"],
    ids=lambda v: repr(v)[:12],
)
def test_the_elements_environment_reaches_the_compiler_exactly(rig, value):
    """Attacks 1 and 9: a list of names misses what a compiler's wrapper reads."""
    r, names = rig(), ("CCC_OVERRIDE_OPTIONS", "EXTRA_CFLAGS", "ODD")
    said = [value, value, value and f"{value}."]
    assert r.link(1, CACHED="1", **dict(zip(names, said, strict=True))).wait(30) == 0
    [sent] = r.calls("submit")
    assert {f"{name}={one}" for name, one in zip(names, said, strict=True)} <= set(sent["told"]["env"])
    assert r.objects() == expected(1, variables="|".join(said))


def test_what_names_this_hosts_pool_is_not_sent(rig):
    r = rig()
    hook = os.path.dirname(r.token)
    preload = bwrap_shim.preload_list(f"{hook}/hook.so libdl.so.2", hook, gated=True)
    more = {"BST_TRACE_LOG": "/x", "MAKELEVEL": "1", "RECC_VERBOSE": "1", "KEPT": "1"}
    assert r.link(1, LD_PRELOAD=preload, **more).wait(30) == 0
    [sent] = r.calls("submit")
    names = {one.partition("=")[0] for one in sent["told"]["env"]}
    assert {"KEPT", "PATH", "HOME"} <= names
    assert not [one for one in names if one.startswith(("BGA_", "BST_TRACE_", "RECC_", "MAKE", "LD_PRELOAD"))]


ODD_WORDS = {
    "not UTF-8": [b"ODD=\xff\xfe"],
    "half a letter": [b"ODD=a\xc3"],
    "a surrogate": [b"ODD=\xed\xa0\x80"],
    "too long for one argument": [b"ODD=" + b"x" * 131_065],
    "named twice": [b"ODD=1", b"ODD=2"],
    "no name": [b"=x=1"],
    "no value": [b"ODD"],
}
EXECS = "import ctypes, sys; a = eval(sys.argv[1]); v = lambda w: (ctypes.c_char_p * (len(w) + 1))(*w, None)\n"
EXECS += "ctypes.CDLL(None).execve(a[0][0], v(a[0]), v(a[1])); sys.exit(99)"


@pytest.mark.parametrize("words", ODD_WORDS)
def test_a_variable_trexe_cannot_be_told_exactly_keeps_the_link_here(rig, words):
    r = rig()
    file = r.job_file(2)
    env = r.env(RECC_SERVER="http://farm:1", RECC_FALLBACK_TO_LOCAL="1")
    bare = [f"{name}={value}".encode() for name, value in env.items()]
    argv = [one.encode() for one in (r.token, "dtlto", file)]
    script = r.tmp / "execs"  # an environment no `subprocess` would build
    script.write_text(EXECS.replace("eval(sys.argv[1])", repr((argv, bare + ODD_WORDS[words]))))
    done = subprocess.run([sys.executable, script], cwd=r.build, stderr=subprocess.PIPE, timeout=30)
    assert done.returncode == 0, done.stderr
    assert done.stderr.count(b"are compiled here, not by the farm: ") == 1
    assert set(os.listdir(r.build / "sub")) == set(expected(2)) and not r.calls("submit") and not r.leftover()


def _words(text):
    return text.split()


#: every name of recc's that the link may go with, and what trexe is told
TOLD = {
    "SERVER": ["--remote=http://v"],
    "INSTANCE": ["--instance=v"],
    "CAS_SERVER": ["--cas-remote=http://v", "--ac-remote=http://v"],
    "ACTION_CACHE_SERVER": ["--ac-remote=http://v", "--cas-remote=http://v"],
    "CAS_INSTANCE": ["--cas-instance=v", "--ac-instance=v"],
    "ACTION_CACHE_INSTANCE": ["--ac-instance=v", "--cas-instance=v"],
    "SERVER_CERT": ["--server-cert=v"],
    "CLIENT_KEY": ["--client-key=v"],
    "CLIENT_CERT": ["--client-cert=v"],
    "ACCESS_TOKEN_PATH": ["--access-token=v"],
    "RETRY_LIMIT": ["--retry-limit=v"],
    "RETRY_DELAY": ["--retry-delay=v"],
    "REQUEST_TIMEOUT": ["--request-timeout=v"],
    "MIN_THROUGHPUT": ["--min-throughput=v"],
    "KEEPALIVE_TIME": ["--keepalive-time=v"],
    "ACTION_SALT": ["--salt=v"],
    "CAS_DIGEST_FUNCTION": ["--digest-function=v"],
    "REMOTE_PLATFORM_ISA": ["--platform-properties=ISA=v"],
}
QUIET = _words("""CONFIG_DIRECTORY LINK PROJECT_ROOT DEPS_GLOBAL_PATHS NO_PATH_REWRITE PRESERVE_ENV CACHE_UPLOAD_LOCAL_BUILD USE_JOBSERVER
MAX_THREADS VERBOSE LOG_LEVEL LOG_DIRECTORY LOG_STDERR_DIRECTORY LOG_PROGRESS ENABLE_METRICS METRICS_FILE METRICS_UDP_SERVER
METRICS_TAG_a STATSD_FORMAT""")


def _options(sent):
    return sorted(f"--{name}={value}" for name, values in sent["told"].items() for value in values
                  if name not in ("env", "d", "no-wait", "working-dir", "input-path", "output-path"))  # fmt: skip


@pytest.mark.parametrize("name", [*TOLD, "quiet", "pairs", "properties", "empty", "schemes"])
def test_a_setting_of_reccs_is_trexes_option(rig, faulty, name):
    more, told = {name: "v"}, ["--remote=http://farm:1", *TOLD.get(name, [])]
    if name == "SERVER":
        told = TOLD[name]
    elif name == "quiet":
        more = dict.fromkeys(QUIET, "v")
    elif name == "pairs":  # each names its own
        more = {"CAS_SERVER": "a", "ACTION_CACHE_SERVER": "b", "CAS_INSTANCE": "c", "ACTION_CACHE_INSTANCE": "d"}
        told += ["--cas-remote=http://a", "--ac-remote=http://b", "--cas-instance=c", "--ac-instance=d"]
    elif name == "properties":
        more = {"REMOTE_PLATFORM_ISA": "x=1", "REMOTE_PLATFORM_OS": ""}
        told += ["--platform-properties=ISA=x=1,OS="]
    elif name == "empty":  # off, whatever it is
        more = {"CACHE_ONLY": "", "INSTANCE": "", "SKIP_CACHE": "", "ACTION_CACHE_SERVER": "", "CAS_SERVER": "a"}
        told += ["--cas-remote=http://a", "--ac-remote=http://a"]
    elif name == "schemes":  # recc adds one where there is none of its three
        more = {"SERVER": "h:1", "CAS_SERVER": "https://a", "ACTION_CACHE_SERVER": "unix:/b"}
        told = ["--remote=http://h:1", "--cas-remote=https://a", "--ac-remote=unix:/b"]
    r = rig()
    r.token = faulty
    assert r.link(1, CACHED="1", **{f"RECC_{one}": value for one, value in more.items()}).wait(30) == 0
    [sent] = r.calls("submit")
    assert _options(sent) == sorted(told) and not r.err()


#: attack 6 and the rest of recc's own list: each changes the action, or runs it here
REFUSED = _words("""CACHE_ONLY COMPILE_CACHE_ONLY RUNNER_COMMAND VERIFY PASSTHROUGH NO_EXECUTE INVALID_INPUT_PATHS_REGEX SKIP_CACHE
ACTION_UNCACHEABLE REMOTE_ENV_CCC_OVERRIDE_OPTIONS COMPILE_REMOTE_PLATFORM_ISA PREFIX_MAP WORKING_DIR_PREFIX DEPS_OVERRIDE
OUTPUT_FILES_OVERRIDE SERVER_SSL SERVER_AUTH_GOOGLEAPI USE_LOCALCAS A_NAME_OF_NEXT_YEAR SERVER_ CAS""")


@pytest.mark.parametrize("name", [*REFUSED, "platform with a comma", "empty instance"])
def test_a_setting_trexe_has_no_option_for_keeps_the_link_here(rig, name):
    more = {
        "platform with a comma": {"REMOTE_PLATFORM_a": "1,b=2"},
        "empty instance": {"INSTANCE": "x", "CAS_INSTANCE": ""},
    }.get(name, {name: "1"})
    _stays(rig(), f"RECC_{[*more][-1]}", **{f"RECC_{one}": value for one, value in more.items()})


def _stays(r, why, jobs=3, file=None, **env):
    """The link is compiled here, `why` is said once, and nobody hears of a farm."""
    began = os.listdir(r.build) if r.build.exists() else None
    assert r.link(jobs, file=file, **env).wait(30) == 0, r.err()
    assert r.err() == f"bga: dtlto: this link's backends are compiled here, not by the farm: {why}\n"
    assert not r.calls("submit") and not r.rows("seat") and len(r.compiled("here")) == jobs and not r.leftover()
    assert began is None or len(os.listdir(r.build)) == len(began)
    assert balanced(r.stop())


@pytest.mark.parametrize("where", ["usr/../etc/recc", ".recc", "conf", "build/recc"])
def test_a_recc_conf_anywhere_recc_looks_keeps_the_link_here(rig, where):
    """Attack 8."""
    r = rig()
    (r.tmp / "usr" / "bin").mkdir(parents=True)
    for name in ("recc", "trexe"):
        (r.tmp / "bin" / name).rename(r.tmp / "usr" / "bin" / name)
    (r.tmp / "bin" / "recc").symlink_to("../usr/bin/recc")
    file = r.job_file(3)
    (r.tmp / where).mkdir(parents=True)
    (r.tmp / where / "recc.conf").write_text("remote_env_CCC_OVERRIDE_OPTIONS=# O0\n")
    why = {"usr/../etc/recc": f"{r.tmp}/usr/bin/../../etc/recc", ".recc": f"{r.tmp}/.recc", "conf": f"{r.tmp}/conf"}
    _stays(r, f"{why.get(where, './recc')}/recc.conf", file=file, RECC_CONFIG_DIRECTORY=str(r.tmp / "conf"))


@pytest.mark.parametrize(
    ("args", "why"),
    [
        (["-gsplit-dwarf"], "-gsplit-dwarf"),
        (["-fsave-optimization-record"], "-fsave-optimization-record"),
        (["-fstack-usage"], "-fstack-usage"),
        (["-save-stats"], "-save-stats"),
        (["-fbasic-block-sections=list=F"], "-fbasic-block-sections=list=F"),
        (["-march=native"], "-march=native"),
        (["@file"], "@file"),
        (["-mllvm", "-stats"], "-mllvm"),
        (["-no-pgo-warn-mismatch"], "-no-pgo-warn-mismatch"),
    ],
    ids=lambda value: value if isinstance(value, str) else "",
)
def test_a_flag_lld_does_not_write_keeps_the_link_here(rig, args, why):
    """Attack 5: it may write or read a file that nobody sends."""
    r = rig()
    _stays(r, why, file=r.job_file(3, ["-c", *args]))


def test_the_flags_lld_writes_go_to_the_farm(rig):
    r = rig()
    args = _words(
        "-c --target=x86_64-linux-gnu -O3 -faddrsig -ffunction-sections -fdata-sections -fpic -march=x86-64-v3"
    )
    args += ["-Wno-unused-command-line-argument", "-mllvm", "-no-pgo-warn-mismatch", "-fprofile-sample-use=p"]
    assert r.link(2, file=r.job_file(2, args), CACHED="1").wait(30) == 0
    assert len(r.calls("submit")) == 2 and r.objects() == expected(2, flags=" " + " ".join(args))


@pytest.mark.parametrize(
    ("more", "why"),
    [
        ({"outputs": ["/abs/x.o"]}, "/abs/x.o"),
        ({"outputs": ["../x.o"]}, "../x.o"),
        ({"inputs": ["a:b"]}, "a:b"),
        ({"outputs": ["other.o"]}, "a backend whose command does not name its output"),
        ({"outputs": []}, "a backend whose command does not name its output"),
    ],
    ids=["absolute", "above", "colon", "not named", "none"],
)
def test_a_file_trexe_cannot_be_told_keeps_the_link_here(rig, more, why):
    r = rig()
    _stays(r, why, file=r.job_file(3, **more))


def test_a_colon_in_what_every_backend_reads_keeps_the_link_here(rig):
    r = rig()
    _stays(r, "a:b", file=r.job_file(3, common={"inputs": ["a:b"]}.items()))


def test_a_colon_in_the_build_directory_keeps_the_link_here(rig):
    r = rig()
    r.build = r.tmp / "a:b"
    _stays(r, "no directory for the farm's files here", file=r.job_file(3))


def test_an_output_on_another_filesystem_keeps_the_link_here(rig):
    """A file is lld's by a rename, and that one would fail."""
    r = rig()
    file = r.job_file(3)
    home = os.stat(r.build).st_dev
    there = next(path for path in ("/dev/shm", "/run", "/tmp", "/var/tmp") if os.stat(path).st_dev != home)
    with tempfile.TemporaryDirectory(dir=there) as far:
        (r.build / "sub").rmdir()
        (r.build / "sub").symlink_to(far)
        _stays(r, "sub/x.0.o is on another filesystem", file=file)
        assert r.objects() == expected(3)


@pytest.mark.parametrize("lacks", ["recc", "trexe", "RECC_SERVER", "RECC_FALLBACK_TO_LOCAL", "another preload"])
def test_a_link_without_what_the_farm_needs_is_compiled_here(rig, lacks):
    r = rig()
    why = {"recc": "no recc on PATH", "trexe": "no trexe beside recc", "another preload": "LD_PRELOAD"}.get(
        lacks, f"no {lacks}"
    )
    if lacks in ("recc", "trexe"):
        (r.tmp / "bin" / lacks).unlink()
    env = (
        {"LD_PRELOAD": "/usr/lib/libother.so"} if lacks == "another preload" else {lacks: None} if "_" in lacks else {}
    )
    if lacks == "recc":
        env = {"PATH": f"{r.tmp}/bin:/usr/bin:/bin"}
    _stays_with_noise(r, why, env)


def _stays_with_noise(r, why, env):
    """ld.so has its own word on a preload that is not there."""
    assert r.link(2, **env).wait(30) == 0
    assert r.err().count(f"not by the farm: {why}\n") == 1 and r.objects() == expected(2) and not r.calls("submit")


# Bad ends


@pytest.mark.parametrize(
    "how",
    [
        {"FARM_CC": "1"},
        {"WAIT_CODE": "130"},
        {"WAIT_CODE": "101"},
        {"EMPTY": "1"},
        {"EMPTY": "1", "CACHED": "1"},
        {"SUBMIT_CODE": "1"},
    ],
    ids=lambda how: "-".join(f"{name}={value}" for name, value in how.items()),
)
def test_a_bad_end_is_compiled_here_and_the_link_sends_no_more(rig, how):
    """Attacks 4 and 13: the farm has no such compiler, or cancels; and an empty object at exit 0."""
    r = rig()
    r.take(3)
    assert r.link(6, **how).wait(30) == 0, r.err()
    assert r.objects() == expected(6) and not r.leftover()
    assert r.err().count("with no good result") == 1
    sent = len(r.calls("submit"))
    assert sent < 6 and len(r.compiled("here")) == 6
    assert until(lambda: len(r.rows("seat_end")) == sent)
    bad = [row for row in r.rows("seat_end") if row.get("bad")]
    waited = {row["op"] for row in r.calls("wait")}
    assert {row["op"] for row in r.calls("cancelled")} >= waited, "a wait that broke says nothing of its action"
    assert bad and summarize_farm(r.ledger)["seats_bad"] == len(bad)
    r.give(3)
    assert seats_closed(r)


def test_a_backend_that_fails_here_too_fails_the_link(rig):
    r = rig()
    (r.tmp / "bin" / "clang").write_text("#!/bin/sh\nexit 1\n")
    assert r.link(3).wait(30) == 1
    assert not r.leftover() and seats_closed(r)


@pytest.mark.parametrize("how", ["KILL", "0"], ids=["killed", "exit 1"])
def test_a_copy_that_fails_ends_the_farms_wait_and_is_compiled_here_once_more(rig, how):
    """Not the farm's bad end, and not the link's: the host's memory, or its disk."""
    r = rig()
    began = time.monotonic()
    assert r.link(3, ONCE=how, FARM_S="60").wait(30) == 0, r.err()
    assert time.monotonic() - began < 20 and r.objects() == expected(3) and len(r.compiled("here")) == 4
    assert "no good result" not in r.err() and not [row for row in r.rows("seat_end") if row.get("bad")]
    assert {row["op"] for row in r.calls("cancelled")} == {row["op"] for row in r.calls("submit")}
    assert not r.leftover() and seats_closed(r)


def test_a_copy_that_fails_after_the_farm_did_is_compiled_here_once_more(rig):
    r = rig()
    assert r.link(1, FARM_S="0.1", FARM_CC="1", HERE_S="0.8", ONCE="KILL").wait(30) == 0, r.err()
    assert r.objects() == expected(1) and len(r.compiled("here")) == 2
    assert r.err().count("with no good result") == 1 and not r.leftover() and seats_closed(r)


def test_a_backend_whose_copy_fails_too_fails_the_link(rig):
    r = rig()
    clang = r.tmp / "bin" / "clang"
    clang.write_text(clang.read_text().replace("flags=\n", '[ -n "$ON" ] || exit 1\nflags=\n', 1))
    assert r.link(1, FARM_S="60").wait(30) == 1
    assert len(r.compiled("here")) == 2 and not r.leftover() and seats_closed(r)


@pytest.mark.parametrize("jobs", [1, 3], ids=["the copy", "another backend"])
def test_what_fails_here_beside_the_farms_clients_runs_again_without_them(rig, jobs):
    """Their threads count in the same pids.max: such a failure is the link's only once none of them lives."""
    r = rig(farm=1)
    r.take(3)
    assert r.link(jobs, ALONE="1", FARM_S="60", HERE_S="0.3").wait(30) == 0, r.err()
    assert r.objects() == expected(jobs) and len(r.compiled("here")) == jobs + 1
    assert len(r.calls("submit")) == len(r.calls("cancelled")) == 1
    assert r.err().count("ends its clients of the farm") == 1
    r.give(3)
    assert not r.leftover() and seats_closed(r)


def test_the_other_copies_go_on_when_one_fails(rig):
    r = rig()
    link = r.link(2, slots=2, FARM_S="60", HERE_S="0.8")
    assert until(lambda: len(r.compiled("here")) == 2)
    os.kill(int(r.compiled("here")[0]), signal.SIGKILL)
    assert link.wait(30) == 0, r.err()
    assert r.objects() == expected(2) and len(r.compiled("here")) == 3
    assert not r.leftover() and seats_closed(r)


def test_a_client_that_starts_beside_a_backend_counts_too(rig):
    r = rig(farm=1)
    r.take(3)
    env = {"ALONE": "1", "FARM_S": "60", "HERE_S": "0.6"}
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as other:
        other.connect(r.env()["BGA_LEND"])
        other.send(b"Tother.bst\t")
        while (said := other.recv(1)) == b"a":
            pass
        assert said == b"g"
        link = r.link(2, **env)
        assert until(lambda: r.compiled("here"))
    assert until(lambda: r.rows("seat_end"))
    r.give(1)
    assert link.wait(30) == 0, r.err()
    assert r.objects() == expected(2) and len(r.calls("submit")) == 1 and len(r.compiled("here")) == 3
    r.give(2)
    assert seats_closed(r)


@pytest.mark.parametrize(
    ("env", "tries"), [({"RECC_SERVER": None}, 1), ({"BGA_LEND": "nobody"}, 2)], ids=["no farm", "the janitor alone"]
)
def test_an_error_is_tried_again_only_beside_a_process_of_the_farms(rig, env, tries):
    """The janitor is one: it can be what a pids.max has too many."""
    r = rig()
    (r.tmp / "bin" / "clang").write_text(f'#!/bin/sh\necho "1 here start 0" >>{r.trexes}.cc\nexit 1\n')
    assert r.link(1, **env).wait(30) == 1
    assert len(r.compiled("here")) == tries


def _clang_first(r, line):
    clang = r.tmp / "bin" / "clang"
    clang.write_text(clang.read_text().replace('[ -n "$ON" ] || case $DEAF', line + '\n[ -n "$ON" ] || case $DEAF', 1))


def test_a_real_error_ends_the_link_before_what_came_back_is_compiled(rig):
    r = rig()
    r.take(3)
    here = r.tmp / "here"
    _clang_first(r, f'if [ -n "$ON" ]; then [ $in = m0.bc ] || sleep 30; sleep 0.8; else echo $in >>{here}; fi')
    _clang_first(r, "[ $in != m0.bc ] || exit 1")
    assert r.link(8, HERE_S="0.5").wait(30) == 1
    tried = here.read_text().split()
    assert tried[-2:] == ["m0.bc"] * 2 and len(tried) < 6 and len(r.calls("submit")) > 2
    r.give(3)
    assert not r.leftover() and seats_closed(r)


def test_a_backend_that_a_signal_ended_runs_again_and_nothing_it_left_writes(rig):
    """The memory the farm's clients hold may be why: with all seats out too, it is in a group, and that ends with it."""
    r = rig(farm=1)
    r.take(3)
    late = r.tmp / "late"
    _clang_first(
        r,
        f'if [ -z "$ON" ] && mkdir {r.tmp}/first 2>/dev/null; then (sleep 1; : >{late}; : >"$out") & kill -KILL $$; fi',
    )
    assert r.link(4, FARM_S="60", HERE_S="0.6").wait(30) == 0, r.err()
    assert r.objects() == expected(4) and not late.exists() and len(r.compiled("here")) == 5
    r.give(3)
    assert not r.leftover() and seats_closed(r)


def test_a_sandbox_that_refuses_waitid_keeps_the_link_here(rig, faulty):
    """The janitor would hear of no group's end, and KILL whoever has the pid later."""
    r = rig()
    r.token = faulty
    _stays_with_noise(r, "waitid is refused here", {"NO_WAITID": "1"})


@pytest.mark.parametrize("what", ["writes to", "reads"])
def test_a_terminal_does_not_stop_a_copy_that_uses_it(rig, what):
    r = rig()
    if what == "reads":  # its first try
        _clang_first(r, f'[ -n "$ON" ] || [ -e {r.tmp}/read ] || {{ : >{r.tmp}/read; read x </dev/tty || exit 1; }}')
    env = r.env(RECC_SERVER="http://farm:1", RECC_FALLBACK_TO_LOCAL="1", TALKS="1", FARM_S="60")
    script = f"stty tostop; {r.token} dtlto --slots=1 {r.job_file(1)}"
    ours, its = pty.openpty()
    link = subprocess.Popen(
        ["setsid", "-c", "sh", "-c", script], env=env, cwd=r.build, stdin=its, stdout=its, stderr=its
    )
    r.clients.append(link)
    ended = until(lambda: link.poll() is not None, 10)
    if not ended:
        for one in r.left():
            os.kill(one, signal.SIGKILL)
    os.close(ours)
    os.close(its)
    assert ended and link.returncode == 0 and r.objects() == expected(1) and seats_closed(r)


def test_a_term_while_the_link_leaves_the_farm_gives_a_copy_its_time(rig):
    r = rig()
    cleaned = r.tmp / "cleaned"
    _clang_first(
        r,
        f"[ -n \"$ON\" ] || {{ [ $in = m0.bc ] || {{ sleep 0.2; exit 1; }}; "
        f"trap 'sleep 0.3; : >{cleaned}; exit 1' TERM; sleep 30 & wait; }}",
    )
    link = r.link(2, slots=2, FARM_S="60")
    assert until(lambda: "ends its clients" in r.err())
    time.sleep(2.3)
    link.terminate()
    assert link.wait(30) == -signal.SIGTERM and cleaned.exists()
    assert not r.leftover() and seats_closed(r)


@pytest.mark.parametrize(
    ("nth", "jobs", "here"),
    [(",3,", 1, 1), (",4,", 1, 1), (",4,", 2, 2), (",2,", 1, 1), (",5,", 1, 1)],
    ids=["the wait", "the copy", "a submission", "the first submission", "a cancellation"],
)
def test_a_fork_that_fails_beside_the_farms_processes_does_not_end_the_link(rig, faulty, nth, jobs, here):
    """The first is the janitor's; each backend is then a submission and a wait."""
    r = rig()
    r.take(3)
    r.token = faulty
    assert r.link(jobs, NO_FORK=nth, FARM_S="60").wait(30) == 0, r.err()
    assert r.err().count("cannot fork") == 1 and r.objects() == expected(jobs) and len(r.compiled("here")) == here
    lost = r.err().count("is not cancelled")
    assert lost == (nth == ",5,") and len(r.calls("cancelled")) == len(r.calls("submit")) - lost
    r.give(3)
    assert not r.leftover() and seats_closed(r)


def test_a_fork_that_fails_with_nothing_of_the_farms_left_ends_the_link(rig, faulty):
    r = rig()
    r.token = faulty
    assert r.link(1, NO_FORK=",2,3,").wait(30) == 1
    assert r.err().count("cannot fork") == 2 and not r.leftover() and seats_closed(r)


@pytest.mark.parametrize("length", [256, 131_059, 131_060])
def test_an_operations_name_of_any_length_is_used_whole_or_said(rig, length):
    """The longest is what one argument of trexe's holds."""
    r = rig()
    assert r.link(1, FARM_S="60", OP_LEN=str(length)).wait(30) == 0
    fits = length < 131_060
    assert len(r.calls("cancelled")) == fits and r.objects() == expected(1)
    assert ("the name of its operation is too long" in r.err()) is not fits and seats_closed(r)


def test_a_submission_with_no_file_for_its_answer_is_no_bad_end(rig):
    """This host's fault: that backend is compiled here, and the link sends the next ones."""
    r = rig()
    r.take(3)
    link = r.link(6, FARM_S="0.3", SUBMIT_S="0.5")
    assert until(lambda: r.calls("submit"))
    (r.build / r.leftover()[0]).rename(r.tmp / "gone")
    assert link.wait(30) == 0, r.err()
    assert r.objects() == expected(6) and "no good result" not in r.err() and len(r.compiled("here")) >= 5
    r.give(3)
    assert seats_closed(r)


@pytest.mark.parametrize(("limit", "jobs"), [(12, 9), (16, 20)])
def test_seats_leave_descriptors_for_the_books(rig, limit, jobs):
    """A release that no row can name keeps its token, and the link ends with 1."""
    r = rig()
    env = {"RECC_SERVER": "http://farm:1", "RECC_FALLBACK_TO_LOCAL": "1", "SUBMIT_S": "0.2", "FARM_S": "3"}
    env = r.env(**env, BST_TRACE_JOBSERVER_AUDITED="1", HERE_S="0.1")
    argv = [f'ulimit -n {limit}; exec "$@"', "sh", r.token, "dtlto", "--slots=1", r.job_file(jobs)]
    done = subprocess.run(["/bin/sh", "-c", *argv], env=env, cwd=r.build, stderr=subprocess.PIPE, timeout=60)
    assert (done.returncode, done.stderr) == (0, b"") and r.objects() == expected(jobs)
    assert r.rows("acquire") and len(r.rows("acquire")) == len(r.rows("release"))
    assert bool(r.calls("submit")) is (limit == 16) and seats_closed(r)


def test_a_submission_that_freezes_is_ended_and_the_link_goes_on_here(rig):
    r = rig()
    began = time.monotonic()
    assert r.link(6, "--submit-ms=400", slots=2, SUBMIT_S="60").wait(30) == 0
    assert 0.4 <= time.monotonic() - began < 8
    assert r.objects() == expected(6) and r.err().count("with no good result") == 1
    frozen = r.calls("submit")
    assert len(frozen) <= 5 and all(_gone(row["pid"]) for row in frozen), "one a place, and none is left"
    assert seats_closed(r)


def test_a_farm_that_never_ends_a_backend_ends_no_link(rig):
    """Attacks 3 and 10: whatever waits there, the host has work; nothing it holds is left idle."""
    r = rig()
    assert r.link(6, slots=2, FARM_S="60").wait(30) == 0
    assert r.objects() == expected(6) and len(r.compiled("here")) == 6
    sent = {row["op"] for row in r.calls("submit")}
    assert sent and {row["op"] for row in r.calls("cancelled")} == sent, "what nobody waits for is cancelled"
    assert not r.rows("seat_end")[0].get("bad") and seats_closed(r)


def test_a_full_farm_leaves_the_rest_to_this_host(rig):
    r = rig(farm=1)
    r.take(3)
    assert r.link(8, FARM_S="0.5", HERE_S="0.1").wait(30) == 0
    assert max(row["out"] for row in r.rows("seat")) == 1 and len(r.compiled("here")) >= 4
    r.give(3)
    assert seats_closed(r)


# The one run beside the farm's


@pytest.mark.parametrize("late", ["", "1"])
def test_one_good_result_is_put_in_place_once(rig, late):
    """Both ends come within a few ms of each other, on either side; a loser that outlives its end writes nowhere lld looks."""
    r = rig()
    for turn in range(5):
        for path in (r.build / "sub").glob("*"):
            path.unlink()
        assert r.link(3, FARM_S="0.12", HERE_S=f"0.{8 + 2 * turn:02d}", LATE=late).wait(30) == 0, r.err()
        first = {path.name: path.stat().st_ino for path in (r.build / "sub").iterdir()}
        assert r.objects() == expected(3)
        if late:
            time.sleep(0.7 if turn == 4 else 0)
        assert {
            path.name: path.stat().st_ino for path in (r.build / "sub").iterdir()
        } == first and r.objects() == expected(3)
    assert until(lambda: not r.leftover()) and seats_closed(r)


@pytest.mark.parametrize("deaf", ["", "child", "itself", "stopped"])
def test_a_copy_that_lost_is_ended(rig, faulty, deaf):
    """With what it started, whichever of them ignores TERM or is stopped by a terminal: its slot is used again. And while its pid
    is its own: `faulty` says so where it is not."""
    r = rig()
    r.token = faulty
    began = time.monotonic()
    assert r.link(1, FARM_S="0.5", HERE_S="40", DEAF=deaf).wait(30) == 0 and time.monotonic() - began < 15
    assert len(r.compiled("here")) == 1 and until(lambda: not r.left(), 5), r.left()
    assert r.objects() == expected(1) and "whose pid is free" not in r.err() and seats_closed(r)


def test_the_janitor_ends_no_group_whose_leader_was_reaped(rig, faulty):
    """Its pid may be another's by then."""
    r = rig()
    r.token = faulty
    assert r.link(1, FARM_S="0.3", HERE_S="40", DIES="1").wait(30) == -signal.SIGKILL
    assert until(lambda: not r.left(), 5) and not r.leftover() and not r.err() and seats_closed(r)


@pytest.mark.parametrize(
    ("sig", "deaf"), [(signal.SIGTERM, ""), (signal.SIGTERM, "stopped"), (signal.SIGKILL, "")], ids=str
)
def test_an_ended_link_ends_its_copies_with_all_they_started(rig, sig, deaf):
    """A group of its own is out of reach of whoever ends the link's: the distributor passes a TERM on, the janitor sees a KILL."""
    r = rig()
    link = r.link(1, FARM_S="60", HERE_S="60", DEAF=deaf)
    assert until(lambda: r.compiled("here"))
    time.sleep(0.2)
    os.killpg(link.pid, sig)
    assert link.wait(30) == -sig
    assert until(lambda: not r.left(), 5), r.left()
    assert not r.leftover() and seats_closed(r)


def test_the_last_one_sent_is_taken_back_first(rig):
    r = rig()
    r.take(3)
    assert r.link(3, FARM_S="60", HERE_S="0.3").wait(30) == 0
    assert r.calls("cancel")[0]["op"] == r.calls("submit")[-1]["op"]
    r.give(3)
    assert seats_closed(r)


@pytest.mark.parametrize(("cancel_s", "least", "most"), [("0.5", 0.5, 1.9), ("60", 1.9, 4)])
def test_a_seat_is_held_until_its_cancellation_ends(rig, cancel_s, least, most):
    r = rig(farm=1)
    began = time.monotonic()
    assert r.link(1, FARM_S="60", CANCEL_S=cancel_s).wait(30) == 0
    assert time.monotonic() - began < most + 2
    [cancel], [end] = r.calls("cancel"), r.rows("seat_end")
    clock = began if cancel_s == "60" else cancel["t"]  # the 2 s run from its fork, before its own first line
    assert least <= time.monotonic() - clock and time.monotonic() - cancel["t"] < most + 2
    assert end["away_s"] >= least and _gone(cancel["pid"]) and seats_closed(r)


# Its own end


@pytest.mark.parametrize("sig", [signal.SIGTERM, signal.SIGKILL])
@pytest.mark.parametrize("at", ["submit", "wait"])
def test_an_ended_link_cancels_what_it_sent_and_leaves_nothing(rig, at, sig):
    """Attacks 2 and 11. A KILLed one cannot cancel; its directory goes all the same."""
    r = rig()
    link = r.link(6, FARM_S="60", HERE_S="60", SUBMIT_S="0.3" if at == "submit" else "0")
    assert until(lambda: len(r.calls(at)) >= 2) and r.leftover()
    began = time.monotonic()
    link.send_signal(sig)
    assert link.wait(30) == -sig and time.monotonic() - began < 4
    assert until(lambda: not r.leftover(), 5), "an element that installs its build directory would install it"
    assert until(lambda: all(_gone(row["pid"]) for row in r.calls("submit", "wait")))
    if sig == signal.SIGTERM:
        assert {row["op"] for row in r.calls("cancelled")} == {row["op"] for row in r.calls("submit")}
    assert until(lambda: r.unread() == 3), "a seat moves no token"
    assert seats_closed(r)


def test_a_cancellation_ends_by_itself(rig):
    """In an element that blocks SIGALRM too."""
    r = rig()
    was = signal.pthread_sigmask(signal.SIG_BLOCK, [signal.SIGALRM])
    link = r.link(4, FARM_S="60", HERE_S="60", CANCEL_S="60")
    signal.pthread_sigmask(signal.SIG_SETMASK, was)
    assert until(lambda: len(r.calls("wait")) >= 2)
    link.terminate()
    assert until(lambda: r.calls("cancel"))
    link.kill()
    assert until(lambda: all(_gone(row["pid"]) for row in r.calls("cancel")), 6), "whoever would have ended it is gone"
    assert seats_closed(r)


def test_an_ended_link_waits_for_no_submission(rig):
    r = rig()
    link = r.link(6, HERE_S="60", SUBMIT_S="60")
    assert until(lambda: r.calls("submit"))
    began = time.monotonic()
    link.send_signal(signal.SIGTERM)
    assert link.wait(30) == -signal.SIGTERM and time.monotonic() - began < 6
    assert not r.leftover() and seats_closed(r)


def test_a_link_ends_after_its_directory_is_gone(rig):
    r = rig()
    _clang_first(r, f"until [ -e {r.tmp}/go ]; do sleep 0.05; done")
    link = r.link(1)
    assert until(lambda: r.leftover() and r.calls("submit"))
    with open(f"/proc/{link.pid}/task/{link.pid}/children") as said:
        [janitor] = [pid for pid in map(int, said.read().split()) if os.getsid(pid) == pid]
    os.kill(janitor, signal.SIGSTOP)
    (r.tmp / "go").touch()
    assert until(r.objects)
    time.sleep(0.5)
    assert link.poll() is None and r.leftover() and r.objects() == expected(1)
    os.kill(janitor, signal.SIGCONT)
    assert link.wait(30) == 0 and not r.leftover() and seats_closed(r)


def test_ends_at_any_time_beside_a_make_keep_the_books_and_the_width(rig):
    """A seeded walk: KILL or TERM of the distributor or of a trexe, while a make of its own runs on the same pool."""
    r, walk = rig(farm=5), random.Random(3180)
    names = " ".join(f"u{i}" for i in range(250))
    work = f"echo $$$$ make start `date +%s%N` >>{r.trexes}.cc; sleep 0.05; echo $$$$ make end `date +%s%N` >>{r.trexes}.cc"
    (r.tmp / "Makefile").write_text(f"all: {names}\n{names}:\n\t@{work}\n")
    fd = os.open(r.pool.fifo, os.O_RDWR)
    try:
        env = r.env(MAKEFLAGS=f" -j --jobserver-auth={fd},{fd}")
        make = subprocess.Popen(["make"], env=env, cwd=r.tmp, pass_fds=[fd], start_new_session=True)
        r.clients.append(make)
        r.take(1)  # the slot this link holds: it is a job of the pool's
        for _ in range(5):
            link = r.link(10, FARM_S=f"{walk.random() / 2:.2f}", HERE_S="0.05")
            time.sleep(walk.random())
            sig, who = walk.choice([signal.SIGKILL, signal.SIGTERM]), walk.choice(["link", "trexe"])
            with contextlib.suppress(ProcessLookupError, IndexError):
                os.kill(link.pid if who == "link" else r.calls("submit", "wait")[-1]["pid"], sig)
            code = link.wait(30)
            assert code == 0 or (who, code) == ("link", -sig), r.err()
            assert code or r.objects() == expected(10)
            assert until(lambda: not r.leftover(), 5)
        r.give(1)
        assert make.wait(30) == 0
    finally:
        os.close(fd)
    assert max(row["out"] for row in r.rows("seat")) <= 5
    assert peak(f"{r.trexes}.cc") <= 4
    assert until(lambda: r.unread() == 3) and seats_closed(r)


def peak(path):
    """The most compilers and jobs at once on this host; one with no end was KILLed, and is left out."""
    seen = {}
    for line in open(path):
        pid, where, what, when = line.split()
        if where != "farm":
            seen.setdefault(pid, {})[what] = int(when)
    spans = [(one["start"], one["end"]) for one in seen.values() if len(one) == 2]
    edges = sorted([(a, 1) for a, _ in spans] + [(b, -1) for _, b in spans])
    now = most = 0
    for _, step in edges:
        now += step
        most = max(most, now)
    return most


# The lender


def test_a_seat_is_given_within_n_and_never_past_a_compile_that_waits(tmp_path):
    one = _bench(tmp_path, tokens=3, farm=2)
    first, second, third = (_asks(one, b"Ta.bst\t") for _ in range(3))
    assert (first.recv(1), second.recv(1), third.recv(1)) == (b"g", b"g", b"n")
    compiles = _asks(one)
    one._grant()
    assert one._want and not one._out, "loans and seats share N"
    first.close()
    _hang_up(one, first)
    again = _asks(one, b"Ta.bst\t")
    assert again.recv(1) == b"n", "the compile was first"
    one._grant()
    assert len(one._out) == 1 and compiles
    assert _asks(one, b"Ta.bst\t").recv(1) == b"n", "two are out"
    rows = _rows(tmp_path / "ledger")
    assert [(row["event"], row["out"]) for row in rows] == [("seat", 1), ("seat", 2), ("seat_end", 1), ("lent", 2)]
    assert rows[0]["element"] == "a.bst" and "bad" not in rows[2] and one.beyond() == 1, "no token goes with a seat"


def _hang_up(one, there):
    class Poller:
        def unregister(self, _fd):
            pass

    for fd in list(one._conns):
        one._hear(fd, Poller())


def test_a_connection_has_one_seat_or_one_loan(tmp_path):
    one = _bench(tmp_path, farm=4)
    there = _asks(one, b"T\t")
    [fd] = one._conns
    there.send(b"T\t")
    one._hear(fd, None)
    assert (there.recv(1), there.recv(1), len(one._seats)) == (b"g", b"n", 1)
    _loan(one, 9, fd)
    del one._seats[fd]
    there.send(b"T\t")
    one._hear(fd, None)
    assert there.recv(1) == b"n"


def test_a_bad_end_without_a_seat_is_nobodys(tmp_path):
    one = _bench(tmp_path)
    there = _asks(one, b"B\t")
    there.send(b"T\t")
    one._hear(*one._conns, None)
    there.close()
    _hang_up(one, there)
    assert "bad" not in _rows(tmp_path / "ledger")[-1]


def test_a_ledger_that_refuses_the_row_gives_no_seat(tmp_path, monkeypatch):
    one = _bench(tmp_path)
    monkeypatch.setattr(lender, "_append_row", lambda *_: False)
    assert _asks(one, b"T\t").recv(1) == b"n" and not one._seats


def test_a_lender_that_says_nothing_is_asked_once(rig):
    r = rig(consent=False)
    with socket.socket(socket.AF_UNIX, socket.SOCK_SEQPACKET) as deaf:
        deaf.bind(str(r.tmp / "deaf"))
        deaf.listen(16)
        began = time.monotonic()
        assert r.link(5, BGA_LEND=str(r.tmp / "deaf")).wait(30) == 0
    assert 1 <= time.monotonic() - began < 4 and r.err().count("bga gives no answer") == 1
    assert r.objects() == expected(5) and not r.calls("submit")


# What the report says, and the owner's condition


def test_the_report_counts_the_seats(tmp_path):
    """Attack 7."""
    rows = [
        {"event": "farm_here", "element": "x.bst", "root": "x.bst"},
        {"event": "farm_here", "element": "y.bst", "root": "y.bst"},
        {"event": "seat", "element": "x.bst", "out": 1},
        {"event": "seat", "element": "x.bst", "out": 2},
        {"event": "seat_end", "element": "x.bst", "out": 1, "bad": True},
        {"event": "seat_end", "element": "x.bst", "out": 0},
    ]
    (tmp_path / "ledger").write_text("\n".join(map(json.dumps, rows)) + "\n")
    farm = summarize_farm(str(tmp_path / "ledger"))
    assert farm["seats_alone"] == ["x.bst"], "its own compiles lent nothing (UX-3392)"
    assert disclosure.gaps("plane2.json", "plane2/v4", [{"jobserver_pool": {"farm": farm}}]) == []
    lent = (tmp_path / "ledger").read_text() + json.dumps({"event": "lent", "element": "x.bst", "out": 1})
    (tmp_path / "ledger").write_text(lent)
    assert summarize_farm(str(tmp_path / "ledger"))["seats_alone"] == []
    assert (farm["seats"], farm["seats_bad"], farm["most_out"], farm["lent_nothing"]) == (2, 1, 2, ["y.bst"])
    assert "2 link backends were sent there and their elements' CPU here lacks them, 1 ran again here" in farm_line(
        {"farm": farm}
    )


#: `jobserver_pool.farm` before UX-3180
FARM_KEYS = _words(
    "lent returned forgiven owed faults most_out waited_s loans_left extra_left gone_left whole lent_nothing"
)


def test_a_farm_with_no_link_sent_reports_as_before(rig):
    r = rig()
    assert r.start(FARM_S="0.05").wait(30) == 0
    final = r.stop()
    [lent] = r.rows("lent")
    assert sorted(set(lent) - {"t", "queued_s"}) == ["element", "event", "inv", "loan", "out"] and lent["out"] == 1
    farm = summarize_farm(r.ledger)
    assert list(farm) == FARM_KEYS and "link backends" not in farm_line({"farm": farm})
    assert balanced(final) and not r.rows("seat", "seat_end")


@pytest.mark.parametrize("value", [None, "x", {}, [1], [None], True, 7], ids=repr)
@pytest.mark.parametrize("name", ["inputs", "outputs"])
def test_with_no_farm_the_lists_of_files_are_nobodys(rig, name, value):
    r = rig()
    for lend in (None, ""):
        file = r.job_file(1, common={name: value}.items(), **{name: value})
        assert r.link(1, file=file, BGA_LEND=lend).wait(30) == 0, r.err()
    assert not r.err() and r.objects() == expected(1)


@pytest.mark.parametrize("farm", [None, 24], ids=["no farm", "a farm nobody was given"])
def test_dtlto_without_a_farm_is_as_before(tmp_path, token, monkeypatch, farm):
    """The owner's condition: the same commands, environment, files and rows, and nothing said, however recc is set up."""
    monkeypatch.setattr(controller, "JOBSERVER_POOL_INTERVAL_S", 0.05)
    r = Link(tmp_path, token, farm=farm, consent=False)
    script = r.tmp / "bin" / "clang"
    script.write_text(f'#!/bin/sh\nprintf "%s\\n" "$*" >>{r.tmp}/argv\nenv -0 >{r.tmp}/env.$$\necho x >"$3"\n')
    file = r.job_file(5, ["-gsplit-dwarf"])  # "$*" is the flag, the input, -o and the output
    script.write_text(script.read_text().replace('"$3"', '"$4"'))
    env = {
        "BGA_LEND": None,
        "RECC_CACHE_ONLY": "1",
        "RECC_SERVER": "http://farm:1",
        "RECC_FALLBACK_TO_LOCAL": "1",
        "ODD": "é",
    }
    before = set(os.listdir(r.build))
    try:
        assert r.link(5, file=file, **env).wait(30) == 0
        told = sorted((r.tmp / "argv").read_text().splitlines())
        assert told == [f"-gsplit-dwarf m{k}.bc -o sub/x.{k}.o" for k in range(5)]
        want = {name: value for name, value in r.env(**env).items() if name not in ("PWD", "_", "SHLVL")}
        for path in r.tmp.glob("env.*"):
            got = dict(one.split("=", 1) for one in path.read_text().split("\0") if one)
            assert {name: value for name, value in got.items() if name not in ("PWD", "_", "SHLVL", "OLDPWD")} == want
        assert set(os.listdir(r.build)) == before and sorted(r.objects()) == sorted(expected(5))
        assert not r.err() and not r.calls("submit", "wait", "cancel")
    finally:
        r.pool.stop()
        r.pool.__exit__(None, None, None)
    assert {row["event"] for row in _rows(r.ledger) if "event" in row} == {"acquire", "release", "final"}
    assert summarize_farm(r.ledger) is None or farm

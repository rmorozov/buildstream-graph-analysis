"""UX-1933: a relay whose ledger is on a full disk says so in one line, and takes no token it cannot book.

A small tmpfs filled to its last byte is the full disk. The relay, the gate's attach relay and dtlto each run
one job at a time beside three idle tokens; each names the ledger and errno 28 once, however many ticks refuse.
"""

import json
import os
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401

pytestmark = pytest.mark.timeout(120)
LINE = "the ledger {} refuses rows (errno 28: No space left on device)"


FULL = 'mount -t tmpfs -o size=8k none "$1" && head -c 8192 /dev/zero > "$1/l.jsonl" && shift && exec "$@"'


@pytest.fixture
def full(tmp_path):
    """`(ledger, argv prefix)`: the prefix runs a command where the ledger is on a full tmpfs of its own namespace."""
    disk = tmp_path / "disk"
    disk.mkdir()
    prefix = ["unshare", "-rm", "sh", "-c", FULL, "sh", str(disk)]
    if subprocess.run([*prefix, "true"], capture_output=True).returncode != 0:
        pytest.skip("this host refuses an unprivileged user namespace (unshare -Urm)")
    return disk / "l.jsonl", prefix


@pytest.fixture
def pool(tmp_path):
    os.mkfifo(tmp_path / "pool")
    fd = os.open(tmp_path / "pool", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    yield tmp_path / "pool", fd
    os.close(fd)


@pytest.mark.parametrize("arm", ["relay", "attach"])
def test_a_make_says_once_why_it_runs_one_job(tmp_path, full, pool, makes, helper, gate, arm):  # noqa: F811
    (path, fd), (ledger, prefix) = pool, full
    names = " ".join(f"t{i}" for i in range(6))
    job = '@echo "$$(date +%s.%N) +1" >> $(LOG); sleep 0.2; echo "$$(date +%s.%N) -1" >> $(LOG)'
    (tmp_path / "Makefile").write_text(f"all: {names}\n{names}:\n\t{job}\n")
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS, makes("4.4.1")])
    env.update(BGA_TOKEN=helper, BST_TRACE_JOBSERVER_LEDGER=str(ledger), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    if arm == "attach":
        env["LD_PRELOAD"] = gate
    argv = [*prefix, "make", "-j8", f"LOG={tmp_path}/log"]
    proc = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0 and "refuses" not in proc.stdout, proc
    assert jobserver_peak.peak(tmp_path / "log") == (1, [1] * 6, 0)
    said = [line for line in proc.stderr.splitlines() if "refuses rows" in line]
    assert len(said) == 1 and LINE.format(ledger) in said[0], proc.stderr
    assert said[0].endswith("no token is taken: 1 at once until it accepts one"), proc.stderr
    assert sorted(os.read(fd, 9)) == sorted(b"abc")


def test_a_dtlto_link_says_once_why_it_keeps_to_its_slots(tmp_path, full, pool, helper):  # noqa: F811
    (path, fd), (ledger, prefix) = pool, full
    jobs = {"common": {"args": ["/bin/sh", "-c", "sleep 0.2"]}, "jobs": [{"args": [str(n)]} for n in range(4)]}
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(ledger), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    argv = [*prefix, helper, "dtlto", "--slots=1", str(tmp_path / "jobs.json")]
    proc = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    assert proc.returncode == 0, proc
    assert proc.stderr.count("refuses rows") == 1 and LINE.format(ledger) in proc.stderr, proc.stderr
    assert sorted(os.read(fd, 9)) == sorted(b"abc")


@pytest.mark.parametrize("verb", ["relay", "dtlto"])
@pytest.mark.parametrize("stderr", ["full", "vault"])
def test_a_stderr_with_no_room_or_that_is_the_vault_is_left_alone(tmp_path, pool, helper, verb, stderr):  # noqa: F811
    """A diagnostic never decides whether the build runs, and never mints tokens. The missing directory refuses each row."""
    path, fd = pool
    (tmp_path / "jobs.json").write_text(
        '{"common": {"args": ["/bin/sleep"]}, "jobs": [{"args": ["0.1"]}, {"args": ["0.1"]}]}'
    )
    words = {
        "relay": ["relay", "4", "--", "/bin/sleep", "0.3"],
        "dtlto": ["dtlto", "--slots=1", str(tmp_path / "jobs.json")],
    }
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "gone/l"), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    r, w = os.pipe()
    if stderr == "full":
        os.set_blocking(w, False)
        while True:
            try:
                os.write(w, b"x" * 4096)
            except BlockingIOError:
                break
        os.set_blocking(w, True)
    proc = subprocess.Popen([helper, *words[verb]], env=env, stderr=w if stderr == "full" else fd)
    try:
        assert proc.wait(timeout=20) == 0
    finally:
        proc.kill()
        os.close(r)
        os.close(w)
    assert sorted(os.read(fd, 999)) == sorted(b"abc")


def test_a_ledger_that_takes_rows_is_not_named(tmp_path, pool, helper):  # noqa: F811
    path, _ = pool
    env = jobserver_peak.clean_env([])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(tmp_path / "l"), MAKEFLAGS=f" --jobserver-auth=fifo:{path}")
    argv = [helper, "relay", "4", "--", "/bin/sh", "-c", "sleep 0.2"]
    proc = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30)
    assert (proc.returncode, proc.stderr) == (0, "") and (tmp_path / "l").stat().st_size > 0, proc

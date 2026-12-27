"""UX-3666: a build that succeeded exits 0 whatever bga's own ledger refuses, and stderr says which tokens are owed.

The recipe itself fills the disk: it points the ledger's link at `/dev/full`, and in the last cell back again. After each
run the vault's bytes and what an open `acquire` owes the audit are the three tokens before it.
"""

import json
import os
import subprocess

import pytest

from tests import jobserver_peak
from tests.unit.test_a_make_that_mints_its_own_pool_is_fed_from_ours import gate, helper, makes  # noqa: F401
from tools.jobserver.ledger import read_jobserver_ledger

pytestmark = pytest.mark.timeout(120)
#: One rename: Ubuntu 26.04's `ln -sfn` unlinks first, and a row written in that gap makes a new file there.
SWAP = "ln -s {} $(BOOK).$$$$ && mv -T $(BOOK).$$$$ $(BOOK)"
FULL, FREE = SWAP.format("/dev/full"), SWAP.format("$(BOOK).jsonl")
#: What the third of 12 jobs does to the ledger, and the ninth; from the start it is full already.
DISKS = {"from the start": (":", ":"), "half way": (FULL, ":"), "full, then free": (FULL, FREE)}
OWED = "left to the leak audit"


@pytest.fixture
def pool(tmp_path):
    """`(env, books)`: a vault of three behind MAKEFLAGS, a ledger behind a link; `books()` is what is there and owed."""
    os.mkfifo(tmp_path / "vault")
    fd = os.open(tmp_path / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(fd, b"abc")
    ledger, link = tmp_path / "book.jsonl", tmp_path / "book"
    ledger.touch()
    link.symlink_to(ledger)
    env = jobserver_peak.clean_env([jobserver_peak.WRAPPERS])
    env.update(BST_TRACE_JOBSERVER_LEDGER=str(link), BST_TRACE_JOBSERVER_AUDITED="1")
    env["MAKEFLAGS"] = f" --jobserver-auth=fifo:{tmp_path / 'vault'}"

    def books():
        rows = read_jobserver_ledger(str(ledger))
        sign = {"acquire": 1, "release": -1}
        owed = sum(sign.get(row["event"], 0) * row.get("tokens", 0) for row in rows)
        return jobserver_peak.left(fd), owed

    yield env, books
    os.close(fd)


@pytest.mark.parametrize("arm", ["relayed", "gated"])
@pytest.mark.parametrize("version", ["4.2.1", "4.4.1"])
@pytest.mark.parametrize("disk", DISKS)
def test_a_make_that_built_everything_ends_with_0(tmp_path, pool, makes, helper, gate, disk, version, arm):  # noqa: F811
    env, books = pool
    third, ninth = DISKS[disk]
    if disk == "from the start":
        (tmp_path / "book").unlink()
        (tmp_path / "book").symlink_to("/dev/full")
    names = [f"t{n:02}" for n in range(12)]
    recipes = "".join(
        f"{name}: ; @sleep 0.1; {({2: third, 8: ninth}).get(n, ':')}; touch $@\n" for n, name in enumerate(names)
    )
    (tmp_path / "Makefile").write_text(f"all: {' '.join(names)}\n{recipes}")
    env.update(BGA_TOKEN=helper, PATH=f"{jobserver_peak.WRAPPERS}:{makes(version)}:{env['PATH']}")
    env.update({"LD_PRELOAD": gate} if arm == "gated" else {})
    argv = ["make", "-j4", f"BOOK={tmp_path / 'book'}"]
    ran = subprocess.run(argv, cwd=tmp_path, env=env, capture_output=True, text=True, timeout=60)
    assert ran.returncode == 0 and all((tmp_path / name).exists() for name in names), ran.stderr
    there, owed = books()
    assert there + owed == 3, (there, owed, ran.stderr)
    assert (OWED in ran.stderr) == bool(owed), ran.stderr
    assert owed or disk != "half way", "the cell needs a row refused with tokens out"


@pytest.mark.parametrize("last, code", [(":", 0), ("exit 7", 1)], ids=["good", "a job failed"])
def test_a_links_backends_decide_its_exit(tmp_path, pool, helper, last, code):  # noqa: F811
    """dtlto's own refused `release`, and a backend that failed is still the link's failure."""
    env, books = pool
    link = tmp_path / "book"
    script = f"sleep 0.3; ln -s /dev/full {link}.$$ && mv -T {link}.$$ {link}; {last}"
    jobs = {"common": {"args": ["/bin/sh", "-c", script]}, "jobs": [{"args": [str(n)]} for n in range(4)]}
    (tmp_path / "jobs.json").write_text(json.dumps(jobs))
    argv = [helper, "dtlto", "--slots=1", str(tmp_path / "jobs.json")]
    ran = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=60)
    there, owed = books()
    assert (ran.returncode, there + owed) == (code, 3) and owed, (ran, there, owed)
    assert OWED in ran.stderr, ran.stderr

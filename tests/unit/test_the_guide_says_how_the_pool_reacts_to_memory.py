"""`UX-2655`: the jobserver guide says when the pool holds or narrows for memory, in the controller's own causes and bounds."""

import json
import os
import pathlib
import re

import pytest

from tools.jobserver import controller

REPO = pathlib.Path(__file__).resolve().parents[2]
GUIDES = REPO / "docs" / "guides"
PROTOCOL = REPO / "docs" / "design" / "jobserver-protocol.md"
HEADING = "## When memory is short"


def _section():
    text = (GUIDES / "jobserver.md").read_text(encoding="utf-8")
    assert HEADING in text, "jobserver.md lost its memory section"
    return text.split(HEADING, 1)[1].split("\n## ", 1)[0]


def _actions(text):
    """`{cause: the actions its table row names}`."""
    rows = re.findall(r"^\| `(\w+)` \| ([^|]+) \|", text, re.M)
    return {cause: set(re.findall(r"`(\w+)`", cell)) for cause, cell in rows}


def test_the_table_is_the_controllers_memory_causes_with_the_protocols_actions():
    said = _actions(_section())
    assert set(said) == controller.MEMORY_CAUSES
    protocol = _actions(PROTOCOL.read_text(encoding="utf-8"))
    assert said == {cause: protocol[cause] for cause in said}


def test_the_pressure_bound_is_the_controllers():
    [bound] = re.findall(r"`/proc/pressure/memory` above (\d+)", _section())
    assert float(bound) == controller.JOBSERVER_POOL_MEMORY_PSI_BOUND


def test_a_count_of_checks_is_the_time_it_says():
    [(count, seconds)] = re.findall(r"count of (\d+) is about (\d+) seconds", _section())
    assert int(count) * controller.JOBSERVER_POOL_INTERVAL_S == int(seconds)


def test_the_flags_entry_names_memory_before_the_plan():
    [entry] = [
        line
        for line in (GUIDES / "cli.md").read_text(encoding="utf-8").splitlines()
        if line.startswith("- `bga capture run --jobserver-pool ")
    ]
    without_plan = entry.split("With `--plan`", 1)[0]
    assert "/proc/pressure/memory" in without_plan and "jobserver.md#when-memory-is-short" in without_plan


GB = 1 << 30


def _world(root, free, running, finished):
    """One element's sandbox: `running` jobs' RSS now, `finished` jobs' peaks, `free` bytes available."""
    page = os.sysconf("SC_PAGE_SIZE")
    (root / "meminfo").write_text(f"MemTotal: {64 * GB // 1024} kB\nMemAvailable: {free // 1024} kB\n")
    for pid, (parent, rss) in enumerate([(1, page), *((100, rss) for rss in running)], start=100):
        (root / "proc" / str(pid)).mkdir(parents=True)
        fields = ["S", str(parent), *["0"] * 17, "5", "0", str(rss // page)]
        (root / "proc" / str(pid) / "stat").write_text(f"{pid} (x) {' '.join(fields)}\n")
    row = {"element": "a.bst", "pid": 100, "start": 5, "decision": "joined", "max_jobs": 16}
    (root / "decisions").write_text(json.dumps(row) + "\n")
    (root / "trace").write_text("".join(f"END element=a.bst maxrss_kb={peak // 1024} cmd=cc1\n" for peak in finished))
    (root / "psi").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=0\n")


def _ticks(root, busy, unread, plan=False, patched=False, pressure=0.0):
    """Twelve checks of a 16-core pool that opens at 3 tokens: `(its width after, the causes)`."""
    os.mkfifo(root / "vault")
    vault = os.open(root / "vault", os.O_RDWR | os.O_NONBLOCK)
    os.write(vault, b"+" * unread)
    paths = {"seed": 3, "patched": patched, "cpu": str(root / "psi"), "memory": str(root / "psi")}
    paths |= {name: str(root / name) for name in ("meminfo", "cgroup_root", "self_cgroup")}
    paths["proc_root"] = str(root / "proc")
    if not plan:  # as the tracer passes them
        paths |= {"trace_log": str(root / "trace"), "decisions": str(root / "decisions")}
    pool = controller.PoolController(vault, 16, 16, str(root / "ledger"), paths)
    try:
        causes = {pool.tick(busy_cores=busy, psi_some10=0.0, psi_mem10=pressure)["cause"] for _ in range(12)}
    finally:
        os.close(vault)
    return pool.pool, causes


BIG = (1 * GB, [8 * GB] * 3)
#: (the sentence, (free, running), finished, checks, does the pool end wider (1), as wide (0) or narrower (-1), a cause)
SAID = {
    "stops widening": ("**It stops widening** while", BIG, [8 * GB], {"busy": 1.0, "unread": 0}, 0, "rss_over"),
    "narrows": (
        "**It narrows** when the jobs already allowed do not fit",
        BIG,
        [8 * GB],
        {"busy": 15.5, "unread": 3},
        -1,
        "rss_over_width",
    ),
    "pressure": (
        "or when the kernel reports memory pressure",
        (40 * GB, [GB]),
        [GB],
        {"busy": 15.5, "unread": 3, "pressure": 11.0},
        -1,
        "memory_psi",
    ),
    "waits": (
        "The pool then stays as wide as it is, and only pressure narrows it",
        BIG,
        [],
        {"busy": 15.5, "unread": 3},
        0,
        "in_band",
    ),
    "widens": (
        "**It widens again** when another job fits",
        (40 * GB, [GB]),
        [GB],
        {"busy": 1.0, "unread": 0},
        1,
        "underload",
    ),
    "plan": (
        "the pool does not measure the running jobs",
        BIG,
        [8 * GB],
        {"busy": 1.0, "unread": 0, "plan": True},
        1,
        "underload",
    ),
    "stock, a huge job ended": (
        "one more job of the largest size seen would not fit",
        (40 * GB, [GB // 8]),
        [20 * GB],
        {"busy": 1.0, "unread": 0},
        0,
        "rss_over",
    ),
    "patched, a huge job ended": (
        "one huge job that has ended does not keep the pool narrow",
        (40 * GB, [GB // 8]),
        [20 * GB],
        {"busy": 1.0, "unread": 0, "patched": True},
        1,
        "underload",
    ),
}


@pytest.mark.parametrize("name", SAID)
def test_the_pool_does_what_the_sentence_says(tmp_path, name):
    sentence, (free, running), finished, checks, way, cause = SAID[name]
    assert sentence in re.sub(r"\s+", " ", _section())
    _world(tmp_path, free, running, finished)
    width, causes = _ticks(tmp_path, **checks)
    assert ((width > 3) - (width < 3), cause in causes) == (way, True), (width, causes)

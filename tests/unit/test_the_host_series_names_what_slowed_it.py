"""UX-3744: the host series holds the disks' traffic, the cores idle on a disk and the CPU time a hypervisor withheld.

Page: styleguide §1b, a published field reaches a reader.
"""

import contextlib
import io
import json
import os
import pathlib
import shutil
import subprocess
import sys
import time

import pytest

REPO = pathlib.Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from bga import findings
from bga.utilisation import envelope
from tools import bst_native_build_tracer as tracer

SECTOR = 512
MB = 1024 * 1024


def _host(tmp_path, rows, slaves=()):
    """A `/proc/diskstats` of `{name: (sectors read, sectors written, ms busy)}` and a `/sys/block`; `p1` names are partitions."""
    block = tmp_path / "block"
    for name in rows:
        if not name.endswith("p1"):
            (block / name / "slaves").mkdir(parents=True, exist_ok=True)
    for name in slaves:
        (block / name / "slaves" / "vda").mkdir(exist_ok=True)
    stats = tmp_path / "diskstats"
    stats.write_text(
        "".join(f" 8 0 {name} 5 0 {r} 9 6 0 {w} 9 0 {ms} 9 0 0 0 0\n" for name, (r, w, ms) in rows.items())
    )
    return str(stats), str(block)


def test_one_write_is_counted_once_however_many_devices_it_crosses(tmp_path):
    rows = dict.fromkeys(
        ("vda", "vda" + "p1", "dm-0", "loop3", "zram0", "ram1", "zd0", "nbd0", "nvme0n1", "nvme0c1n1", "nvme1n1"),
        (8, 16, 100),
    )
    read = tracer.read_disk_counters(*_host(tmp_path, rows, slaves=["dm-0"]))
    assert read == dict.fromkeys(("vda", "nbd0", "nvme0c1n1", "nvme1n1"), (8 * SECTOR, 16 * SECTOR, 100))


@pytest.mark.parametrize("case", ["no stats", "no block", "no disk", "short line"])
def test_a_host_whose_disks_cannot_be_read_has_no_disk_key(tmp_path, case):
    stats, block = _host(tmp_path, {"loop0" if case == "no disk" else "vda": (8, 8, 1)})
    if case == "short line":
        pathlib.Path(stats).write_text(" 8 0 vda 5 0 8\n")
    where = {"no stats": (str(tmp_path / "gone"), block), "no block": (stats, str(tmp_path / "gone"))}.get(
        case, (stats, block)
    )
    assert tracer.read_disk_counters(*where) == {}
    assert tracer.DiskSeries(lambda: tracer.read_disk_counters(*where)).sample() == {}


def _series(*reads, at=None):
    reads, clock = iter(reads), iter(at or range(100))
    series = tracer.DiskSeries(lambda: next(reads), lambda: next(clock))
    return series


def test_each_disk_is_differenced_on_its_own():
    old, new = (9000, 9000, 9000), (0, 0, 0)
    series = _series(
        {"a": old},
        {"a": (9100, 9000, 9500), "b": (7, 7, 7)},
        {"b": (17, 27, 107)},
        {"a": new, "b": (17, 27, 107)},
        {},
        {"b": (18, 27, 107)},
    )
    assert series.sample() == {"disk_read_bytes": 100, "disk_write_bytes": 0, "disk_busy_share": 0.5}
    assert series.sample() == {"disk_read_bytes": 110, "disk_write_bytes": 20, "disk_busy_share": 0.1}
    assert series.sample()["disk_read_bytes"] == 110
    assert series.sample() == {}
    assert series.sample()["disk_read_bytes"] == 111
    fell = _series({"a": (100, 100, 0)}, {"a": (150, 100, 0)}, {"a": (10, 0, 0)}, {"a": (20, 0, 0)})
    assert [fell.sample()["disk_read_bytes"] for _ in range(3)] == [50, 50, 60]


def test_the_busiest_disk_is_the_busy_one_and_never_over_the_gap():
    series = _series(
        {"a": (0, 0, 0), "b": (0, 0, 0)}, {"a": (0, 0, 600), "b": (0, 0, 700)}, {"a": (0, 0, 600), "b": (0, 0, 9700)}
    )
    assert series.sample()["disk_busy_share"] == 0.7
    assert series.sample()["disk_busy_share"] == 1.0


def _cpu(tmp_path, *fields):
    line = " ".join(map(str, fields))
    path = tmp_path / "stat"
    path.write_text(f"cpu  {line}\ncpu0 {line}\ncpu1 {line}\nintr 5\n")
    return tracer.read_cpu_sample(str(path))


def _step(before, after):
    sampler = tracer.HostSampler("unused")
    for at, sample in enumerate((before, after)):
        sample = dict(sample, t=float(at))
        sampler._to_cores(sample)
    return sample


def test_a_cpu_line_gives_the_cores_lost(tmp_path):
    #      user nice system idle iowait irq softirq steal guest guest_nice
    before = _cpu(tmp_path, 100, 0, 50, 1000, 10, 0, 0, 5, 0, 0)
    after = _cpu(tmp_path, 180, 0, 70, 1040, 30, 0, 0, 45, 0, 0)
    sample = _step(before, after)
    # 200 jiffies over two cores: 40 stolen, 20 on a disk, 140 busy with the stolen inside
    assert (sample["cpu_stolen_cores"], sample["cpu_iowait_cores"], sample["cpu_busy_cores"]) == (0.4, 0.2, 1.4)
    assert not [key for key in sample if key.endswith("jiffies") and not key.startswith("affine")]


def test_a_shorter_cpu_line_loses_only_its_own_keys(tmp_path):
    before, after = (_cpu(tmp_path, *fields) for fields in ((1, 0, 1, 10), (11, 0, 1, 20)))
    sample = _step(before, after)
    assert sample["cpu_busy_cores"] == 1.0
    assert "cpu_stolen_cores" not in sample and "cpu_iowait_cores" not in sample


def test_an_iowait_that_falls_is_no_wait(tmp_path):
    before, after = (_cpu(tmp_path, *f) for f in ((1, 0, 1, 10, 9, 0, 0, 0), (11, 0, 1, 20, 7, 0, 0, 0)))
    assert _step(before, after)["cpu_iowait_cores"] == 0


def _device_of(path):
    """The whole disk that holds `path`, or None where the host names none."""
    device = os.stat(path).st_dev
    try:
        real = pathlib.Path(f"/sys/dev/block/{os.major(device)}:{os.minor(device)}").resolve(strict=True)
    except OSError:
        return None
    name = real.name if (pathlib.Path("/sys/block") / real.name).exists() else real.parent.name
    return name if name in tracer.read_disk_counters() else None


def test_a_planted_writer_is_in_the_series_though_it_ends_in_the_last_gap(tmp_path):
    if _device_of(tmp_path) is None:
        pytest.skip("the temporary directory is on no disk of this host's own")
    path, size = tmp_path / "series.jsonl", 64 * MB
    with tracer.HostSampler(str(path), interval_s=60):
        time.sleep(0.3)
        subprocess.run(
            ["dd", "if=/dev/urandom", f"of={tmp_path / 'planted'}", "bs=1M", f"count={size // MB}", "conv=fsync"],
            check=True,
            capture_output=True,
        )
    last = tracer.read_host_samples(str(path))["samples"][-1]
    # other programs write too, so the planted bytes bound it from below alone
    assert last["disk_write_bytes"] >= 0.9 * size
    assert not {"disk_busy_share", "cpu_busy_cores"} & last.keys(), "a rate over a sliver of the interval"


def _envelope(rows):
    header = {"monotonic_at_start": 0.0, "wall_at_start": 1000.0}
    samples = [{"t": 2.0 * at, "cores": 4, "load1": 0.0, "cpu_busy_cores": 1.0, **row} for at, row in enumerate(rows)]
    run = {"builders": 4, "native_max_jobs": 4, "tasks": [], "max_jobs": {}, "successors": {}}
    return envelope.compute({"header": header, "samples": samples}, run)["envelope"]


def _lost(stolen=0.0, iowait=0.0, disk=0.9, busy=1.0, samples=5, swap=None, moves=(None, 0)):
    row = {"cpu_stolen_cores": stolen, "cpu_iowait_cores": iowait, "disk_busy_share": disk, "cpu_busy_cores": busy}
    column, pages = moves
    swapped = [{key: was + pages * at * (key == column) for key, was in (swap or {}).items()} for at in range(samples)]
    return _envelope(
        [{**row, **swapped[at], "disk_read_bytes": 10 * at, "disk_write_bytes": MB * at} for at in range(samples)]
    )


class _Result:
    def __init__(self, read):
        self.utilization_envelope = read


def _said(read):
    return {finding["id"]: finding for finding in findings._host_loss_findings(_Result(read))}


def test_the_report_states_each_loss_that_is_large():
    read = _lost(stolen=0.25, iowait=1.0, busy=1.0)
    assert (read["stolen_share"], read["stolen_cores"]) == (0.125, 0.25)
    assert (read["disk_wait_share"], read["disk_wait_cores"]) == (0.5, 1.0)
    assert (read["disk_read_bytes"], read["disk_write_bytes"], read["disk_busy_share_p95"]) == (40, 4 * MB, 0.9)
    said = _said(read)
    assert said["cpu-stolen"]["title"].startswith("12.5%") and said["disk-wait"]["title"].startswith("50.0%")
    assert "read 40 B and wrote 4.0 MiB" in json.dumps(said)
    assert "read an unmeasured amount and" in json.dumps(_said(read | {"disk_read_bytes": None}))
    assert "withheld 12.5%" in read["headline"] and "At least 50.0%" in read["headline"]


@pytest.mark.parametrize("column", ["pswpin", "pswpout"])
@pytest.mark.parametrize(("pages", "first"), [(200, True), (3, False), (300, False)])
def test_swapping_is_named_first_where_it_is_much_of_the_traffic(column, pages, first):
    """Of 4 MiB: 3.1 MiB either way, 48 KiB, and 4.7 MiB, which no disk held. The counters run from the host's boot."""
    read = _lost(iowait=1.0, swap={"pswpin": 9000, "pswpout": 9000}, moves=(column, pages))
    assert read["swapped_bytes"] == pages * 4 * 4096
    assert ("Stop the swapping first" in json.dumps(_said(read)["disk-wait"])) is first


def test_analyze_and_the_timeline_show_what_the_series_holds(tmp_path):
    from bga.cli import main
    from tools.bga_timeline import HOST_COUNTERS

    shutil.copytree(REPO / "tests/fixtures/host_cpu", tmp_path / "capture")
    series = tmp_path / "capture/host-samples.jsonl"
    new = {"cpu_stolen_cores": 0.9, "cpu_iowait_cores": 0.9, "disk_busy_share": 0.9}
    new |= {"disk_read_bytes": 0, "disk_write_bytes": MB}
    rows = [json.loads(line) for line in series.read_text().splitlines()]
    series.write_text("".join(json.dumps(row if "schema" in row else row | new) + "\n" for row in rows))
    with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
        main(["analyze", str(tmp_path / "capture/run")])
    assert "was withheld by its hypervisor" in out.getvalue() and "was idle, waiting for a disk" in out.getvalue()
    assert new.keys() <= {key for key, *_ in HOST_COUNTERS}


@pytest.mark.parametrize(
    "lost",
    [
        {"stolen": 0.1, "iowait": 0.1, "busy": 3.0},  # under 5% of what was asked
        {"stolen": 0.004, "iowait": 0.004, "busy": 0.02},  # a host that does nothing
        {"iowait": 1.0, "disk": 0.01},  # io_uring waiting on a pipe
    ],
)
def test_a_small_loss_or_one_that_is_no_disks_is_not_stated(lost):
    read = _lost(**lost)
    assert _said(read) == {}
    assert "withheld" not in read["headline"] and "idle on a disk" not in read["headline"]


def test_an_older_series_reads_as_not_measured():
    read = _envelope([{}, {}, {}])
    fields = {key: read[key] for key in read if key.startswith(("stolen_", "disk_", "swapped_"))}
    assert len(fields) == 8 and set(fields.values()) == {None}
    assert _said(read) == {}

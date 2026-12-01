"""UX-1436: with an invocation log, each merged record is decoded once.

The merge plan runs in each shard, each entry carrying its `(start_ts, kind,
seq)`, and the parent combines the shards' sandbox-duration partials; since
UX-1439 each shard folds its own entries.
3,335 elements, 248,545 processes, spine on: the parent's decodes
1,972,824 -> 246,603, one per process; the report's sha unchanged.
"""

import datetime
import json
import pickle

import pytest

from tools import bst_native_build_tracer as tracer

T0 = datetime.datetime(2026, 11, 28, 10, 0, tzinfo=datetime.timezone.utc).timestamp()


def _stamp(seconds):
    return datetime.datetime.fromtimestamp(seconds, datetime.timezone.utc).strftime("%Y-%m-%d %H:%M:%S,%f")[:-3]


def _capture(tmp_path, sandboxes=6, pids=12):
    """A collapsed hook-plus-spine log, its invocation log and a wrapped Plane 1 log.

    Pid 1 runs each sandbox from first to last: its shard holds the sandbox's
    extremes, and every other shard holds some of its processes. Pids 2 and 3
    start together, so equal starts meet across shards."""
    lines, invocations, plane1 = [], [], []
    for box in range(sandboxes):
        inv, element, base = f"inv-{box}", f"e{box}.bst", 50.0 * box
        for pid in range(1, pids + 1):
            start = base if pid == 1 else base + 1 + (pid // 2) * 0.5
            end = base + 10 if pid == 1 else start + 1 + pid * 0.01
            tail = f"element=buildstream-build inv={inv}"
            for src in ("hook",) if pid % 4 == 0 else ("hook", "spine"):
                lines.append(
                    (start, f"START pid={pid} ppid=1 ts={start:.6f} {tail} src={src} cmd=/usr/bin/cc -c u{pid}.c")
                )
                lines.append(
                    (end, f"END pid={pid} ppid=1 ts={end:.6f} {tail} src={src} exit=0 utime=0.1 maxrss_kb={pid} cmd=cc")
                )
        invocations.append({"invocation_id": inv, "started_at": T0 + 100 * box + 1, "dir_tag": "buildstream-build"})
        tag = f"[--:--:--][0000abcd][build:{element}]"
        plane1.append(f"[wrapper][{_stamp(T0 + 100 * box)}] INFO: {tag} START   Building")
        plane1.append(f"[wrapper][{_stamp(T0 + 100 * box + 50)}] INFO: {tag} SUCCESS Building")
    lines.sort(key=lambda entry: entry[0])
    (tmp_path / "plane2.log").write_text("".join(text + "\n" for _, text in lines))
    (tmp_path / "invocations.jsonl").write_text("".join(json.dumps(i) + "\n" for i in invocations))
    (tmp_path / "build.log").write_text("\n".join(plane1) + "\n")
    return str(tmp_path / "plane2.log"), str(tmp_path / "invocations.jsonl"), str(tmp_path / "build.log")


class _InProcessPool:
    """`_Workers` without the processes: each shard's two phases here, every handoff pickled as a worker's is."""

    def __init__(self, path):
        self.path = path

    def start(self, job, shard=0, shards=1):
        return None if job == "opens" else tracer._FoldShard(self.path, shard, shards)

    def parsed(self, work):
        return pickle.loads(pickle.dumps(work.parse()))

    def share(self, value):
        return pickle.dumps(value)

    def send(self, work, shared):
        work.resolved = pickle.loads(shared)

    def result(self, work):
        return None if work is None else pickle.loads(pickle.dumps(work.fold(work.resolved)))

    def close(self):
        pass


def _reference_durations(path):
    """`sandbox_durations` over `merge_record_streams`, the list path the store replaced."""
    with open(path) as handle:
        records = sorted(tracer.stream_records(tracer.stream_trace_events(handle)), key=lambda r: r["start_ts"])
    return tracer.sandbox_durations(tracer.merge_record_streams(records))


@pytest.fixture
def capture(tmp_path):
    return _capture(tmp_path)


class TestTheParentWalksTheMergedRecordsOnce:
    @pytest.mark.parametrize("shards", [1, 2, 3, 4, 8])
    def test_each_record_is_decoded_once_and_the_durations_are_the_serial_ones(self, capture, monkeypatch, shards):
        log, invocations, plane1 = capture
        serial = tracer.load_and_summarize(log, invocation_log_path=invocations, plane1_log_path=plane1)
        decodes, parsed, seen = [0], [], []
        real_parse, real_record, real_correlate = tracer.parse_records, tracer.PackedRecords.record, None

        def parse(*args, **kwargs):
            result = real_parse(*args, **kwargs)
            parsed.append(True)  # the shards' own decodes are behind this line
            return result

        def record(self, index):
            decodes[0] += bool(parsed)
            return real_record(self, index)

        real_correlate = tracer.correlate_invocations
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: shards)
        monkeypatch.setattr(tracer, "_Workers", _InProcessPool)
        monkeypatch.setattr(tracer, "parse_records", parse)
        monkeypatch.setattr(tracer.PackedRecords, "record", record)
        monkeypatch.setattr(
            tracer, "correlate_invocations", lambda *a, **k: seen.append(k["durations"]) or real_correlate(*a, **k)
        )
        report = tracer.load_and_summarize(log, invocation_log_path=invocations, plane1_log_path=plane1)
        assert report["invocation_correlation"]["certain"] == 6, "the correlation did not resolve the sandboxes"
        assert report["invocation_correlation"]["relabelled_processes"] > 0
        assert decodes[0] == report["process_count"] > 0
        assert seen == [_reference_durations(log)]
        assert report == serial

    def test_worker_processes_give_the_serial_report_with_an_invocation_log(self, capture, monkeypatch):
        log, invocations, plane1 = capture
        serial = tracer.load_and_summarize(log, invocation_log_path=invocations, plane1_log_path=plane1)
        monkeypatch.setattr(tracer, "parallel_workers", lambda path: 3)
        assert tracer.load_and_summarize(log, invocation_log_path=invocations, plane1_log_path=plane1) == serial


def _equal_starts(tmp_path):
    """On one start: a hook-left process in shard 0 (sandbox `d`) that ends first, a spine-led one in shard 1 after it."""
    text = (
        "START pid=2 ppid=1 ts=5.000000 element=e.bst inv=d src=hook cmd=cc\n"
        "START pid=3 ppid=1 ts=5.000000 element=e.bst inv=a src=spine cmd=ld\n"
        "START pid=3 ppid=1 ts=5.000000 element=e.bst inv=a src=hook cmd=ld\n"
        "END pid=2 ppid=1 ts=6.000000 element=e.bst inv=d src=hook exit=0 cmd=cc\n"
        "END pid=3 ppid=1 ts=7.000000 element=e.bst inv=a src=spine exit=0 cmd=ld\n"
        "END pid=3 ppid=1 ts=7.000000 element=e.bst inv=a src=hook exit=0 cmd=ld\n"
    )
    (tmp_path / "ties.log").write_text(text)
    return str(tmp_path / "ties.log")


class TestTheOrderKey:
    def test_a_spine_led_entry_comes_before_a_hook_left_one_on_an_equal_start(self, tmp_path):
        log = _equal_starts(tmp_path)
        parts = [tracer.shard_records(log, shard, 2) for shard in range(2)]
        assert [bytes(part[0]._kind) for part in parts] == [b"\x01", b"\x00"], "a shard with no spine is all kind 1"
        assert parts[0][0]._seq[0] < parts[1][0]._seq[0], "the hook-left entry must sit earlier in the log"
        stores = [part[0] for part in parts]
        keyed = sorted((store.order_key(i), n, i) for n, store in enumerate(stores) for i in range(len(store)))
        merged = [stores[n].record(i) for _key, n, i in keyed]
        with open(log) as handle:
            records = sorted(tracer.stream_records(tracer.stream_trace_events(handle)), key=lambda r: r["start_ts"])
        assert merged == tracer.merge_record_streams(records)
        assert [entry["coverage"] for entry in merged] == [tracer.COVERAGE_BOTH, tracer.COVERAGE_HOOK_ONLY]


def _hook_only_extremes(tmp_path):
    """Sandbox `a`: hook-only pids 2 and 4, pid 4 from 5.0 to 105.0; pids 1 and 3 with the spine inside it."""

    def line(kind, pid, ts, src):
        return f"{kind} pid={pid} ppid=1 ts={ts:.6f} element=e.bst inv=a src={src} {'exit=0 ' * (kind == 'END')}cmd=cc"

    events = [
        ("START", 1, 10.0, "spine"),
        ("START", 1, 10.0, "hook"),
        ("END", 1, 11.0, "spine"),
        ("END", 1, 11.0, "hook"),
    ]
    events += [
        ("START", 2, 10.0, "hook"),
        ("END", 2, 10.5, "hook"),
        ("START", 3, 10.0, "spine"),
        ("END", 3, 10.2, "spine"),
    ]
    events += [("START", 4, 5.0, "hook"), ("END", 4, 105.0, "hook")]
    (tmp_path / "extremes.log").write_text("".join(line(*e) + "\n" for e in sorted(events, key=lambda e: e[2])))
    return str(tmp_path / "extremes.log")


class TestTheDurationPartials:
    @pytest.mark.parametrize("shards", [1, 2, 4])
    def test_a_shard_with_no_spine_gives_its_sandbox_extremes(self, tmp_path, shards):
        log = _hook_only_extremes(tmp_path)
        durations = tracer._SandboxDurations()
        for shard in range(shards):
            durations.merge(pickle.loads(pickle.dumps(tracer.shard_records(log, shard, shards)))[1])
        assert durations.finish() == _reference_durations(log) == {"a": 100.0}


def test_one_shard_with_nothing_to_correlate_packs_each_record_once(capture, monkeypatch):
    """No invocation log on one core: `merged()` streams the plan, no joined second store."""
    log = capture[0]
    with open(log) as handle:
        records = len(list(tracer.stream_records(tracer.stream_trace_events(handle))))
    appended, real_append = [], tracer.PackedRecords.append
    monkeypatch.setattr(tracer, "parallel_workers", lambda path: 1)
    monkeypatch.setattr(tracer.PackedRecords, "append", lambda self, r: appended.append(1) or real_append(self, r))
    report = tracer.load_and_summarize(log)
    assert len(appended) == records > report["process_count"] > 0

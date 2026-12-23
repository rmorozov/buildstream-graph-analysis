"""UX-3063: the report names the elements whose bazel actions no hook could see, and those no `--jobs` holds."""

import pytest

from tools.bst_native_build_tracer import Plane2Fold, _format_text, load_and_summarize

HOOK, SPINE = "", " src=spine"
BUILD = "bazel --output_user_root /bazel-home build //:all"


def _log(tmp_path, *clients):
    """One sandbox per `(element, cmd, streams, framing)`, a gcc probe under each client."""
    lines = []
    for at, (element, cmd, streams, framing) in enumerate(clients):
        for pid, command, begin in ((10, cmd, 1.0), (11, "/usr/bin/gcc -c p.c", 1.2)):
            head = f"pid={pid} ppid=2 ts={{}} element={element} inv=i{at}"
            cpu = " utime=0.01 stime=0.0 cutime=0.0 cstime=0.0 maxrss_kb=1 cmaxrss_kb=0"
            for src in streams:
                lines += [f"START {head.format(begin)}{src}{framing} cmd={command}"]
                end = f" utime=0.01 stime=0.0 exit=0{src}" if src else cpu
                lines += [f"END {head.format(begin + 0.5)}{end}{framing} cmd={command}"]
    log = tmp_path / "trace.log"
    log.write_text("\n".join(lines) + "\n")
    return str(log)


def _report(tmp_path, *clients):
    report = load_and_summarize(_log(tmp_path, *clients))
    assert report["process_count"] == 2 * len(clients), "the fixture does not read as written"
    return report, _format_text(report)


@pytest.mark.parametrize(
    "cmd,streams,framing,counts",
    [
        (BUILD, [HOOK], "", (1, 1, 1)),
        (BUILD, [HOOK, SPINE], "", (1, 0, 1)),
        (BUILD, [SPINE], "", (1, 0, 1)),
        (BUILD + " --jobs=4", [HOOK], "", (1, 1, 0)),
        (BUILD + " --jobs 4", [HOOK], "", (1, 1, 0)),
        (BUILD + " -j 4", [HOOK], "", (1, 1, 0)),
        (BUILD + " --jobs=auto", [HOOK], "", (1, 1, 1)),
        (BUILD + " --jobserver=4", [HOOK], "", (1, 1, 1)),
        (BUILD + " //t" * 1100, [SPINE], "", (1, 0, 0)),
        (BUILD + " //t\u00e9" * 680, [SPINE], "", (1, 0, 0)),
        (BUILD + " -- --jobs=4", [HOOK], "", (1, 1, 1)),
        (BUILD, [HOOK], " argv=cut", (1, 1, 0)),
        (BUILD, [HOOK], " argv=whole", (1, 1, 1)),
        ("/opt/bazel-9.0.0 test //...", [HOOK], "", (1, 1, 1)),
        ("bazelisk run //:x", [HOOK], "", (1, 1, 1)),
    ],
)
def test_a_client_is_counted(tmp_path, cmd, streams, framing, counts):
    report, _text = _report(tmp_path, ("b.bst", cmd, streams, framing))
    assert report["bazel"] == {"b.bst": dict(zip(("clients", "hook_only", "without_jobs"), counts, strict=True))}


@pytest.mark.parametrize(
    "cmd",
    [
        "bazel info output_base",
        "bazel shutdown",
        "bazel help build",
        "bazel query build",
        "bazel aquery --output build //x",
        "cp bazel-bin/build x",
        "/x/bazel.sh build",
    ],
)
def test_what_builds_nothing_is_not(tmp_path, cmd):
    report, text = _report(tmp_path, ("b.bst", cmd, [HOOK], ""))
    assert "bazel" not in report
    assert "Bazel:" not in text


def test_the_text_says_what_is_missing_and_how_to_bound_it(tmp_path):
    report, text = _report(
        tmp_path,
        ("blind.bst", BUILD + " --jobs=2", [HOOK], ""),
        ("wide.bst", BUILD, [HOOK, SPINE], ""),
        ("wide.bst", BUILD, [HOOK, SPINE], ""),
    )
    assert report["bazel"]["wide.bst"] == {"clients": 2, "hook_only": 0, "without_jobs": 2}
    missing, unbounded = [line for line in text.splitlines() if line.startswith("  bazel ran")]
    assert "in blind.bst and its actions are NOT in this report" in missing and "--trace-spine=auto" in missing
    assert "in wide.bst:" in unbounded and "`--jobs=${JOBS}`" in unbounded and "environment-nocache:" in unbounded
    assert "`on` where a script" in missing, "auto traces no command that does not name bazel"
    assert "--jobs=%{max-jobs}" not in text, "that spelling moves the cache key with the host's width"


@pytest.mark.parametrize(
    "census,wide,said",
    [
        ({"elements_at_risk": []}, [HOOK], "had nothing to miss"),
        ({"elements_at_risk": []}, [HOOK, SPINE], "found none among"),
        (None, [HOOK, SPINE], "blind spot does not apply"),
    ],
)
def test_no_line_says_nothing_was_missed_beside_a_hidden_client(tmp_path, census, wide, said):
    report, _text = _report(tmp_path, ("blind.bst", BUILD, [HOOK], ""), ("other.bst", "cc x.c", wide, ""))
    report["static_census"] = census
    assert said not in _format_text(report)
    report["bazel"].pop("blind.bst")
    assert said in _format_text(report)


def test_the_shards_add_their_clients():
    def shard(element, cmd):
        fold = Plane2Fold()
        record = {"element": element, "cmd": cmd, "pid": 10, "ppid": 2, "open": False}
        fold.add(record | {"start_ts": 1.0, "end_ts": 2.0, "duration_s": 1.0})
        return fold.partial()

    merged = Plane2Fold.merge([shard("a.bst", BUILD), shard("a.bst", BUILD + " --jobs=2"), shard("b.bst", BUILD)])
    assert merged.report()["bazel"] == {
        "a.bst": {"clients": 2, "hook_only": 2, "without_jobs": 1},
        "b.bst": {"clients": 1, "hook_only": 1, "without_jobs": 1},
    }

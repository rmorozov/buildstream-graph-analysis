"""UX-1573: an element's compiler-proper CPU is keyed by its own input path and split by source subtree.

The invariant (`source_subtree.invariant_holds`): per element and depth, the named subtrees, the rest and the
unkeyed bucket sum to the compiler-proper CPU, which is `binary_cost`'s compiler-proper rows (`cc1`, `cc1plus`,
`clang -cc1`, an in-driver clang). The shard half is `test_the_records_parse_in_pid_shards.py`'s.
"""

import pytest

from bga.correlate import _split_candidates
from tools import bst_native_build_tracer as tracer
from tools.native_trace import source_subtree

CC1PLUS = "/usr/libexec/gcc/x86_64-linux-gnu/13/cc1plus"
EL = "llvm.bst"


def _report(tmp_path, procs):
    """`procs`: `(cmd, cpu seconds)` or `(cmd, cpu seconds, {argv, src, pid, ppid, start, end})`, each one START
    and END in `EL` (hook unless `src` is `spine`); by default pid `n`, parent 2, from `n` s to `n + 0.5` s."""
    lines = []
    for n, (cmd, cpu, *given) in enumerate(procs, 10):
        at = {"argv": None, "src": None, "pid": n, "ppid": 2, "start": n, "end": n + 0.5, **(given[0] if given else {})}
        argv = (f" src={at['src']}" if at["src"] else "") + (f" argv={at['argv']}" if at["argv"] else "")
        head = f"pid={at['pid']} ppid={at['ppid']} ts={{:.6f}} element={EL} inv=inv-1"
        lines.append((at["start"], f"START {head.format(at['start'])}{argv} cmd={cmd}"))
        lines.append((at["end"], f"END {head.format(at['end'])} utime={cpu} stime=0.0{argv} cmd={cmd}"))
    lines = [line for _, line in sorted(lines, key=lambda entry: entry[0])]
    log = tmp_path / "plane2.log"
    log.write_text("".join(line + "\n" for line in lines))
    return tracer.load_and_summarize(str(log))


def _proper(path, extra=""):
    return f"{CC1PLUS} -quiet -I /src/include {path} -quiet -dumpbase x.cpp -dumpbase-ext .cpp {extra}-o /tmp/cc.s"


def _line(report):
    analysis = {
        "critical_path_detail": [{"element_uid": EL}],
        "elements": {"element_durations": {EL: 90}},
        "floors": {"t_infinity_observed": 100},
    }
    native = {**report, "per_element_parallelism": [{"element": EL, "mean_work_concurrency": 7.67}]}
    (finding,) = _split_candidates(analysis, native)
    return finding


def _check(block, report):
    """The invariant, and its whole against `binary_cost`'s compiler-proper rows."""
    assert source_subtree.invariant_holds(block), block
    rows = report["binary_cost"][EL]["binaries"]
    assert block["compiler_cpu_us"] == sum(r["cpu_us"] for r in rows if r["binary"] in ("cc1", "cc1plus"))


def test_two_subtrees_at_three_to_one_print_75_and_25(tmp_path):
    report = _report(
        tmp_path,
        [(_proper(f"/src/llvm/lib/Support/u{n}.cpp"), 3.0) for n in range(3)]
        + [(_proper("/src/clang/lib/Sema/s.cpp"), 3.0), ("/usr/bin/g++ -c /src/clang/lib/Sema/s.cpp", 0.0)],
    )
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    finding = _line(report)
    assert [(s["subtree"], s["share"]) for s in finding["compile_subtrees"]] == [("llvm", 0.75), ("clang", 0.25)]
    assert "llvm 9.0 s (75.0%), clang 3.0 s (25.0%)" in finding["title"], finding["title"]


def test_one_basename_in_two_subtrees_stays_apart(tmp_path):
    report = _report(tmp_path, [(_proper("/src/llvm/lib/Util.cpp"), 2.0), (_proper("/src/clang/lib/Util.cpp"), 1.0)])
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_2"]] == [
        ("llvm/lib", 2_000_000),
        ("clang/lib", 1_000_000),
    ]


def test_dot_dot_is_normalised_before_it_is_keyed(tmp_path):
    report = _report(
        tmp_path, [(_proper("/src/llvm/build/../lib/a.cpp"), 2.0), (_proper("/src/llvm/build/../tools/b.cpp"), 1.0)]
    )
    block = report["compile_cost_by_subtree"][EL]
    assert block["root"] == "/src/llvm"
    assert [r["subtree"] for r in block["depth_1"]] == ["lib", "tools"]


def test_relative_cut_and_pathless_go_to_the_published_unkeyed_bucket(tmp_path):
    report = _report(
        tmp_path,
        [
            (_proper("/src/llvm/lib/a.cpp"), 4.0),
            (_proper("../llvm/lib/b.cpp"), 1.0),
            (_proper("/src/llvm/lib/c.cpp"), 2.0, {"argv": "cut"}),
            (f"{CC1PLUS} -E -quiet -", 0.5),
            ("/usr/bin/clang-18 -cc1 -triple x86_64 -main-file-name d.cpp -x c++ /src/clang/lib/d.cpp", 1.0),
        ],
    )
    block = report["compile_cost_by_subtree"][EL]
    unkeyed = {"relative": 1, "argv_cut": 1, "pathless": 1, "outside_tree": 0}
    assert block["unkeyed"] == {"cpu_us": 3_500_000, "processes": 3, **unkeyed}
    assert block["compiler_cpu_us"] == 8_500_000
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("llvm", 4_000_000), ("clang", 1_000_000)]
    assert source_subtree.invariant_holds(block)
    assert _line(report)["title"].endswith("llvm 4.0 s (47.1%), clang 1.0 s (11.8%); 41.2% unattributed")


def test_subtrees_past_the_top_are_one_rest_row_and_still_conserve(tmp_path):
    n = source_subtree.TOP_SUBTREES + 4
    report = _report(tmp_path, [(_proper(f"/src/t{k:02d}/lib/a.cpp"), 1.0 + k) for k in range(n)])
    block = report["compile_cost_by_subtree"][EL]
    assert len(block["depth_1"]) == source_subtree.TOP_SUBTREES
    assert block["depth_1_rest"] == {"cpu_us": sum(int((1.0 + k) * 1e6) for k in range(4)), "subtrees": 4}
    _check(block, report)


def test_the_invariant_reads_every_part():
    block = {
        "compiler_cpu_us": 10,
        "unkeyed": {"cpu_us": 1},
        **{f"depth_{d}": [{"cpu_us": 6}] for d in source_subtree.DEPTHS},
        **{f"depth_{d}_rest": {"cpu_us": 3} for d in source_subtree.DEPTHS},
    }
    assert source_subtree.invariant_holds(block)
    for part in ("unkeyed", "depth_1_rest", "depth_2_rest"):
        assert not source_subtree.invariant_holds({**block, part: {"cpu_us": 4}}), part


def test_a_clang_driver_that_compiles_in_process_is_the_compiler_proper(tmp_path):
    """Default clang runs no `-cc1` child; the driver's `-MD` takes no value, and its first input is the key."""
    report = _report(
        tmp_path,
        [
            ("/usr/bin/clang++ -c -MD /src/llvm/lib/a.cpp /src/clang/lib/b.cpp -o a.o", 4.0),
            (_proper("/src/clang/tools/c.cpp"), 1.0),
            ("/usr/bin/clang++ -o prog a.o", 2.0),
        ],
    )
    block = report["compile_cost_by_subtree"][EL]
    assert source_subtree.invariant_holds(block)
    assert block["compiler_cpu_us"] == 5_000_000
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("llvm", 4_000_000), ("clang", 1_000_000)]


def test_a_driver_with_a_cc1_child_is_counted_once_by_the_child(tmp_path):
    child = "/usr/lib/llvm-18/bin/clang -cc1 -triple x86_64 -main-file-name d.cpp -x c++ /src/clang/lib/d.cpp"
    report = _report(
        tmp_path,
        [
            ("/usr/bin/clang++ -c /src/clang/lib/d.cpp -o d.o", 0.01, {"pid": 40, "start": 1.0, "end": 9.0}),
            (child, 3.0, {"pid": 41, "ppid": 40, "start": 2.0, "end": 8.0}),
            ("/usr/bin/clang++ -c /src/llvm/lib/e.cpp -o e.o", 1.0, {"pid": 40, "start": 10.0, "end": 11.0}),
        ],
    )
    block = report["compile_cost_by_subtree"][EL]
    assert block["compiler_cpu_us"] == 4_000_000, "the driver of a -cc1 child counted, or a reused pid's dropped"
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("clang", 3_000_000), ("llvm", 1_000_000)]


#: Every separate-value option ahead of the input, each value source-suffixed under `/gen`.
_VALUES = (
    "-D FOO=bar.cpp -U BAZ.c -I /gen/x.h -isystem /gen/y.hpp -iquote /gen/q.h -idirafter /gen/z.h "
    "-include /gen/config.h -imacros /gen/m.h -Xclang /gen/x.cpp -MF /gen/dep.c -MT /gen/t.cpp -MQ /gen/q.cpp "
    "-dumpbase /gen/b.cpp -dumpdir /gen/d.c -main-file-name /gen/m.cpp -o /gen/out.ii -x c++"
)


def test_option_values_are_never_the_input(tmp_path):
    report = _report(
        tmp_path,
        [(f"{CC1PLUS} {_VALUES} /src/llvm/lib/a.cpp", 3.0), (f"{CC1PLUS} {_VALUES} /src/clang/lib/b.cpp", 1.0)],
    )
    block = report["compile_cost_by_subtree"][EL]
    assert block["root"] == "/src"
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_2"]] == [
        ("llvm/lib", 3_000_000),
        ("clang/lib", 1_000_000),
    ]


def test_a_stray_input_outside_the_tree_moves_no_root(tmp_path):
    report = _report(
        tmp_path,
        [
            (_proper("/src/llvm/lib/a.cpp"), 6.0),
            (_proper("/src/clang/lib/b.cpp"), 2.0),
            (_proper("/tmp/x.ii"), 1.0),
            (_proper("/src/llvm/../../etc/e.cpp"), 1.0),
        ],
    )
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert block["root"] == "/src"
    assert (block["unkeyed"]["outside_tree"], block["unkeyed"]["cpu_us"]) == (2, 2_000_000)
    assert _line(report)["title"].endswith("llvm 6.0 s (60.0%), clang 2.0 s (20.0%); 20.0% unattributed")


def test_an_input_at_the_root_is_the_top_level_row(tmp_path):
    report = _report(tmp_path, [(_proper("/src/a.cpp"), 1.0), (_proper("/src/llvm/lib/b.cpp"), 3.0)])
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("llvm", 3_000_000), (".", 1_000_000)]
    assert _line(report)["title"].endswith("llvm 3.0 s (75.0%), (top level) 1.0 s (25.0%)")


@pytest.mark.parametrize(
    "scratch",
    [
        "/b/_builddir/meson-private/tmpfj9kb1nk/testfile.c",
        "/b/_builddir/meson-private/sanitycheckc.c",
        "/b/_builddir/tmp-introspectu3xheg46/Fwupd-2.0.c",
        "/b/_builddir/CMakeFiles/CMakeScratch/TryCompile-q1/src.c",
        "/b/_builddir/CMakeFiles/3.31.2/CompilerIdC/CMakeCCompilerId.c",
        "/b/x.dir/_b/CMakeFiles/CMakeTmp/testCCompiler.c",
        "/tmp/ffconf.ycRv8Gx9/test.c",
    ],
)
def test_a_build_systems_probe_is_no_source_subtree(tmp_path, scratch):
    """UX-4466: a probe is compiled by a full path, so alone it set the root and gave the row its names."""
    alone = _report(tmp_path, [(_proper(scratch), 1.0), (_proper("../src/a.c"), 9.0)])
    block = alone["compile_cost_by_subtree"][EL]
    _check(block, alone)
    assert block["depth_1"] == [] and block["unkeyed"]["cpu_us"] == 10_000_000
    assert _line(alone)["title"].endswith("by source subtree: 100.0% unattributed")

    beside = _report(tmp_path, [(_proper(scratch), 1.0), (_proper("/b/lib/a.c"), 2.0), (_proper("/b/app/a.c"), 1.0)])
    block = beside["compile_cost_by_subtree"][EL]
    _check(block, beside)
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("lib", 2_000_000), ("app", 1_000_000)]


@pytest.mark.parametrize("source", ["/b/tmp/a.c", "/b/build/CMakeFiles/app.dir/cmake_pch.hxx.cxx", "/tmpl/a.c"])
def test_a_folder_that_only_looks_like_a_probes_is_kept(source):
    assert not source_subtree.is_scratch(source_subtree.directory_key(source))


def test_the_line_names_three_subtrees_with_cpu(tmp_path):
    procs = [(_proper(f"/src/{name}/a.cpp"), cpu) for name, cpu in (("a", 4.0), ("b", 3.0), ("c", 2.0), ("d", 1.0))]
    report = _report(tmp_path, [*procs, (_proper("/src/e/a.cpp"), 0.0)])
    assert [r["subtree"] for r in report["compile_cost_by_subtree"][EL]["depth_1"]] == ["a", "b", "c", "d", "e"]
    assert [s["subtree"] for s in _line(report)["compile_subtrees"]] == ["a", "b", "c"]
    two = _report(tmp_path, [(_proper("/src/a/a.cpp"), 3.0), (_proper("/src/b/a.cpp"), 0.0)])
    assert [s["subtree"] for s in _line(two)["compile_subtrees"]] == ["a"]
    assert _line(two)["title"].endswith("by source subtree: a 3.0 s (100.0%)")


def _pair(tmp_path, hook_cmd, spine_cmd, argv):
    """One pid recorded by both streams (the hook with `argv`, the spine 0.1 ms later with its own cmd), beside
    a hook-only 1 s process under `/src/clang`."""
    at = {"pid": 10, "start": 10.0, "end": 10.5}
    return _report(
        tmp_path,
        [
            (hook_cmd, 2.0, {**at, "argv": argv}),
            (spine_cmd, 2.0, {**at, "start": 10.0001, "src": "spine"}),
            (_proper("/src/clang/lib/b.cpp"), 1.0, {"pid": 11, "start": 11, "end": 11.5}),
        ],
    )


def test_a_hook_whole_argv_beats_the_spines_4095_byte_cut(tmp_path):
    includes = " ".join(f"-I /src/llvm/include/dir{n:04d}" for n in range(180))
    whole = f"{CC1PLUS} -quiet {includes} /src/llvm/lib/Support/a.cpp -quiet -o /tmp/cc.s"
    assert len(whole) > 5 * 1024
    report = _pair(tmp_path, whole, whole[:4095], "whole")
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert block["unkeyed"]["cpu_us"] == 0
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("llvm", 2_000_000), ("clang", 1_000_000)]
    assert report["binary_cost"][EL]["binaries"][0]["binary"] == "cc1plus"


def test_a_hook_argv_cut_with_a_spine_partner_is_counted_under_argv_cut(tmp_path):
    report = _pair(tmp_path, _proper("/src/llvm/lib/a.cpp"), _proper("/src/llvm/lib/a.cpp"), "cut")
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert block["unkeyed"]["argv_cut"] == 1 and block["unkeyed"]["cpu_us"] == 2_000_000
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [(".", 1_000_000)]


def test_a_framed_input_with_a_space_keeps_its_directory(tmp_path):
    """UX-1771: the hook frames `lib space` as `lib\\x20space`; the display string's split would cut it in two."""
    report = _report(
        tmp_path,
        [
            (_proper(r"/src/llvm/lib\x20space/a.cpp"), 2.0, {"argv": "whole"}),
            (_proper("/src/llvm/lib/b.cpp"), 1.0),
        ],
    )
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert block["unkeyed"]["cpu_us"] == 0
    assert [(r["subtree"], r["cpu_us"]) for r in block["depth_1"]] == [("lib space", 2_000_000), ("lib", 1_000_000)]


def test_a_spine_partner_takes_the_hooks_decoded_words(tmp_path):
    spaced = _proper(r"/src/llvm/lib\x20space/a.cpp")
    report = _pair(tmp_path, spaced, _proper("/src/llvm/lib space/a.cpp"), "whole")
    block = report["compile_cost_by_subtree"][EL]
    _check(block, report)
    assert block["unkeyed"]["cpu_us"] == 0

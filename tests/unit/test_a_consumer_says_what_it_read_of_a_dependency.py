"""UX-1802: a `used` row says what class of file its consumer opened, and which consumers read the interface alone.

The real hook under a real cc, ld and install over one library, then hand-written logs for each class and for each
reading that must withhold `interface_only`: a missed read would make it falsely true.
"""

import os
import pickle
import shlex
import shutil
import subprocess

import pytest

from bga import disclosure
from tools import bst_native_build_tracer as tracer
from tools.native_trace import prebuilt

CC = shutil.which("cc") or shutil.which("gcc")
HEADER_SUFFIXES = ("h", "hh", "hpp", "hxx", "h++", "H", "inc", "inl", "ipp", "tcc")
STAGED = {
    f"/usr/{path}"
    for path in (
        "include/foo.h",
        "include/c++/vector",
        "include/libimpl.so",
        "include/bin/gen",
        "share/foo/impl.hpp",
        "lib/pkgconfig/foo.pc",
        "lib/libfoo.so",
        "lib/libfoo.so.1.2",
        "lib/libfoo.a",
        "lib/cmake/foo-config.cmake",
        "lib/libfoo.so.debug",
        "bin/footool",
        "bin/x86_64-linux-gnu-foocc-13",
        # `bst artifact list-contents` lists the directories too
        "include",
        "lib",
        "bin",
        "var/tmp",
        *(f"share/foo/a.{end}" for end in HEADER_SUFFIXES),
    )
}


def _block(pid, *paths, inv="1", element="app.bst", part=0, dirfd=0, dropped=0, stdio=" stdio=1"):
    head = f"OPENS pid={pid} element={element} inv={inv} unique={len(paths)} dropped={dropped} part={part}"
    return "".join([f"{head} relative=0 dirfd={dirfd} img=a{pid}{stdio}\n", *(f"{path}\n" for path in paths)])


def _start(pid, command, inv="1", element="app.bst"):
    return f"START pid={pid} ppid=1 ts=1.000000000 element={element} inv={inv} start=1 argv=whole cmd={command}\n"


def _end(pid, command, inv="1", element="app.bst"):
    return _start(pid, command, inv, element).replace("START", "END").replace("start=1", "utime=0.1 start=1")


def _ran(pid, command, *paths, inv="1", **more):
    return _start(pid, command, inv) + _end(pid, command, inv) + _block(pid, *paths, inv=inv, **more)


def _spine(event, pid, command, ending=""):
    """The kernel's own record of the same process, as `--trace-spine` adds it."""
    return f"{event} pid={pid} ppid=1 ts=1.000000000 element=app.bst inv=1 {ending}src=spine cmd={command}\n"


def _verdict(log, staged=STAGED, overrides=None, contents=None, declared=("foo.bst",)):
    opens = tracer.parse_open_lines(log.splitlines(keepends=True), overrides)
    contents = {"foo.bst": staged, **(contents or {})}
    return tracer.compute_declared_vs_used(opens, {"app.bst": list(declared)}, contents)


def _row(log, **more):
    (row,) = [row for row in _verdict(log, **more)["used"] if row["dependency"] == "foo.bst"]
    return {k: v for k, v in row["opened_by_class"].items() if v}, row["interface_only"], row.get("interface_doubt")


HEADER = _ran(3, "cc1 a.c", "/usr/libexec/cc1", "/usr/include/foo.h")


@pytest.fixture(scope="module")
def dep(tmp_path_factory):
    if CC is None:
        pytest.skip("no C compiler on PATH")
    top = tmp_path_factory.mktemp("dep")
    for name in ("include", "lib"):
        (top / name).mkdir()
    (top / "include" / "foo.h").write_text("int foo(void);\n")
    (top / "foo.c").write_text("int foo(void) { return 0; }\n")
    (top / "main.c").write_text("#include <foo.h>\nint main(void) { return foo(); }\n")
    subprocess.run([CC, "-shared", "-fPIC", "-o", "lib/libfoo.so", "foo.c"], cwd=top, check=True)
    subprocess.run([CC, "-c", "-Iinclude", "main.c"], cwd=top, check=True)
    cc, reason = prebuilt.compiler()
    assert cc, reason
    subprocess.run(prebuilt.hook_argv(cc, str(top / "hook.so")), check=True, capture_output=True)
    return top


@pytest.mark.parametrize(
    ("command", "classes", "interface_only"),
    [
        ("{cc} -c -I{dep}/include {dep}/main.c", {"header": 1}, True),
        ("{cc} {dep}/main.o -L{dep}/lib -lfoo", {"shared_library_linked": 1}, False),
        ("{cc} -fno-use-linker-plugin {dep}/main.o -L{dep}/include/../lib -lfoo", {"shared_library_linked": 1}, False),
        ("install {dep}/lib/libfoo.so copied.so", {"other": 1}, False),
        ("{cc} -c -I{dep}/include {dep}/main.c && install {dep}/lib/libfoo.so x.so", {"header": 1, "other": 1}, False),
    ],
    ids=["headers", "links", "links-without-the-plugin", "copies", "compiles-and-copies"],
)
def test_a_real_consumer_reads_as_what_it_did(dep, tmp_path, command, classes, interface_only):
    log = tmp_path / "trace.log"
    env = dict(os.environ, LD_PRELOAD=str(dep / "hook.so"), BST_TRACE_LOG=str(log), BST_TRACE_ELEMENT="app.bst")
    env.update(BST_TRACE_INVOCATION="1", BST_TRACE_OPENS="1")
    script = command.format(cc=shlex.quote(CC), dep=shlex.quote(str(dep)))
    subprocess.run(["sh", "-c", script], cwd=tmp_path, env=env, check=True, capture_output=True)
    staged = {str(dep / "include/foo.h"), str(dep / "lib/libfoo.so")}
    assert _row(log.read_text(), staged=staged) == (classes, interface_only, None)


@pytest.mark.parametrize(
    ("log", "classes"),
    [
        (_ran(3, "cp -r", "/usr/bin/cp", "/usr/include/foo.h", "/usr/include/c++/vector"), {"header": 2}),
        (_ran(3, "cc1plus", "/x/cc1plus", "/usr/share/foo/impl.hpp"), {"header": 1}),
        (_ran(3, "pkg-config foo", "/usr/bin/pkg-config", "/usr/lib/pkgconfig/foo.pc"), {"pkg_config": 1}),
        (_ran(3, "/usr/bin/ld.bfd -o a", "/usr/bin/ld.bfd", "/usr/lib/libfoo.so.1.2"), {"shared_library_linked": 1}),
        (_ran(3, "x86_64-linux-gnu-ld -o a", "/x/ld", "/usr/lib/libfoo.a"), {"static_library_linked": 1}),
        (_ran(3, "ld.lld-18 -o a", "/x/lld", "/usr/include/libimpl.so"), {"shared_library_linked": 1}),
        (_ran(3, "collect2 -o a", "/x/collect2", "/usr/lib/libfoo.so"), {"shared_library_linked": 1}),
        (_ran(3, "mold -o a", "/x/mold", "/usr/lib/libfoo.so"), {"shared_library_linked": 1}),
        (_ran(3, "gold -o a", "/x/gold", "/usr/lib/libfoo.so"), {"shared_library_linked": 1}),
        (_ran(3, "tar c", "/x/tar", *(f"/usr/share/foo/a.{end}" for end in HEADER_SUFFIXES)), {"header": 10}),
        (_ran(3, "build -o a", "/x/build", "/usr/lib/libfoo.a"), {"other": 1}),
        (_ran(3, "cat ld", "/x/cat", "/usr/lib/libfoo.so"), {"other": 1}),
        (_ran(3, "ld a.o", "/x/ld", "/usr/lib/libfoo.so.debug"), {"other": 1}),
        (_ran(3, "grep -r foo", "/x/grep", "/usr/include", "/usr/include/foo.h"), {"directory": 1, "header": 1}),
        (_ran(3, "ls", "/x/ls", "/usr/bin"), {"directory": 1}),
        (_ran(3, "cmake .", "/x/cmake", "/usr/lib/cmake/foo-config.cmake"), {"other": 1}),
        (_ran(3, "footool -v", "/usr/bin/footool"), {"executable_run": 1}),
        (_ran(3, "/usr/include/bin/gen", "/usr/include/bin/gen"), {"executable_run": 1}),
        (_ran(3, "foocc a.c", "/usr/bin/x86_64-linux-gnu-foocc-13"), {"executable_run": 1}),
        # `cat` seen before in this sandbox: its first path is what it read
        (_ran(3, "cat footool", "/usr/bin/footool"), {"other": 1}),
        (_ran(3, "foo x", "/usr/lib/cmake/foo-config.cmake"), {"other": 1}),
        # a fork child has no START of its own, and a later window does not open with the program
        (_block(9, "/usr/bin/footool"), {"other": 1}),
        (_ran(3, "footool", "/x/a") + _block(3, "/usr/bin/footool", part=1), {"other": 1}),
        # sh, then the ld it execs: one pid, two programs
        (_ran(3, "sh c", "/x/sh", "/usr/lib/libfoo.a") + _ran(3, "ld a.o", "/x/ld", "/usr/lib/libfoo.so"),
         {"other": 1, "shared_library_linked": 1}),
        # the same pid in another sandbox is another process
        (_start(3, "ld a.o", inv="2") + _end(3, "ld a.o", inv="2") + _ran(3, "cat x", "/usr/lib/libfoo.so"),
         {"other": 1}),
    ],
)  # fmt: skip
def test_each_file_falls_in_one_class(log, classes):
    got, interface_only, doubt = _row(log)
    assert got == classes
    assert (interface_only, doubt) == ({"directory"} != set(classes) <= {"header", "pkg_config", "directory"}, None)


def test_every_class_is_present_and_they_sum_to_the_files_opened():
    log = HEADER + _ran(4, "ld a.o", "/x/ld", "/usr/lib/libfoo.so")
    (row,) = _verdict(log)["used"]
    assert tuple(row["opened_by_class"]) == tracer.OPENED_CLASSES
    assert sum(row["opened_by_class"].values()) == row["opened_files"] == 2


def test_two_sandboxes_of_one_element_add_up():
    """A relabelled sandbox keeps its classes; a library linked in one and copied in the other is linked."""
    log = _ran(3, "ld a.o", "/x/ld", "/usr/lib/libfoo.so") + _ran(3, "cp", "/x/cp", "/usr/lib/libfoo.so", inv="2")
    log += _ran(5, "footool", "/usr/bin/footool", inv="7").replace("app.bst", "unknown")
    assert _row(log, overrides={"7": "app.bst"})[0] == {"shared_library_linked": 1, "executable_run": 1}


@pytest.mark.parametrize(
    ("log", "doubt"),
    [
        (HEADER + _start(4, "sh -c 'exec 3<lib'"), "1 process of this element ended without saying what it opened"),
        (HEADER + _start(4, "gdbus", inv="2"), "1 process of this element ended without saying what it opened"),
        (HEADER + _ran(4, "cp", "/x/cp", "/lib/libfoo.so"), "a file named libfoo.so was opened under a path"),
        (HEADER + _ran(4, "footool", "/bin/footool"), "a file named footool was opened under a path"),
        (HEADER + _ran(4, "cat", "/x/cat", "/lib/cmake/foo-config.cmake"), "/lib/cmake/foo-config.cmake was opened"),
        (HEADER + _ran(4, "tar c", "/x/tar", "/usr/lib", dirfd=2), "2 opens under a directory of this dependency"),
        (HEADER + _ran(4, "tar c", "/x/tar", "/usr/lib/", dirfd=2), "2 opens under a directory of this dependency"),
        (HEADER + _ran(4, "tar c", "/x/tar", "/lib", dirfd=2), "2 opens under a directory of this dependency"),
        (HEADER + _ran(4, "tar c", "/x/tar", "/usr", dirfd=2), "2 opens under a directory of this dependency"),
        (HEADER + _start(4, "a") + _start(5, "b", inv="2"), "2 processes of this element ended"),
        # the spine's END is the kernel's; the hook of a killed process wrote none
        (
            HEADER + _start(4, "sh c") + _spine("START", 4, "sh c") + _spine("END", 4, "sh c", "exit=signal:9 "),
            "1 process of this element",
        ),
        # a killed fork child has no START of the hook's
        (HEADER + _spine("END", 9, "sh c", "exit=signal:9 "), "1 process of this element"),
        # the killed process's pid, used again
        (
            HEADER + _start(4, "sh c").replace("start=1", "start=7") + _ran(4, "true", "/x/true"),
            "1 process of this element",
        ),
        # another element stages the path, but not for this consumer
        (HEADER + _ran(4, "cat", "/x/cat", "/opt/libfoo.so"), "a file named libfoo.so was opened under a path"),
    ],
    ids=[
        "killed",
        "killed-in-a-sandbox-of-its-own",
        "aliased-library",
        "aliased-program",
        "aliased-data",
        "directory-fd",
        "directory-with-a-slash",
        "aliased-directory",
        "a-directory-further-up",
        "killed-in-two-sandboxes",
        "killed-under-the-spine",
        "killed-fork-child-under-the-spine",
        "killed-and-its-pid-used-again",
        "a-strangers-library",
    ],
)
def test_a_read_the_capture_could_not_name_withholds_interface_only(log, doubt):
    classes, interface_only, said = _row(log, contents={"stranger.bst": {"/opt/libfoo.so"}})
    assert (classes.pop("header"), interface_only) == (1, False)
    assert set(classes) <= {"directory"}
    assert said.startswith(doubt)


@pytest.mark.parametrize(
    "log",
    [
        HEADER + _start(4, "sh c") + _start(4, "ld a.o") + _end(4, "ld a.o"),  # an exec is not a second process
        HEADER + _ran(4, "ls", "/x/ls", "/build", dirfd=2),
        HEADER + _ran(4, "ls", "/x/ls", "/usr/include/c++", dirfd=2),
        HEADER + _ran(4, "ls", "/x/ls", "/usr/include", "/usr/lib"),
        HEADER + _ran(4, "cat", "/x/cat", "/opt/libfoo.so", "/lib/libfoo.so.1.2"),  # another dependency's
        HEADER + _ran(4, "cat", "/x/cat", "/build/foo-config.cmake"),
        HEADER + _ran(4, "mktemp", "/x/mktemp", "/tmp"),
        HEADER + _ran(4, "cat", "/x/cat", "/lib/cmake/foo-config.cmake"),  # another dependency's
        HEADER + _start(4, "sleep 9", element="other.bst"),
        HEADER + _spine("START", 4, "static") + _spine("END", 4, "static", "exit=1 "),
    ],
    ids=[
        "exec",
        "directory-fd-elsewhere",
        "directory-fd-over-headers",
        "directories-by-name",
        "a-siblings-library",
        "its-own-data",
        "a-directory-of-the-host",
        "a-siblings-data",
        "not-its-own",
        "a-static-process-under-the-spine",
    ],
)
def test_a_read_that_is_accounted_for_does_not(log):
    contents = {
        "sibling.bst": {"/opt/libfoo.so", "/lib/libfoo.so.1.2", "/lib/cmake/foo-config.cmake"},
        "unread.bst": None,
    }
    assert _row(log, contents=contents, declared=("foo.bst", *contents))[1:] == (True, None)


def test_a_dependency_of_headers_alone_has_no_implementation_to_doubt():
    """As `bst artifact list-contents` lists it, each directory a line of its own."""
    staged = {"/usr", "/usr/include", "/usr/include/foo", "/usr/include/foo/foo.h"}
    log = _ran(3, "tar c", "/x/tar", "/usr", "/usr/include/foo/foo.h", dirfd=2)
    assert _row(log, staged=staged) == ({"directory": 1, "header": 1}, True, None)


def test_a_relabelled_sandboxs_killed_process_counts_for_its_element():
    killed = _start(4, "sh c", inv="7", element="unknown")
    assert _row(HEADER + killed)[1:] == (True, None)
    assert _row(HEADER + killed, overrides={"7": "app.bst"})[1] is False


def test_an_anonymized_bundle_knows_every_key_of_the_row():
    (row,) = _verdict(HEADER + _start(4, "sh c"))["used"]
    keys = {f"opened_by_class.{name}" for name in row.pop("opened_by_class")} | set(row)
    policy = disclosure.POLICIES["plane2/v4"]
    assert {key for key in keys if f"declared_vs_used.used[].{key}" not in policy} == set()


def test_a_log_of_a_hook_that_missed_stdio_gives_no_mark():
    """`bga capture report` reads a saved log, whose hook may be older than `UX-3290`; one such sandbox is enough."""
    old = _ran(3, "cc1 a.c", "/usr/libexec/cc1", "/usr/include/foo.h", stdio="")
    for log in (old, HEADER + _ran(3, "cc1 a.c", "/usr/include/foo.h", inv="2", stdio="")):
        classes, only, doubt = _row(log)
        assert (classes, only) == ({"header": 1}, False)
        assert "did not record the files read through `fopen`" in doubt


def test_the_text_report_counts_the_interface_only_edges():
    verdict = _verdict(HEADER)
    text = "\n".join(tracer._format_declared_vs_used(verdict))
    assert "1 of them read nothing but headers and .pc files" in text
    none = "\n".join(tracer._format_declared_vs_used(_verdict(_ran(3, "cat x", "/usr/lib/libfoo.so"))))
    assert "nothing but headers" not in none


def test_the_reader_still_pickles_for_a_worker():
    reader = tracer.OpensReader()
    list(reader.divert((HEADER + _start(4, "sh")).splitlines(keepends=True)))
    whole = pickle.loads(pickle.dumps(reader)).finish()["app.bst"]
    assert (sorted(whole["ran"]), whole["unended"]) == (["/usr/libexec/cc1"], 1)

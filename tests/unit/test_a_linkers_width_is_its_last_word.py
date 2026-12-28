"""UX-1487 (PR #361, second review): a linker's width is the wrapper's last word.
lld and gold expand an `@response` file in place and take the last width, so
the wrapper's `--threads`/`--thinlto-jobs` go after every recipe arg (before a
`--` gold honours), `-flavor X` stays argv[1] for LLVM 22's generic `lld`, and
ThinLTO's backend jobs are bounded by the same allocation. Real-lld cases plant
an invalid width in the response file or argv: lld validates only the last one.
Review 3: every arg past a `--` is verbatim; `-flavor link` and `lld-link`
take COFF's `/threads:W /opt:lldltojobs=W`. Codex: no recipe word is dropped.
Codex 2: a word gold reads as an option's value is never a `--` or a plugin.
Codex 3: gold's @files are read as gold reads them, a `--` in one inlined.
"""

import functools
import os
import re
import shutil
import string
import struct
import subprocess
from pathlib import Path

import pytest

from tests import jobserver_peak

WRAPPERS = jobserver_peak.WRAPPERS
BAD_RSP = "--threads=0 --thinlto-jobs=jobserver\n"  # lld 22 refuses both when they are the last word
pytestmark = pytest.mark.timeout(240)


def _run(cmd, **kw):
    return subprocess.run(cmd, capture_output=True, text=True, timeout=200, **kw)


def _argv_tool(tmp_path, name):
    """A shim `name` that records its argv; `--help` exits clean."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    out = tmp_path / "argv.log"
    shim = bin_dir / name
    shim.write_text(f'#!/bin/sh\ncase "$1" in --help|--version) exit 0 ;; esac\necho "$*" >> "{out}"\n')
    shim.chmod(0o755)
    return bin_dir, out


def _real_lld(tmp_path, name):
    """The pinned lld 22 under `name`: its shim passes `$0` as argv[0], so `lld` is the generic driver."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    shim = bin_dir / name
    shim.write_text(Path(jobserver_peak.client("ld.lld")).read_text())
    shim.chmod(0o755)
    return bin_dir


def _serial_env(bin_dir):
    return {**jobserver_peak.clean_env([WRAPPERS, bin_dir]), "MAKELEVEL": "1", "MAKEFLAGS": ""}


def _pooled(tmp_path, bin_dir, recipe, dirs=()):
    """make 4.4 -j3 on a pipe runs `recipe` once; returns the finished process."""
    (tmp_path / "Makefile").write_text(f"all:\n\t+{recipe}\n")
    make = str(jobserver_peak.client("make"))
    return _run(
        [make, "-j3", "--jobserver-style=pipe", "-C", str(tmp_path)],
        env=jobserver_peak.clean_env([WRAPPERS, *dirs, bin_dir]),
    )


def _logged(out):
    return out.read_text().split("\n")[:-1]


def test_a_response_file_comes_before_the_serial_pin(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _run(["ld.lld", "@link.rsp", "a.o"], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == ["@link.rsp a.o --threads=1 --thinlto-jobs=1"]


def test_a_response_file_comes_before_the_pooled_width(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _pooled(tmp_path, bin_dir, "ld.lld @link.rsp a.o")
    assert done.returncode == 0, done.stderr
    (line,) = _logged(out)
    assert line in {f"@link.rsp a.o --threads={w} --thinlto-jobs={w}" for w in (1, 2, 3)}, line


# The recipe's own widths, kept on the argv now (codex on PR #361), in their separate-operand spellings too.
BAD_ARGV = "--threads 0 -plugin-opt jobs=jobserver --plugin-opt=jobs=jobserver"


@pytest.mark.parametrize("where", ["@bad.rsp", BAD_ARGV])
@pytest.mark.parametrize("path", ["serial", "pooled"])
def test_real_lld_22_takes_the_wrappers_width_over_the_recipes(tmp_path, path, where):
    """A `--threads=0` or `--thinlto-jobs=jobserver` lld read last is an error: the run passing proves ours was last."""
    bin_dir = _real_lld(tmp_path, "ld.lld")
    (tmp_path / "bad.rsp").write_text(BAD_RSP)
    if path == "serial":
        done = _run(["ld.lld", "-v", *where.split()], cwd=tmp_path, env=_serial_env(bin_dir))
    else:
        done = _pooled(tmp_path, bin_dir, f"ld.lld -v {where}")
    assert done.returncode == 0, done.stderr
    assert "LLD 22" in done.stdout


def test_generic_lld_keeps_flavor_first(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "lld")
    done = _run(["lld", "-flavor", "gnu", "a.o"], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == ["-flavor gnu a.o --threads=1 --thinlto-jobs=1"]


def test_real_generic_lld_22_still_sees_its_flavor(tmp_path):
    """LLVM 22's dispatcher reads `-flavor` at argv[1] only; anything before it is 'lld is a generic driver'."""
    bin_dir = _real_lld(tmp_path, "lld")
    done = _run(["lld", "-flavor", "gnu", "-v"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert "generic driver" not in done.stderr


@pytest.mark.parametrize(
    "given",
    ["--thinlto-jobs=8", "--plugin-opt=jobs=8", "-plugin-opt=jobs=8", "-plugin-opt jobs=8", "--plugin-opt jobs=8"],
)
def test_thinlto_jobs_are_bounded_by_the_serial_pin(tmp_path, given):
    """lld sets ThinLTO jobs from `--threads`, then from the last `--thinlto-jobs` (or `-plugin-opt=jobs=` alias):
    the recipe's stays, ours is the last word (codex on PR #361: a word dropped as a width may be an operand)."""
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _run(["ld.lld", "--threads=1", *given.split(), "bitcode.o"], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == [f"--threads=1 {given} bitcode.o --threads=1 --thinlto-jobs=1"]


def test_thinlto_jobs_follow_the_pooled_width(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "ld.lld")
    done = _pooled(tmp_path, bin_dir, "ld.lld --thinlto-jobs=64 bitcode.o")
    assert done.returncode == 0, done.stderr
    (line,) = _logged(out)
    jobs = [arg for arg in line.split() if "jobs=" in arg]
    assert jobs[:-1] == ["--thinlto-jobs=64"] and jobs[-1] in {f"--thinlto-jobs={w}" for w in (1, 2, 3)}, line
    assert line.split()[-2:] == [f"--threads={jobs[-1].split('=')[1]}", jobs[-1]], "one allocation, the last word"


@pytest.mark.parametrize(
    "given,want",
    [
        ("-plugin p.so -plugin-opt=jobs=8 a.o", "-plugin p.so -plugin-opt=jobs=8 a.o --no-threads -plugin-opt=jobs=1"),
        ("-plugin p.so -plugin-opt jobs=8 a.o", "-plugin p.so -plugin-opt jobs=8 a.o --no-threads -plugin-opt=jobs=1"),
        ("a.o", "a.o --no-threads"),  # gold refuses a -plugin-opt with no -plugin: none is invented
        # Review 4: LLVMgold takes the last jobs=, one in an @rsp too; GCC's plugin would open `jobs=1` as a file.
        ("-plugin /l/LLVMgold.so @o.rsp x.o", "-plugin /l/LLVMgold.so @o.rsp x.o --no-threads -plugin-opt=jobs=1"),
        ("--plugin=/l/LLVMgold-18.so a.o", "--plugin=/l/LLVMgold-18.so a.o --no-threads -plugin-opt=jobs=1"),
        ("-plugin /g/liblto_plugin.so @o.rsp a.o", "-plugin /g/liblto_plugin.so @o.rsp a.o --no-threads"),
        (
            "-plugin /l/LLVMgold.so --plugin /g/liblto_plugin.so a.o",
            "-plugin /l/LLVMgold.so --plugin /g/liblto_plugin.so a.o --no-threads",
        ),
        # Codex 8: a jobs= belongs to the plugin before it, so LLVMgold's never makes GCC's last plugin take ours.
        (
            "-plugin /l/LLVMgold.so -plugin-opt=jobs=8 -plugin /g/liblto_plugin.so a.o",
            "-plugin /l/LLVMgold.so -plugin-opt=jobs=8 -plugin /g/liblto_plugin.so a.o --no-threads",
        ),
        (
            "-plugin /l/LLVMgold.so -plugin-opt jobs=8 --plugin=/g/liblto_plugin.so a.o",
            "-plugin /l/LLVMgold.so -plugin-opt jobs=8 --plugin=/g/liblto_plugin.so a.o --no-threads",
        ),
        ("@o.rsp a.o", "@o.rsp a.o --no-threads"),
        ("a.o -- b.o", "a.o --no-threads -- b.o"),  # past `--` gold reads only files
        # Codex 3: gold reads an @file in place, so a plugin it names is the plugin, and a `--` in it ends the options.
        ("@p.rsp a.o", "@p.rsp a.o --no-threads -plugin-opt=jobs=1"),
        ("@pv.rsp /l/LLVMgold.so a.o", "@pv.rsp /l/LLVMgold.so a.o --no-threads -plugin-opt=jobs=1"),
        ("a.o @dd.rsp", "a.o -o out --no-threads -- b.o"),
        # Not inlined: execve refuses a word over 128 KiB, and past 1 MiB in all (half ARG_MAX) ours goes before it.
        ("a.o @long.rsp", "a.o --no-threads @long.rsp"),
        ("a.o @many.rsp", "a.o --no-threads @many.rsp"),
    ],
)
def test_gold_takes_its_width_last_and_bounds_a_plugins_jobs(tmp_path, given, want):
    bin_dir, out = _argv_tool(tmp_path, "ld.gold")
    for name, text in {
        "p.rsp": "-plugin /l/LLVMgold.so\n",
        "pv.rsp": "-plugin\n",
        "dd.rsp": "-o out -- b.o\n",
        "long.rsp": f"-o out -- {'b' * 2**17}.o\n",
        "many.rsp": "-- " + " ".join(f"o{i}.o" for i in range(2**16)),
    }.items():
        (tmp_path / name).write_text(text)
    done = _run(["ld.gold", *given.split()], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    assert _logged(out) == [want]


PAST_DASHES = ["--threads=8", "--no-threads", "--thread-count", "4", "-j8", "-plugin-opt=jobs=8"]
DASHES_WIDTH = {"ld.gold": "--no-threads", "mold": "--threads=1"}


@pytest.mark.parametrize("shell", ["sh", "bash"])
@pytest.mark.parametrize("tool", ["ld.gold", "ld.lld", "mold", "ninja"])
def test_every_arg_past_a_double_dash_is_kept_verbatim(tmp_path, tool, shell):
    """Review 3: past `--` gold and ninja read only operands, so a file named like a width is a file; lld 22
    refuses a `--`, so one it links with is an operand and its width goes last."""
    bin_dir, out = _argv_tool(tmp_path, tool)
    done = _run([shell, str(WRAPPERS / tool), "-r", "-o", "out", "--", *PAST_DASHES], env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    rest = " ".join(PAST_DASHES)
    want = f"-j 1 -r -o out -- {rest}" if tool == "ninja" else f"-r -o out {DASHES_WIDTH.get(tool)} -- {rest}"
    if tool == "ld.lld":
        want = f"-r -o out -- {rest} --threads=1 --thinlto-jobs=1"
    assert _logged(out) == [want]


def _coff_dirs(tmp_path, name, real=False):
    """The real tool's directory; `lld-link` is the shipped wrapper itself (review 4), no symlink to `lld`."""
    assert (WRAPPERS / name).is_file() and not (WRAPPERS / name).is_symlink()
    return [_real_lld(tmp_path, name) if real else _argv_tool(tmp_path, name)[0]]


@pytest.mark.parametrize(
    "argv,want",
    [
        (
            "lld -flavor link /threads:8 -THREADS:3 /?Threads:2 /opt:lldltojobs=64 a.obj",
            "-flavor link /threads:8 -THREADS:3 /?Threads:2 /opt:lldltojobs=64 a.obj /threads:1 /opt:lldltojobs=1",
        ),
        ("lld -flavor LINK a.obj -- /threads:9", "-flavor LINK a.obj -- /threads:9 /threads:1 /opt:lldltojobs=1"),
        ("lld-link /threads:8 a.obj --threads=4", "/threads:8 a.obj --threads=4 /threads:1 /opt:lldltojobs=1"),
        ("lld -flavor gnu /threads:8 a.o", "-flavor gnu /threads:8 a.o --threads=1 --thinlto-jobs=1"),
        ("lld-link -flavor gnu a.o", "-flavor gnu a.o --threads=1 --thinlto-jobs=1"),
        # Review 4: COFF parses past `--` and takes no value from the next word, so neither hides a width.
        ("lld-link a.obj -- -threads:9", "a.obj -- -threads:9 /threads:1 /opt:lldltojobs=1"),
        ("lld-link -plugin /threads:8 a.obj", "-plugin /threads:8 a.obj /threads:1 /opt:lldltojobs=1"),
    ],
)
def test_lld_link_gets_its_width_in_coff_syntax(tmp_path, argv, want):
    """COFF takes the last `/threads:N`, any case, and only warns on `--`: the recipe's stays, ours goes last."""
    name, *args = argv.split()
    dirs = _coff_dirs(tmp_path, name)
    done = _run([name, *args], env={**jobserver_peak.clean_env([WRAPPERS, *dirs]), "MAKELEVEL": "1", "MAKEFLAGS": ""})
    assert done.returncode == 0, done.stderr
    assert _logged(tmp_path / "argv.log") == [want]


def test_lld_link_in_a_pool_gets_the_pooled_coff_width(tmp_path):
    bin_dir, out = _argv_tool(tmp_path, "lld")
    done = _pooled(tmp_path, bin_dir, "lld -flavor link /threads:64 a.obj")
    assert done.returncode == 0, done.stderr
    (line,) = _logged(out)
    assert line in {f"-flavor link /threads:64 a.obj /threads:{w} /opt:lldltojobs={w}" for w in (1, 2, 3)}, line


@pytest.mark.parametrize("name", ["lld", "lld-link"])
@pytest.mark.parametrize("path", ["serial", "pooled"])
def test_real_lld_22_links_coff_with_the_wrappers_width_last(tmp_path, name, path):
    """A `/threads:0` read last is an error, and `/opt:lldltojobs=` is checked wherever it is: rc 0 is ours, last."""
    dirs = _coff_dirs(tmp_path, name, real=True)
    # The smallest COFF object lld 22 links: an x86-64 file header, no sections, no symbols.
    (tmp_path / "e.obj").write_bytes(struct.pack("<HHIIIHH", 0x8664, 0, 0, 0, 0, 0, 0))
    (tmp_path / "bad.rsp").write_text("/threads:0\n")
    recipe = f"{name} {'-flavor link ' if name == 'lld' else ''}/dll /noentry /out:x.dll @bad.rsp -THREADS:0 e.obj"
    if path == "serial":
        env = {**jobserver_peak.clean_env([WRAPPERS, *dirs]), "MAKELEVEL": "1", "MAKEFLAGS": ""}
        done = _run(recipe.split(), cwd=tmp_path, env=env)
    else:
        done = _pooled(tmp_path, dirs[-1], recipe, dirs[:-1])
    assert done.returncode == 0, done.stderr
    assert (tmp_path / "x.dll").is_file()


CC = shutil.which("cc") or shutil.which("gcc")
# An output name spelled like a width (codex on PR #361): `-o --threads=8` once lost its operand to the drop.
# Codex 2: a word gold's grammar takes as a value (`-o --`, `-Map --`, `-so --`) is no `--`, plugin or `jobs=`.
OPERANDS = [
    ("-o --", "--"),
    ("-o --plugin-opt=jobs=8", "--plugin-opt=jobs=8"),
    ("--output --", "--"),
    ("-o o.o -Map --", "--"),
]
NAMED_LIKE_A_WIDTH = (
    [("ld.lld", f"-o {n}", n) for n in ("--threads=8", "--thinlto-jobs=8", "--no-threads")]
    + [("ld.gold", f"-o {n}", n) for n in ("--threads=8", "--no-threads", "--thread-count", "--thread-count-initial")]
    + [("ld.gold", "-o --threads", "--threads"), ("ld.gold", "-o --plugin=LLVMgold.so", "--plugin=LLVMgold.so")]
    + [("ld.gold", "-o -plugin --", "-plugin"), ("ld.gold", "-so --", "--"), ("ld.lld", "-o -plugin", "-plugin")]
    + [(tool, opts, name) for tool in ("ld.lld", "ld.gold") for opts, name in OPERANDS]
)


def _relocatable_link(tmp_path, tool, opts, wrapped, pooled, files=(), tail="a.o", gold=None):
    """`<tool> -r <opts> a.o` under make -j1 (no auth) or make -j3, bare or wrapped; returns (rc, stderr, written)."""
    where = tmp_path / ("wrapped" if wrapped else "bare")
    bin_dir = where / "bin"
    bin_dir.mkdir(parents=True)
    for name, text in files:
        (where / name).write_text(text)
    if tool == "ld.lld":
        _real_lld(where, "ld.lld")
    else:
        (bin_dir / "ld.gold").symlink_to(gold or jobserver_peak.client("ld.gold"))
    (where / "a.c").write_text("int f(int x) { return x; }\n")
    assert _run([CC, "-c", "a.c", "-o", "a.o"], cwd=where).returncode == 0
    env = jobserver_peak.clean_env([WRAPPERS, bin_dir] if wrapped else [bin_dir])
    if pooled:
        (where / "Makefile").write_text(f"all:\n\t+@{tool} -r {opts} {tail}\n")
        make = str(jobserver_peak.client("make"))
        done = _run([make, "-j3", "--jobserver-style=pipe", "--no-print-directory", "-C", str(where)], env=env)
    else:
        argv = [tool, "-r", *opts.split(), *tail.split()]
        done = _run(argv, cwd=where, env={**env, "MAKELEVEL": "1", "MAKEFLAGS": "-j1"})
    stderr = done.stderr.replace(str(where), "<where>")
    return done.returncode, stderr, sorted(p.name for p in where.iterdir() if p.name.startswith("-"))


@pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
@pytest.mark.parametrize("path", ["serial", "pooled"])
@pytest.mark.parametrize("tool,opts,name", NAMED_LIKE_A_WIDTH)
def test_an_output_named_like_a_width_links_as_it_does_bare(tmp_path, tool, opts, name, path):
    bare = _relocatable_link(tmp_path, tool, opts, wrapped=False, pooled=path == "pooled")
    assert bare == (0, "", [name]), bare
    assert _relocatable_link(tmp_path, tool, opts, wrapped=True, pooled=path == "pooled") == bare


# Codex 3 on PR #361: gold expands an @file before it parses, so the scan reads the expanded words; a `--` inside one is
# inlined with ours before it, and a value option left with nothing takes no width of ours (gold refuses it bare).
RSP_ROWS = {
    "a double dash in an @file": ("ld.gold", "@r.rsp", {"r.rsp": "-o --threads=8 --\n"}, "a.o", 0, ["--threads=8"]),
    "-o last in an @file, a width-named file next": (
        "ld.gold",
        "@o.rsp --threads=8",
        {"o.rsp": "-o\n"},
        "a.o",
        0,
        ["--threads=8"],
    ),
    "-o last in an @file, a double dash next": ("ld.gold", "@o.rsp --", {"o.rsp": "-o\n"}, "a.o", 0, ["--"]),
    "-o last in the last @file": ("ld.gold", "a.o @o.rsp", {"o.rsp": "-o\n"}, "", 1, []),
    "-o last on the argv": ("ld.gold", "a.o -o", {}, "", 1, []),
    "a nested @file holding a double dash": (
        "ld.gold",
        "@n.rsp",
        {"n.rsp": "@r.rsp\n", "r.rsp": "-o --no-threads --\n"},
        "a.o",
        0,
        ["--no-threads"],
    ),
    "quoted words with blanks": (
        "ld.gold",
        "@q.rsp",
        {"q.rsp": "-o \"--threads  8\" '--'\n"},
        "a.o",
        0,
        ["--threads  8"],
    ),
    "an unreadable @file": ("ld.gold", "-o --threads=8 @gone.rsp", {}, "a.o", 1, []),
    "lld: -o last in an @file, a width-named file next": (
        "ld.lld",
        "@o.rsp --threads=8",
        {"o.rsp": "-o\n"},
        "a.o",
        0,
        ["--threads=8"],
    ),
    "lld: quoted words with blanks": ("ld.lld", "@q.rsp", {"q.rsp": "-o '--threads 8'\n"}, "a.o", 0, ["--threads 8"]),
    "lld: a nested @file": (
        "ld.lld",
        "@n.rsp",
        {"n.rsp": "@o.rsp\n", "o.rsp": "-o --no-threads\n"},
        "a.o",
        0,
        ["--no-threads"],
    ),
}


@pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
@pytest.mark.parametrize("path", ["serial", "pooled"])
@pytest.mark.parametrize("row", RSP_ROWS)
def test_a_response_file_links_as_it_does_bare(tmp_path, row, path):
    tool, opts, files, tail, rc, written = RSP_ROWS[row]
    bare = _relocatable_link(tmp_path, tool, opts, False, path == "pooled", files.items(), tail)
    assert (bare[0] != 0, bare[2]) == (rc != 0, written), bare
    assert _relocatable_link(tmp_path, tool, opts, True, path == "pooled", files.items(), tail) == bare


# Codex 4 on PR #361: gold 2.42 and 2.44 read a \ in an @file differently, so ours goes before such a file, unread.
# Codex 5: an @file that is an option's value stays its value - ours goes before the option.
BACKSLASH_RSP = {
    "a whole command": ("@b.rsp", {"b.rsp": "-o '-a\\b' --\n"}),
    "an option's value": ("-o @b.rsp", {"b.rsp": "'-a\\b'\n"}),
    "an option's value, then a double dash": ("-o @b.rsp", {"b.rsp": "'-a\\b' --\n"}),
}


HOST = pytest.param("host", marks=pytest.mark.bst_job)  # `UX-2412`: the 24.04 image alone has a host gold


def _host_gold():
    found = shutil.which("ld.gold")
    pinned = jobserver_peak.client("ld.gold")
    return found if found and os.path.realpath(found) != os.path.realpath(pinned) else None


@pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
@pytest.mark.parametrize("path", ["serial", "pooled"])
@pytest.mark.parametrize("which", ["pinned", HOST])
@pytest.mark.parametrize("row", BACKSLASH_RSP)
def test_a_backslash_in_an_at_file_links_as_each_gold_reads_it(tmp_path, row, which, path):
    gold = jobserver_peak.client("ld.gold") if which == "pinned" else _host_gold()
    if gold is None:
        pytest.skip("no host ld.gold apart from the pinned one")
    opts, files = BACKSLASH_RSP[row]
    link = functools.partial(_relocatable_link, tmp_path, "ld.gold", opts, pooled=path == "pooled", gold=gold)
    bare = link(wrapped=False, files=files.items())
    assert bare[0] == 0 and len(bare[2]) == 1, bare
    assert link(wrapped=True, files=files.items()) == bare


# Codex 6 and 7: a gold whose grammar is measured reads its \\ @file through the wrapper, so ours stays last - after
# the file's own widths and plugins; only an unmeasured one puts ours before the file.
@pytest.mark.parametrize(
    "version,last",
    [
        ("GNU gold (GNU Binutils for Ubuntu 2.42) 1.16", True),
        ("GNU gold (GNU Binutils 2.44) 1.16", True),
        ("GNU gold (GNU Binutils 2.43) 1.16", False),
        ("GNU gold 1.16", False),
    ],
)
def test_a_measured_gold_keeps_ours_after_a_backslash_at_file(tmp_path, version, last):
    bin_dir, out = _argv_tool(tmp_path, "ld.gold")
    (bin_dir / "ld.gold").write_text(
        f'#!/bin/sh\ncase "$1" in --version) echo "{version}"; exit 0 ;; esac\necho "$*" >> "{out}"\n'
    )
    (tmp_path / "b.rsp").write_text("--threads --thread-count=8 -o '-a\\b' a.o\n")
    done = _run(["ld.gold", "-r", "@b.rsp"], cwd=tmp_path, env=_serial_env(bin_dir))
    assert done.returncode == 0, done.stderr
    argv = out.read_text().split()
    assert (
        argv.index("--no-threads") > argv.index("@b.rsp") if last else argv.index("--no-threads") < argv.index("@b.rsp")
    )


# Codex 9: ARG_MAX is a quarter of the stack rlimit, so an @file inlined under 8 MiB stays an @file under 1 MiB.
# The budget is half of it, less the env: 500 words fit 1 MiB of stack alone, not beside 80 KB of env.
INLINED, KEPT = "-o out --no-threads -- ", "--no-threads @r.rsp"


@pytest.mark.parametrize(
    "stack,words,pad,want",
    [("8192", 3500, 0, INLINED), ("1024", 3500, 0, KEPT), ("1024", 500, 0, INLINED), ("1024", 500, 80_000, KEPT)],
)
def test_an_inlined_at_file_fits_the_exec_s_own_budget(tmp_path, stack, words, pad, want):
    bin_dir, out = _argv_tool(tmp_path, "ld.gold")
    (tmp_path / "r.rsp").write_text("-o out -- " + " ".join(["./" * 40 + "e.o"] * words) + "\n")
    env = {**_serial_env(bin_dir), "BGA_PAD": "x" * pad}
    done = _run(["sh", "-c", f"ulimit -s {stack} && exec ld.gold @r.rsp"], cwd=tmp_path, env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().startswith(want)


# Codex 10: the 128 KiB word limit is bytes - 70,000 two-byte characters pass it in any shell and locale.
@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_a_word_over_the_exec_limit_is_measured_in_bytes(tmp_path, shell):
    bin_dir, out = _argv_tool(tmp_path, "ld.gold")
    (tmp_path / "r.rsp").write_text("-o out -u " + "\u00e9" * 70_000 + " -- e.o\n", encoding="utf-8")
    env = {**_serial_env(bin_dir), "LC_ALL": "C.UTF-8"}
    done = _run([shell, str(WRAPPERS / "ld.gold"), "@r.rsp"], cwd=tmp_path, env=env)
    assert done.returncode == 0, done.stderr
    assert out.read_text().startswith("--no-threads @r.rsp")


def _gold_takes_a_value(gold, spelling, cwd):
    return f"{spelling}: missing argument" in _run([gold, spelling], cwd=cwd).stderr


def test_the_gold_scan_reads_gold_s_own_value_grammar(tmp_path):
    """Codex 2 on PR #361: the scan takes the next word as a value exactly where gold says `missing argument`
    - every option its `--help` lists, under one dash and two, every letter, and letters run together."""
    names, gold = set(), jobserver_peak.client("ld.gold")
    for line in _run([gold, "--help"]).stdout.splitlines():
        if spec := re.match(r"  (-\S.*?)(?:\s{2,}|$)", line):
            names |= {re.split(r"[ =\[]", part)[0].lstrip("-") for part in spec.group(1).split(", ")}
    letters = string.ascii_letters + "()"
    spellings = sorted(
        {d + n for n in names if len(n) > 1 for d in ("-", "--")}
        | {f"-{c}" for c in letters}
        | {f"-{c}o" for c in letters}
        | {f"-s{c}" for c in letters}
        | {"-sxo", "-sxs"}
    )
    scan = (
        f'. "{WRAPPERS / "_common.sh"}"; bga_tool=ld.gold; bga_style=threads\n'
        'for s do bga_dd=0 bga_eat=0 bga_plugin= bga_ltojobs=0; bga_linker_scan a.o "$s" -- b.o; echo "$bga_dd"; done'
    )
    done = _run(["sh", "-c", scan, "sh", *spellings], cwd=tmp_path)
    assert done.returncode == 0, done.stderr
    scanned = {s for s, dd in zip(spellings, done.stdout.split(), strict=True) if dd == "0"}
    takes = {s for s in spellings if _gold_takes_a_value(gold, s, tmp_path)}
    assert len(takes) > 100, "gold's --help no longer parses"
    assert (sorted(takes - scanned), sorted(scanned - takes)) == ([], [])


# Codex 3: each an `-o` value in an @file, read by gold 2.44 (the file it writes) and by the wrapper's own reader.
RSP_WORDS = [
    "plain",
    '"x  y"',
    "'p\\ q'",
    "r\\ s",
    '"u\\"v"',
    '"a\\b"',
    '"a\\$b"',
    "'m\nn'",
    "k\\\nl",
    '"d\\\ne"',
    "w\r",
    'ab"cd"ef',
    "ab'c  d'ef",
    "\\\\x",
    "'t\tu'",
    '"a\\ b"',
]
READ_RSP = (
    f'. "{WRAPPERS / "_common.sh"}"\n'
    'bga_gram=$BGA_GRAM; for f do bga_mode=collect bga_k=0 bga_size=0 bga_ats=0; bga_at "$f" 0; t=0\n'
    '  while [ "$t" -lt "$bga_k" ]; do t=$((t + 1)); eval "printf \'%s\\037\' \\"\\$bga_t_$t\\""; done; printf "\\036"\n'
    "done"
)


@pytest.mark.skipif(CC is None, reason="no C compiler on PATH")
@pytest.mark.parametrize("blank", ["\t", " "], ids=["tab", "space"])
@pytest.mark.parametrize("which", ["pinned", HOST])
@pytest.mark.parametrize("shell", ["sh", "bash"])
def test_the_wrapper_reads_a_response_file_as_gold_does(tmp_path, shell, which, blank):
    """buildargv 2.44: '...' literal, "..." escapes only $ ` " \\ and newline, \\newline vanishes; 2.42: \\ escapes all.
    UX-1630: a line of single spaces too - one was read a field at a time, and `"a\\ b"` came back `a b`."""
    gold = jobserver_peak.client("ld.gold") if which == "pinned" else _host_gold()
    if gold is None:
        pytest.skip("no host ld.gold apart from the pinned one")
    (tmp_path / "a.c").write_text("int f(int x) { return x; }\n")
    assert _run([CC, "-c", "a.c", "-o", "a.o"], cwd=tmp_path).returncode == 0
    golds, rsps = [], []
    for i, word in enumerate(RSP_WORDS):
        rsp = tmp_path / f"w{i}.rsp"
        rsp.write_text(f"-o {word}{blank}w.o", newline="")
        rsps.append(str(rsp))
        out = tmp_path / f"o{i}"
        out.mkdir()
        (out / "w.o").write_bytes((tmp_path / "a.o").read_bytes())
        done = _run([gold, "-r", f"@{rsp}"], cwd=out)
        assert done.returncode == 0, (word, done.stderr)
        golds.append(next(p.name for p in out.iterdir() if p.name != "w.o"))
    grammar = {"pinned": "new", "host": "old"}[which]
    done = _run([shell, "-c", READ_RSP, shell, *rsps], cwd=tmp_path, env={**os.environ, "BGA_GRAM": grammar})
    assert done.returncode == 0, done.stderr
    words = [record.split("\x1f")[:-1] for record in done.stdout.split("\x1e")[:-1]]
    assert words == [["-o", name, "w.o"] for name in golds]

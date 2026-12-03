"""UX-1513: each wrapped tool's argv grammar as a table, and a seeded generator of shapes over it.

A shape is the recipe's argv, the response files it names, the variables the top-level make is given
(so MAKEFLAGS carries `-- VAR=...`) and the jobserver style. Fragments keep their words together; a
response file takes a run of words, so an option's value may sit across an @file boundary.
"""

import random
import shutil
import subprocess
from typing import NamedTuple


class Shape(NamedTuple):
    argv: str
    files: tuple = ()
    outer: str = ""
    style: str = "fifo"


def _gcc_plugin():
    cc = shutil.which("cc") or shutil.which("gcc")
    if not cc:
        return None
    path = subprocess.run([cc, "-print-prog-name=liblto_plugin.so"], capture_output=True, text=True).stdout.strip()
    return path if path.startswith("/") else None


PLUGIN = _gcc_plugin()
OUTER = ["", "", "VAR=x", "'VAR=x --jobserver-auth=fifo:/gone'"]  # a word past MAKEFLAGS' `--`

LLD = {
    "base": ["-r", "a.o", "b.o"],
    "output": ["-o out.o", "-o --threads=8", "--output out.o"],
    "width": ["--threads=8", "--threads 8", "--thinlto-jobs=8", "-plugin-opt=jobs=8", "--threads=1"],
    "option": ["-Map m.txt", "--build-id=none", "-m elf_x86_64", "-z norelro"],
    "tail": ["", "", "-- b.o"],
}
GOLD = {
    "base": ["-r", "a.o", "b.o"],
    "output": ["-o out.o", "-o --thread-count", "--output out.o"],
    "width": ["--threads", "--no-threads", "--thread-count=8", "--threads --thread-count 8", "--thread-count-middle=8"],
    "option": ["-Map m.txt", "--build-id=none", "-m elf_x86_64"]
    + ([f"-plugin {PLUGIN} -plugin-opt=jobs=8"] if PLUGIN else []),
    "tail": ["", "-- b.o"],
}
# ninja 1.13's getopt "d:f:j:k:l:nt:vw:C:h"; `--jobs=`, a dangling `-j` are UX-888's repairs, not parity.
NINJA = {
    "dir": ["", "-C -j8", "-vC -j8", "-C d", "-Cd"],
    "width": ["-j8", "-j 8", "-j1", "-vj8", "-vvj 8"],
    "option": ["-v", "-k 0", "-l 99", "-w dupbuild=err", "-d keeprsp", "-f build.ninja"],
    "goal": ["", "all", "p1 p2", "-- all", "-- -t", "-- -j9"],
}
# make's getopt permutes; `-C`, `-f`, `-I`, `-o`, `-W`, `-E` take a value, `-j` one only when it is digits.
MAKE = {
    "dir": ["", "-C d", "-C -j8", "-Cd", "--directory=d", "--directory -j8"],
    "width": ["-j 8", "-j8", "--jobs=8", "--jobs 8", "-kj8", "-j", "-j1", "-sj8"],
    "option": ["-k", "-s", "-r", "--no-print-directory", "-f Makefile", "-I inc", "VAR=in", "-Oline"],
    "goal": ["", "all", "t1 t2"],
}
GRAMMAR = {"ld.lld": LLD, "lld": LLD, "ld.gold": GOLD, "ninja": NINJA, "make": MAKE}

# test_a_wrapped_ninja_reads_its_argv_as_ninja_does.py's cases: (the recipe's argv, the directory holding build.ninja)
NINJA_CASES = [
    ("-C -j8 all", "-j8"),
    ("-C -t all", "-t"),
    ("-vC -j8 all", "-j8"),
    ("-vj8 all", "."),
    ("-- normal", "."),
    ("-- -t", "."),
]
PINNED = {
    "ninja": [Shape(argv) for argv, _ in NINJA_CASES] + [Shape("-j8 -- -j9"), Shape("-j8 all", outer=OUTER[3])],
    "ld.gold": [Shape("@w.rsp", (("w.rsp", "--threads --thread-count=8 -r a.o -o out.o -- b.o\n"),))]
    + ([Shape(f"-plugin {PLUGIN} @p.rsp -r a.o b.o -o out.o", (("p.rsp", "-plugin-opt=jobs=8\n"),))] if PLUGIN else []),
    "make": [
        Shape(argv)
        for argv in ("-j 8", "-j8", "--jobs=8", "--jobs 8", "-kj8 bad all", "-C d -j8", "-j", "-j1", "-C -j8 all")
    ]
    + [Shape("-j8", outer="VAR=x"), Shape("-j8 all", outer=OUTER[3])],
}


def _pick(rng, grammar, key, most):
    return rng.sample(grammar[key], rng.randint(0, min(most, len(grammar[key]))))


def _linker(rng, tool):
    grammar = GOLD if tool == "ld.gold" else LLD
    units = [*grammar["base"], rng.choice(grammar["output"]), *_pick(rng, grammar, "width", 2)]
    units += _pick(rng, grammar, "option", 2)
    rng.shuffle(units)
    tail = rng.choice(grammar["tail"])
    if tail:
        units.remove("b.o")
    words = " ".join([*units, tail]).split()
    files = []
    if rng.random() < 0.6:
        start = rng.randrange(len(words))
        end = rng.randrange(start, len(words)) + 1
        inner, ref = " ".join(words[start:end]) + "\n", "@w.rsp"
        files.append(("w.rsp", inner))
        if rng.random() < 0.4:
            files.append(("n.rsp", "@w.rsp\n"))
            ref = "@n.rsp"
        words[start:end] = [ref]
    argv = " ".join(words)
    return Shape(("-flavor gnu " if tool == "lld" else "") + argv, tuple(files))


def _ninja(rng):
    units = [*_pick(rng, NINJA, "option", 2), *_pick(rng, NINJA, "width", 2)]
    goal = rng.choice(NINJA["goal"])
    if goal and not goal.startswith("--"):
        units.append(goal)
    rng.shuffle(units)
    return Shape(" ".join(filter(None, [rng.choice(NINJA["dir"]), *units, goal if goal.startswith("--") else ""])))


def _make(rng):
    units = [rng.choice(MAKE["dir"]), *_pick(rng, MAKE, "width", 2), *_pick(rng, MAKE, "option", 2)]
    units.append(rng.choice(MAKE["goal"]))
    if any(u in ("-k", "-kj8") for u in units):
        units.append("bad")  # a failing goal, only where -k makes what is built deterministic
    rng.shuffle(units)
    return " ".join(filter(None, units))


def shapes(tool, seed, count=8):
    """`count` shapes for `tool` from `seed`: the same seed replays the same shapes."""
    rng = random.Random(f"{tool}:{seed}")
    out = []
    for _ in range(count):
        if tool == "ninja":
            shape = _ninja(rng)
        elif tool == "make":
            shape = Shape(_make(rng))
        else:
            shape = _linker(rng, tool)
        out.append(shape._replace(outer=rng.choice(OUTER), style=rng.choice(["fifo", "pipe"])))
    return out

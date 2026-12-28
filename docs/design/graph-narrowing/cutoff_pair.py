"""Build a few elements before and after one tool update, and say which outputs really changed.

    python3 docs/design/graph-narrowing/cutoff_pair.py PROJECT OUT --tool FILE --targets ELEMENT... \
        --arm before=REF --arm repeat=REF --arm after=REF

Each arm writes REF into FILE's `ref:` line and rebuilds, from source, every element of the targets' closure
that the arms key differently. An arm with an earlier arm's REF is that build again: it shows what never repeats.
`--cutoff` builds every arm with early_cutoff_run.py in front of the sandbox and records what it answered;
`--reuse` does it with `bga reuse --store`, whose answers the run itself records.
OUT gets one run directory per arm for `bga cutoff`, and `differences.json`: per element, the files that moved.
"""

import argparse
import gzip
import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

SHOWN_LINES = 8


def bst(project, *args, capture=False):
    done = subprocess.run(
        ["bst", "--no-interactive", *args],
        cwd=project,
        check=True,
        text=True,
        stdout=subprocess.PIPE if capture else None,
    )
    return done.stdout


def pin(path, ref):
    text, count = re.subn(r"(?m)^(\s*ref: ).*$", rf"\g<1>{ref}", path.read_text())
    if count != 1:
        raise SystemExit(f"{path} has {count} ref lines, not one")
    path.write_text(text)


def shown(project, targets):
    out = bst(project, "show", "--deps", "all", "--format", "%{name}|%{full-key}|%{state}", *targets, capture=True)
    rows = [line.rsplit("|", 2) for line in out.splitlines() if line.count("|") >= 2]
    return {name: (key, state) for name, key, state in rows}


def listing(root):
    """`{path: digest}` of a checkout; a link is its target."""
    found = {}
    for path in sorted(root.rglob("*")):
        name = str(path.relative_to(root))
        if path.is_symlink():
            found[name] = f"-> {path.readlink()}"
        elif path.is_file():
            found[name] = f"{path.stat().st_mode & 0o777:o} {hashlib.sha256(path.read_bytes()).hexdigest()}"
    return found


def sections(path):
    from elftools.elf.elffile import ELFFile

    with path.open("rb") as handle:
        table = [
            (s.name or f"#{n}", s["sh_type"], s["sh_offset"], s["sh_size"])
            for n, s in enumerate(ELFFile(handle).iter_sections())
        ]
    data = path.read_bytes()  # as stored: pyelftools cannot open a zstd-compressed section
    return {
        name: str(size) if kind == "SHT_NOBITS" else hashlib.sha256(data[at : at + size]).hexdigest()
        for name, kind, at, size in table
    }


def how(old, new):
    """What moved inside one file, in a line or a few."""
    a, b = old.read_bytes(), new.read_bytes()
    if a[:4] == b[:4] == b"\x7fELF":
        x, y = sections(old), sections(new)
        return {"kind": "elf", "sections": sorted(n for n in x.keys() | y.keys() if x.get(n) != y.get(n))}
    if a[:2] == b[:2] == b"\x1f\x8b":
        a, b = gzip.decompress(a), gzip.decompress(b)
        if a == b:
            return {"kind": "gzip header"}
    try:
        x, y = a.decode().splitlines(), b.decode().splitlines()
    except UnicodeDecodeError:
        return {"kind": "binary", "bytes": [len(a), len(b)]}
    lines = [f"- {s[:160]}" for s in x if s not in set(y)] + [f"+ {s[:160]}" for s in y if s not in set(x)]
    return {"kind": "text", "lines": lines[:SHOWN_LINES], "moved": len(lines)}


def differ(old, new):
    x, y = listing(old), listing(new)
    names = sorted(n for n in x.keys() | y.keys() if x.get(n) != y.get(n))
    files = {}
    for name in names:
        if name not in x or name not in y:
            files[name] = {"kind": "added" if name not in x else "gone"}
        elif x[name].startswith("->") or y[name].startswith("->"):
            files[name] = {"kind": "link", "to": [x[name], y[name]]}
        else:
            try:
                files[name] = how(old / name, new / name)
            except Exception as error:  # a file nobody could describe still counts as moved
                files[name] = {"kind": "unread", "why": repr(error)[:160]}
    return {"files": len(x), "changed": files}


def install_cutoff(out):
    """Put early_cutoff_run.py first on PATH as `buildbox-run`, under this interpreter, which has BuildStream."""
    folder = out / "bin"
    folder.mkdir(exist_ok=True)
    source = Path(__file__).with_name("early_cutoff_run.py").read_text()
    (folder / "buildbox-run").write_text(source.replace("#!/usr/bin/env python3", f"#!{sys.executable}", 1))
    (folder / "buildbox-run").chmod(0o755)
    os.environ["EARLY_CUTOFF_SIZES"] = "1"
    os.environ["PATH"] = f"{folder}{os.pathsep}{os.environ['PATH']}"


def answers(since):
    """`{element: [[hit, ran or holds, seconds or MB], ...]}`, from the build logs written after `since`."""
    logs = Path(os.environ.get("XDG_CACHE_HOME") or Path.home() / ".cache") / "buildstream" / "logs"
    found = {}
    for path in sorted(logs.glob("*/*/*-build.*.log")):
        if path.stat().st_mtime >= since:
            rows = re.findall(
                r"^early-cutoff: (hit|ran|holds) (?:\w+ in )?([\d.]+|\{.*\})(?:s| MB)$",
                path.read_text(errors="replace"),
                re.M,
            )
            found[path.parent.name] = [[what, json.loads(value)] for what, value in rows]
    return found


def main():
    ask = argparse.ArgumentParser()
    ask.add_argument("project", type=Path)
    ask.add_argument("out", type=Path)
    ask.add_argument("--tool", required=True)
    ask.add_argument("--targets", nargs="+", required=True)
    ask.add_argument("--arm", action="append", required=True)
    ask.add_argument("--stragglers", type=int, default=8)
    ask.add_argument("--no-pull", action="store_true")
    ask.add_argument("--cutoff", action="store_true")
    ask.add_argument("--reuse", action="store_true")
    ask.add_argument("--builders", default="4")
    ask.add_argument("--max-jobs", default="4")
    asked = ask.parse_args()
    project, out, targets = asked.project.resolve(), asked.out.resolve(), asked.targets
    out.mkdir(parents=True, exist_ok=True)
    tool, arms = project / asked.tool, [arm.split("=", 1) for arm in asked.arm]

    keys = {}
    for _, ref in arms:
        if ref not in keys:
            pin(tool, ref)
            keys[ref] = {name: key for name, (key, _) in shown(project, targets).items()}
    rekeyed = sorted({n for ref in keys for n, k in keys[ref].items() if len({v.get(n) for v in keys.values()}) > 1})
    print(f"{len(keys[arms[0][1]])} elements in the closure, {len(rekeyed)} re-keyed by the update", flush=True)
    (out / "rekeyed.txt").write_text("".join(f"{n}\n" for n in rekeyed))

    pin(tool, arms[0][1])
    if not asked.no_pull:
        bst(project, "artifact", "pull", "--deps", "all", *targets)
    uncached = [n for n, (_, state) in shown(project, targets).items() if state not in ("cached", "junction")]
    beyond = sorted(set(uncached) - set(rekeyed))
    print(f"{len(beyond)} elements below the update are not in the project's cache: {', '.join(beyond)}", flush=True)
    if len(beyond) > asked.stragglers:
        raise SystemExit("too many: the capture would build the base from source")

    if asked.cutoff:
        install_cutoff(out)
    trees = {}
    for name, ref in arms:
        print(f"::group::arm {name}: {ref}", flush=True)
        pin(tool, ref)
        cached = [n for n, (_, state) in shown(project, targets).items() if state == "cached" and n in set(rekeyed)]
        if cached:
            bst(project, "artifact", "delete", *cached)
        bst(project, "source", "fetch", "--deps", "none", *rekeyed, *beyond)
        arm = out / name
        arm.mkdir(exist_ok=True)
        build = ["bst", "--no-interactive", "--builders", asked.builders, "--max-jobs", asked.max_jobs, "build"]
        build += ["--ignore-project-artifact-remotes", "--ignore-project-source-remotes", *targets]
        log = str(arm / "build.log")
        began = time.time()
        front = [sys.executable, "-m", "tools.reuse.cli", "--store", "--"] if asked.reuse else []
        failed = subprocess.run(
            [*front, sys.executable, "-m", "tools.bst_run_wrapped", str(project), log, "--", *build]
        ).returncode
        if asked.cutoff:
            (arm / "answers.json").write_text(json.dumps(answers(began), indent=1))
        if asked.cutoff or asked.reuse:
            print(f"arm {name}: {time.time() - began:.0f} s", flush=True)
        extract = [
            sys.executable,
            "-m",
            "tools.bst_extract_run",
            str(project),
            log,
            str(arm / "run"),
            "--format",
            "wrapped",
        ]
        subprocess.run([*extract, "--native-max-jobs", asked.max_jobs], check=True)
        if failed:
            raise SystemExit(f"arm {name}: the build exited {failed}")
        trees[name] = out / "trees" / name
        for element in rekeyed:
            into = trees[name] / element.replace("/", "-")
            bst(project, "artifact", "checkout", "--deps", "none", "--no-integrate", "--directory", str(into), element)
        print("::endgroup::", flush=True)

    base = arms[0][0]
    found = {}
    for name, _ in arms[1:]:
        found[name] = {e: differ(*(trees[t] / e.replace("/", "-") for t in (base, name))) for e in rekeyed}
        moved = {e: row for e, row in found[name].items() if row["changed"]}
        print(f"{base} -> {name}: {len(moved)} of {len(rekeyed)} outputs differ")
        for element, row in moved.items():
            kinds = Counter(f["kind"] for f in row["changed"].values())
            print(f"  {element}: {len(row['changed'])} of {row['files']} files ({dict(kinds)})")
    (out / "differences.json").write_text(json.dumps(found, indent=1))
    shutil.rmtree(out / "trees")


if __name__ == "__main__":
    main()

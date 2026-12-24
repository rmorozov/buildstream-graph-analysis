"""UX-3451: `blast_from_files` against BuildStream's own cache keys, on random projects.

Each file is edited, and each url's ref moved, and the elements whose `%{full-key}` changes must be in the answer.
Run: PATH=<dir with bst>:$PATH PYTHONPATH=. python3 docs/audits/data/round-300/blast_against_keys.py DIR FROM TO
"""

import os
import random
import re
import shutil
import subprocess
import sys

from bga.blast_files import blast_from_files

CONF = "name: {}\nmin-version: 2.0\nelement-path: {}\naliases:\n  up: https://example.invalid/\n"


def write(root, name, text):
    path = os.path.join(root, name)
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write(text)


def listed(key, names):
    return f"{key}:\n" + "".join(f"- {name}\n" for name in names) if names else ""


def tar(rng):
    form = rng.choice(["up:{}.tar", "https://example.invalid/{}.tar"]).format(rng.choice("xyz"))
    return f"sources:\n- kind: tar\n  url: {form}\n  ref: {'a' * 64}\n"


def plant(root, rng):
    shutil.rmtree(root, ignore_errors=True)
    options = "options:\n  dbg:\n    type: bool\n    description: d\n    default: {}\n"
    write(root, "project.conf", CONF.format("r", "elements") + options.format(rng.choice(["True", "False"])))
    write(root, "sub/project.conf", CONF.format("s", "."))
    for i in range(3):
        below = [f"s{i - 1}.bst"] if i and rng.random() < 0.7 else []
        kind = "kind: manual\n" + tar(rng) if rng.random() < 0.4 else "kind: stack\n"
        write(root, f"sub/s{i}.bst", kind + listed("depends", below))
    write(root, "elements/sub.bst", "kind: junction\nsources:\n- kind: local\n  path: sub\n")
    write(root, "elements/lnk.bst", "kind: link\nconfig:\n  target: sub.bst\n")
    for i in range(3):
        write(root, f"files/d{i}/f", f"{i}")
        write(root, f"inc/i{i}.yml", rng.choice([tar(rng), f"variables:\n  v{i}: a\n", f"sources:\n- kind: local\n  path: files/d{i}\n"]))
    names = []
    for i in range(8):
        name = f"e{i}.bst"
        if names and rng.random() < 0.15:
            write(root, f"elements/{name}", f"kind: link\nconfig:\n  target: {rng.choice([*names, 'sub.bst:s1.bst'])}\n")
            names.append(name)
            continue
        text = "kind: manual\n"
        shape = rng.random()
        if shape < 0.3:
            text += tar(rng)
        elif shape < 0.6:
            text += f"sources:\n- kind: local\n  path: files/d{rng.randrange(3)}\n"
        elif shape < 0.8:
            text += f"(@): inc/i{rng.randrange(3)}.yml\n"
        deps = rng.sample(names, min(len(names), rng.randrange(3)))
        if rng.random() < 0.35:
            deps.append(f"{rng.choice(['sub.bst', 'lnk.bst'])}:s{rng.randrange(3)}.bst")
        if deps and rng.random() < 0.25:
            text += "(?):\n- dbg:\n    build-depends:\n" + "".join(f"    - {d}\n" for d in deps)
        else:
            text += listed(rng.choice(["depends", "build-depends", "runtime-depends"]), deps)
        write(root, f"elements/{name}", text)
        names.append(name)


def configure(root, rng):
    """What project.conf itself can add: an include through the junction, default targets by name and by glob."""
    write(root, "sub/inc/c.yml", "environment:\n  SHARED: a\n")
    more = "(@): sub.bst:inc/c.yml\n" if rng.random() < 0.3 else ""
    if rng.random() < 0.5:
        more += "defaults:\n  targets:\n" + "".join(f"  - '{t}'\n" for t in rng.sample(["e?.bst", "e7.bst", "e[56].bst", "*6.bst", "sub.bst:s1.bst"], 2))
    with open(os.path.join(root, "project.conf"), "a", encoding="utf-8") as handle:
        handle.write(more)


def keys(root):
    argv = ["bst", "--no-interactive", "show", "--deps", "all", "--format", "%{name} %{full-key}"]
    done = subprocess.run(argv, cwd=root, capture_output=True, text=True)
    if done.returncode:
        raise RuntimeError(done.stderr[-300:])
    return dict(line.split() for line in done.stdout.splitlines())


def files(root):
    for where, _, names in os.walk(root):
        for name in names:
            path = os.path.relpath(os.path.join(where, name), root)
            if not path.startswith(".bst") and not path.endswith("project.conf"):
                yield path


def edited(path, text):
    if path.endswith((".bst", ".yml")):
        return None if re.search(r"^(variables|\(@\)):", text, re.M) or "junction" in text or "link" in text else (
            text + "variables:\n  edited: b\n")
    return text + "b"


def check(root, target, edit, before):
    answer = blast_from_files(root, target)
    kept = {}
    for path, text in edit.items():
        with open(os.path.join(root, path), encoding="utf-8") as handle:
            kept[path] = handle.read()
        write(root, path, text)
    try:
        after = keys(root)
    finally:
        for path, text in kept.items():
            write(root, path, text)
    moved = {n for n in before if before[n] != after.get(n) and ":" not in n and n != "sub.bst"}
    missed = moved - set(answer["blast_elements"])
    said = f"{answer['read_under']} {answer['miss']}"
    if missed and ("an element there can use this url too" in said or "can re-key every element" in said):
        return "said", len(moved)
    return (f"MISSED {target}: {sorted(missed)}" if missed else "held"), len(moved)


def main():
    base, first, last = sys.argv[1], int(sys.argv[2]), int(sys.argv[3])
    for seed in range(first, last):
        root = os.path.join(base, f"keys{seed}")
        plant(root, random.Random(seed))
        configure(root, random.Random(f"conf{seed}"))
        before, seen, moved = keys(root), {"held": 0, "said": 0}, 0
        texts = {p: open(os.path.join(root, p), encoding="utf-8").read() for p in files(root)}
        edits = [(p, {p: e}) for p, t in sorted(texts.items()) if (e := edited(p, t))]
        behind = {p: t + "variables:\n  edited: b\n" for p, t in texts.items() if re.match(r"sub/(s|inc/)", p) and p != "sub/inc/c.yml"}
        edits += [(target, behind) for target in ("sub.bst", "lnk.bst", "sub.bst:s0.bst")]
        edits.append(("sub.bst", {"sub/inc/c.yml": "environment:\n  SHARED: b\n"}))
        for letter in "xyz":
            users = {p: t.replace("a" * 64, "b" * 64) for p, t in texts.items() if f"{letter}.tar" in t}
            edits += [(f"{form}{letter}.tar", users) for form in ("up:", "https://example.invalid/") if users]
        for target, edit in edits:
            verdict, count = check(root, target, edit, before)
            moved += count
            if verdict not in seen:
                print(f"seed {seed}: {verdict}", flush=True)
            seen[verdict] = seen.get(verdict, 0) + 1
        print(f"seed {seed}: {len(edits)} edits, {moved} keys moved, {seen}", flush=True)


if __name__ == "__main__":
    main()

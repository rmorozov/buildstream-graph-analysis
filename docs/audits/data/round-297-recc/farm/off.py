"""UX-3182 without a farm: one real build of this tree, and of the tree it started from, are the same.

    PATH=$PATH:VENV/bin python3 docs/audits/data/round-297-recc/farm/off.py OUT BASE_TREE

`BASE_TREE` is `git archive 0f4af8215 | tar x -C BASE_TREE`. A project of one recc element that prints its environment, under
`bga capture run --jobserver auto --bst-patch jobserver`. Two pairs: `here` against `base`, with no flag and no server; and
`here-cache` with `--jobserver-farm 24` against `base-cache` without, both with an action-cache-service and no execution-service.
Read of each: bst's environment and the sandbox's, what is on PATH, the files in the sandbox's shared directory, the report's
key paths, the ledger's kinds of row and their keys, the objects hashed, bga's most threads and what it said of a farm.
Numbers, hashes and temporary names are written N, H and TMP.
"""

import difflib
import glob
import json
import os
import re
import shutil
import subprocess
import sys
import time

R = os.path.abspath(__file__).rsplit("/docs/", 1)[0]
X = R + "/examples/19-recc-cache-only"
sys.path.insert(0, X)
import farm

CONF = "cache: {quota: 3G, reserved-disk-space: 500M}\nbuild: {max-jobs: 4}\n"
CACHE_ALONE = """remote-execution:
  storage-service: {{url: "http://127.0.0.1:{port}"}}
  action-cache-service: {{url: "http://127.0.0.1:{port}", push: true}}
"""
SAY = """kind: manual
depends:
- filename: toolchain.bst
  type: build
- filename: recc.bst
  type: build
environment:
  RECC_SERVER: unix:/x
  MAKEFLAGS: -j%{max-jobs}
config:
  install-commands:
  - |
    export -p | while read -r line; do echo "SAID $line"; done
    echo "SAID recc is $(command -v recc), make is $(command -v make)"
    for file in "${BGA_TOKEN%/*}"/* "${BGA_TOKEN%/*}"/.[!.]*; do echo "SAID bind ${file##*/}"; done
    printf 'a b:\\n\\t@uname\\n' >Makefile; make a b
"""


def plain(text):
    text = re.sub(r"/(tmp|root|home)/[\w./@-]*(trace|capture|tickets|bind|bga)[\w.-]*", "TMP", text)
    return re.sub(r"[0-9a-f]{12,}", "H", re.sub(r"\d+", "N", text))


def paths(value, at=""):
    if isinstance(value, dict):
        for key, inner in value.items():
            yield from paths(inner, f"{at}.{plain(key)}")
    elif isinstance(value, list):
        for inner in value:
            yield from paths(inner, at + "[]")
    yield at


def environ_of_bst(report):
    """bst's own environment, and the most threads of bga, read while it runs."""
    bst, threads = {}, 0
    for pid in filter(str.isdigit, os.listdir("/proc")):
        try:
            argv = open(f"/proc/{pid}/cmdline", "rb").read().decode(errors="replace").split("\0")
            if any(word.endswith("bst_patch.py") for word in argv[:4]) and "build" in argv:
                raw = open(f"/proc/{pid}/environ", "rb").read().decode(errors="replace")
                bst = dict(pair.split("=", 1) for pair in raw.split("\0") if "=" in pair)
            elif report in argv:
                status = open(f"/proc/{pid}/status").read()
                threads = max(threads, int(re.search(r"Threads:\s+(\d+)", status)[1]))
        except (OSError, ValueError):
            continue
    return bst, threads


def read(out, name, tree, conf, flags):
    d = f"{out}/{name}"
    os.makedirs(f"{d}/xdg")
    open(f"{d}/xdg/buildstream.conf", "w").write(conf)
    env = {**os.environ, "PYTHONPATH": tree, "XDG_CONFIG_HOME": f"{d}/xdg"}
    env = {key: value for key, value in env.items() if key not in ("PWD", "OLDPWD")}
    env.update(XDG_CACHE_HOME=f"{out}/cache", XDG_DATA_HOME=f"{out}/data")
    project = f"{out}/project"
    options = ["--no-interactive", "-o", "recc", "on"]
    with open(f"{d}/before.log", "w") as log:
        for step in (["build", "say.bst"], ["artifact", "delete", "say.bst"]):  # every arm builds say.bst alone
            subprocess.run(["bst", *options, *step], cwd=project, env=env, check=True, stdout=log, stderr=log)
    shutil.rmtree(f"{out}/cache/buildstream/logs", ignore_errors=True)
    report = f"{d}/plane2.json"
    argv = [
        sys.executable,
        "-m",
        "bga.cli",
        "capture",
        "run",
        "--jobserver",
        "auto",
        "--bst-patch",
        "jobserver",
        *flags,
    ]
    argv += ["--wrapped-log", f"{d}/build.log", project, report, "--", "bst", *options, "build", "say.bst"]
    with open(f"{d}/out.txt", "w") as log:
        process = subprocess.Popen(argv, cwd=project, env=env, stdout=log, stderr=log)
        bst, threads = {}, 0
        while process.poll() is None:
            seen, now = environ_of_bst(report)
            bst, threads = seen or bst, max(threads, now)
            time.sleep(0.02)
    said = open(f"{d}/out.txt").read()

    def same(text):
        return plain(text.replace(d, "ARM").replace(tree, "TREE"))

    [log] = glob.glob(f"{out}/cache/buildstream/logs/*/say/*-build.*.log")
    shutil.copy(log, f"{d}/say.log")
    lines = {line.strip() for line in open(log, errors="replace") if line.startswith("SAID ")}
    rows = [json.loads(line) for line in open(report + ".jobserver_ledger.jsonl") if line.strip()]
    hashed = re.search(r"(\d+) hooked sources matched", said)
    return {
        "exit": [str(process.returncode)],
        "bst's environment": sorted(f"{key}={same(value)}" for key, value in bst.items()),
        "the sandbox": sorted(map(same, lines)),
        "report": sorted(set(paths(json.load(open(report))))),
        "ledger": sorted({f"{row.get('event') or 'control'} {sorted(row)}" for row in rows}),
        "hashed": [hashed[1] if hashed else "none"],
        "most threads of bga": [str(threads)],
        "said of a farm": [line for line in said.splitlines() if "farm" in line],
    }


def main():
    out, base = map(os.path.abspath, sys.argv[1:3])
    os.makedirs(f"{out}/project/elements")
    subprocess.run(["cp", "-al", f"{X}/files", f"{X}/project.conf", f"{out}/project"], check=True)
    for name in ("toolchain", "recc"):
        shutil.copy(f"{X}/elements/{name}.bst", f"{out}/project/elements")
    open(f"{out}/project/elements/say.bst", "w").write(SAY)
    box = os.path.realpath(
        glob.glob(
            os.path.dirname(shutil.which("bst")) + "/../lib/python3*/site-packages/buildstream/subprojects/buildbox"
        )[0]
    )
    cache = farm.Farm(out, box)
    shared = CONF + CACHE_ALONE.format(port=cache.port)
    arms = {
        "base": read(out, "base", base, CONF, []),
        "here": read(out, "here", R, CONF, []),
        "base-cache": read(out, "base-cache", base, shared, []),
        "here-cache": read(out, "here-cache", R, shared, ["--jobserver-farm", "24"]),
    }
    cache.stop()
    shutil.rmtree(f"{out}/farm/store", ignore_errors=True)
    print("read of base:", {key: len(value) for key, value in arms["base"].items()}, "hashed", *arms["base"]["hashed"])
    for was, name in (("base", "here"), ("base-cache", "here-cache")):
        for key, value in arms[name].items():
            told = list(difflib.unified_diff(arms[was][key], value, n=0, lineterm=""))[2:]
            told = [line for line in told if line[:2] != "@@"]
            print(f"{name:11} {key:20}", "the same" if not told else "\n".join(["differs", *told]))
    shutil.rmtree(f"{out}/cache", ignore_errors=True)


if __name__ == "__main__":
    main()

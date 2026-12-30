"""The steps of the pilot rehearsal (UX-4140): real freedesktop-sdk changes, each built by the pilot kit on its own runner.

    rehearsal.py pick PROJECT BASE CHURN.json      which changes re-key what on BASE, by BuildStream's own keys
    rehearsal.py warm PROJECT                      BASE built or pulled: what an agent's cache holds before a review
    rehearsal.py change PROJECT JOB                the job's change in the checkout, its sources fetched
    rehearsal.py fault PROJECT JOB                 its fault, after the plain arm: `slow` reads that arm's seconds
    rehearsal.py again PROJECT                     the re-keyed elements' artifacts deleted, for the next arm
    rehearsal.py gather FROM KEPT                  the jobs' kept trees as one
    rehearsal.py earlier FROM KEPT                 the artifacts of earlier runs: KEPT gets each finished build with no fault, the log every bundle
    rehearsal.py pack JOB KEPT                     what the job log carries, as `PILOT:` lines
    rehearsal.py unpack LOG... OUT                 those lines back

A change after BASE is applied; one before it is undone, which re-keys the same elements. SERIES names the jobs.
`slow` adds one command that burns CPU for a share of the plain arm's wall. `state.json` holds what one step leaves the next.

UX-4220: a job may name several `shas`; a `night` also builds the series' `night_set` again, whatever its changes re-key. `slow` with `times` makes
its element, or without one every element it builds, take that many times as long; `flags` has GCC collect its garbage far more often everywhere.
What an element took is read from the arm before it on the same runner, captured under the build type `probe`.

UX-4300: `wait` is `slow` with a sleep in place of the CPU burn; `serial` takes the `elements` their `-j`. The log carries whole bundles.
"""

import base64
import io
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
from pathlib import Path

import yaml

HERE = Path(__file__).resolve().parent
SERIES = Path(os.environ.get("REHEARSAL_SERIES") or HERE / "series.json")
STATE = Path("state.json")
STRAGGLERS = 5
BUILDS = ("autotools", "meson", "cmake", "make", "manual", "pyproject")  # the kinds that run build-commands
SLOW_GCC = "--param ggc-min-expand=2 --param ggc-min-heapsize=16384"
BURN = (
    'end=$(( $(date +%s) + {seconds} )); while [ "$(date +%s)" -lt "$end" ]; do '
    "head -c 200000000 /dev/zero | sha256sum > /dev/null; done"
)
WAIT = "sleep {seconds}"


def series():
    return json.loads(SERIES.read_text())


def job(name):
    return next(j for j in series()["history"] + series()["reviews"] if j["name"] == name)


def run(project, *argv, **kwargs):
    return subprocess.run(argv, cwd=project, check=True, text=True, **kwargs)


def bst(project, *argv, **kwargs):
    return run(project, "bst", "--no-interactive", *argv, **kwargs)


def shown(project, target):
    """`{element: (key, state)}` of the target's closure."""
    out = bst(
        project, "show", "--deps", "all", "--format", "%{name}|%{full-key}|%{state}", target, stdout=subprocess.PIPE
    )
    rows = [line.split("|") for line in out.stdout.splitlines() if line.count("|") == 2]
    return {name: (key, state) for name, key, state in rows}


def apply_change(project, sha, base):
    """The commit's own diff, turned round where BASE already holds it."""
    held = subprocess.run(["git", "merge-base", "--is-ancestor", sha, base], cwd=project).returncode == 0
    ends = (sha, f"{sha}^1") if held else (f"{sha}^1", sha)
    diff = subprocess.run(["git", "diff", "--binary", *ends], cwd=project, check=True, stdout=subprocess.PIPE).stdout
    subprocess.run(["git", "apply", "--3way", "-"], cwd=project, input=diff, check=True, stderr=subprocess.PIPE)
    return "undone" if held else "applied"


def pick(project, base, churn):
    """Churn's list is an upper bound per file; the keys are what BuildStream rebuilds."""
    target = series()["target"]
    run(project, "git", "checkout", "-qf", base)
    before = shown(project, target)
    for row in json.loads(Path(churn).read_text()):
        if target not in row["els"]:
            continue
        try:
            how = apply_change(project, row["sha"], base)
            after = shown(project, target)
        except subprocess.CalledProcessError:
            print(json.dumps({"sha": row["sha"], "at": row["at"], "subject": row["subject"], "how": "does not apply"}))
            continue
        finally:
            run(project, "git", "reset", "-q", "--hard", base)
        moved = sorted(name for name in after if before.get(name, ("",))[0] != after[name][0])
        print(
            json.dumps({"sha": row["sha"], "at": row["at"], "subject": row["subject"], "how": how, "rekeyed": moved}),
            flush=True,
        )


def warm(project):
    target = series()["target"]
    subprocess.run(["bst", "--no-interactive", "artifact", "pull", "--deps", "all", target], cwd=project)
    states = shown(project, target)
    missing = [name for name, (_, state) in states.items() if state not in ("cached", "junction")]
    print(f"{len(states)} elements, {len(missing)} not cached: {' '.join(missing)}")
    if len(missing) > STRAGGLERS:
        raise SystemExit(f"over {STRAGGLERS} elements of the base are not in the project's cache: pick a newer base")
    if missing:
        bst(project, "build", *missing)
    STATE.write_text(json.dumps({"base": {name: key for name, (key, _) in shown(project, target).items()}}))


def change(project, name):
    state, this = json.loads(STATE.read_text()), job(name)
    state["how"] = " and ".join(
        apply_change(project, sha, series()["base"]) for sha in this.get("shas") or [this["sha"]]
    )
    now = shown(project, series()["target"])
    state["rekeyed"] = sorted(n for n, (key, _) in now.items() if state["base"].get(n) != key)
    if this.get("type") == "night":
        lost = [n for n in series()["night_set"] if n in now and n not in state["rekeyed"]]
        if lost:
            bst(project, "artifact", "delete", *lost)
        print(f"{name}: {len(lost)} elements that its changes leave alone are built again")
        state["rekeyed"] = sorted([*state["rekeyed"], *lost])
    print(f"{name}: {state['how']}, {len(state['rekeyed'])} elements re-keyed: {' '.join(state['rekeyed'])}")
    bst(project, "source", "fetch", "--deps", "none", *state["rekeyed"])
    STATE.write_text(json.dumps(state))


def add_command(path, command, end):
    """One more build command; the file is written again from its strings, so nothing else in its key moves."""
    text = path.read_text()
    node = yaml.load(text, Loader=yaml.BaseLoader)
    config = node.setdefault("config", {})
    commands = config.get("build-commands", {})
    if isinstance(commands, list):
        commands = [*commands, command] if end else [command, *commands]
    else:
        slot = "(>)" if end else "(<)"
        commands[slot] = [*commands.get(slot, []), command] if end else [command, *commands.get(slot, [])]
    config["build-commands"] = commands
    path.write_text(yaml.safe_dump(node, sort_keys=False, width=10**6))


def add_flags(path, flags):
    node = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    own = node.setdefault("variables", {})
    own["local_flags"] = f"{own.get('local_flags', '')} {flags}".strip()
    path.write_text(yaml.safe_dump(node, sort_keys=False, width=10**6))


def add_notparallel(path):
    node = yaml.load(path.read_text(), Loader=yaml.BaseLoader)
    node.setdefault("variables", {})["notparallel"] = "True"
    path.write_text(yaml.safe_dump(node, sort_keys=False, width=10**6))


def probed():
    """`{element: seconds}` of the arm before this one, from its own trace."""
    (path,) = Path(os.environ["PILOT_KEEP_DIR"], "probe").rglob("*.bga-bundle.tar.gz")
    with tarfile.open(path) as bundle:
        trace = json.load(bundle.extractfile(next(m for m in bundle if m.name.endswith("/run/trace.json"))))
    out = {}
    for span in trace["spans"]:
        element, _, kind, _ = span["task_key"].rsplit("|", 3)
        if kind == "BUILD" and span["status"] == "SUCCESS":
            out[element] = out.get(element, 0) + span["dur_us"] / 1e6
    return out


def fault(project, name):
    this = job(name)
    state = json.loads(STATE.read_text())
    where = lambda element: Path(project) / "elements" / element
    kind = lambda element: yaml.load(where(element).read_text(), Loader=yaml.BaseLoader)["kind"]
    burns = {}
    slower = this.get("fault") in ("slow", "wait")
    if slower and "share" in this:
        plain = [row for row in ledger() if row[3] == "plain" or row[1] == "probe"][-1]
        burns[this["element"]] = round(this["share"] * int(plain[4]))
    elif slower:
        took = probed()
        asked = [this["element"]] if "element" in this else [e for e, s in took.items() if s >= 2 and kind(e) in BUILDS]
        burns = {element: max(1, round((this["times"] - 1) * took[element])) for element in asked}
    elif this.get("fault") == "flags":
        state["flags"] = [e for e in state["rekeyed"] if kind(e) in BUILDS]
        for element in state["flags"]:
            add_flags(where(element), SLOW_GCC)
        print(f"{name}: {SLOW_GCC} in {len(state['flags'])} elements")
    elif this.get("fault") == "serial":
        for element in this["elements"]:
            add_notparallel(where(element))
        print(f"{name}: no -j in {' '.join(this['elements'])}")
    elif this.get("fault") == "fail":
        add_command(where(this["element"]), "exit 1", end=True)
    for element, seconds in burns.items():
        waits = this["fault"] == "wait"
        add_command(where(element), (WAIT if waits else BURN).format(seconds=seconds), end=False)
        print(f"{name}: {element} {'waits' if waits else 'burns'} {seconds} s more")
    if burns:
        state["burns"], state["added_s"] = burns, sum(burns.values())
    STATE.write_text(json.dumps(state))


def ledger():
    kept = Path(os.environ["PILOT_KEEP_DIR"]) / "builds.tsv"
    return [line.split("\t") for line in kept.read_text().splitlines()]


def again(project):
    """Only what the last arm built; the base stays."""
    rekeyed = json.loads(STATE.read_text())["rekeyed"]
    subprocess.run(["bst", "--no-interactive", "artifact", "delete", *rekeyed], cwd=project)
    left = [n for n, (_, state) in shown(project, series()["target"]).items() if n in rekeyed and state == "cached"]
    if left:
        raise SystemExit(f"still cached before the next arm: {' '.join(left)}")


def gather(source, kept):
    """What the cache of a project whose changes merged one after another holds.

    One artifact alone is unpacked with no folder of its own, so a bundle's place is its last three names."""
    kept = Path(kept)
    kept.mkdir(parents=True, exist_ok=True)
    lines = {"builds.tsv": [], "verdicts.tsv": []}
    for path in sorted(Path(source).rglob("*")):
        inside = Path(*path.parts[-3:])
        if path.is_file() and path.name in lines:
            lines[path.name] += path.read_text().splitlines()
        elif path.is_file() and path.name.endswith(".tar.gz"):
            if (kept / inside).exists():
                print(f"two jobs began a build in one second: {path} is left out")
                continue
            (kept / inside).parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, kept / inside)
    for name, rows in lines.items():
        (kept / name).write_text("".join(f"{row}\n" for row in sorted(set(rows))))
    print(f"{len(list(kept.rglob('*.tar.gz')))} bundles kept")


def own_bundles(kept):
    """This job's finished captures: what it began after its change was made, the probe with it."""
    stamps = {row[0] for row in ledger() if row[3] == "captured"} if (Path(kept) / "builds.tsv").exists() else set()
    return [
        path
        for path in sorted(Path(kept).rglob("*.bga-bundle.tar.gz"))
        if path.name.split(".")[0] in stamps
        and ("probe" in path.parts or path.stat().st_mtime >= STATE.stat().st_mtime)
    ]


def printed(tar_of):
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:xz") as tar:
        tar_of(tar)
    text = base64.b64encode(out.getvalue()).decode()
    for at in range(0, len(text), 3000):
        print("PILOT:" + text[at : at + 3000])


def pack(name, kept):
    """This job's own bundles, whole, and what the kit said: the log is what can be read back."""

    def add(tar):
        for path in map(Path, ("state.json", "bga-comment.md", "capture.err", "report.err", "left.txt", "host.txt")):
            if path.is_file():
                tar.add(path, f"{name}/{path}")
        for path in Path(kept).glob("*.tsv"):
            tar.add(path, f"{name}/{path.name}")
        for path in own_bundles(kept):
            tar.add(path, f"{name}/bundles/{'probe' if 'probe' in path.parts else 'run'}.bga-bundle.tar.gz")

    printed(add)


def earlier(source, kept):
    """`FROM/RUN/ARTIFACT/...`, where a `reviews-` artifact holds the whole history of its run beside its own builds."""
    source, kept = Path(source), Path(kept)
    kept.mkdir(parents=True, exist_ok=True)
    found, rows = [], []
    for run in sorted(source.iterdir()):
        past = {path.parts[-3:] for path in run.glob("history-*/**/*.bga-bundle.tar.gz")}
        for job in sorted(run.glob("history-*")) + sorted(run.glob("reviews-*")):
            wave, name = job.name.split("-", 1)
            lines = [row.split("\t") for path in job.rglob("builds.tsv") for row in path.read_text().splitlines()]
            for path in sorted(job.rglob("*.bga-bundle.tar.gz")):
                if wave == "reviews" and path.parts[-3:] in past:
                    continue
                kind, stamp = path.parts[-3], path.name.split(".")[0]
                row = next(r for r in lines if r[0] == stamp and r[1] == kind)
                found.append((f"{run.name}/{name}/{'probe' if kind == 'probe' else 'run'}.bga-bundle.tar.gz", path))
                plain = kind != "probe" and not re.search(r"-(slow|one|all|fails|cancelled)", name)
                if plain and row[5] == "0":
                    (kept / kind / "default").mkdir(parents=True, exist_ok=True)
                    shutil.copy2(path, kept / kind / "default" / path.name)
                    rows.append("\t".join(row))
    (kept / "builds.tsv").write_text("".join(f"{row}\n" for row in sorted(rows)))
    print(f"{len(found)} bundles, {len(rows)} of them the history of the new builds")
    printed(lambda tar: [tar.add(path, name) for name, path in found])


def unpack(*args):
    *logs, out = args
    for log in logs:
        text = "".join(re.findall(r"PILOT:([A-Za-z0-9+/=]+)", Path(log).read_text()))
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(text))) as tar:
            tar.extractall(out, filter="data")


if __name__ == "__main__":
    steps = {f.__name__: f for f in (pick, warm, change, fault, again, gather, earlier, pack, unpack)}
    steps[sys.argv[1]](*sys.argv[2:])

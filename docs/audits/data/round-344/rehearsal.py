"""The steps of the pilot rehearsal (UX-4140): real freedesktop-sdk changes, each built by the pilot kit on its own runner.

    rehearsal.py pick PROJECT BASE CHURN.json      which changes re-key what on BASE, by BuildStream's own keys
    rehearsal.py warm PROJECT                      BASE built or pulled: what an agent's cache holds before a review
    rehearsal.py change PROJECT JOB                the job's change in the checkout, its sources fetched
    rehearsal.py fault PROJECT JOB                 its fault, after the plain arm: `slow` reads that arm's seconds
    rehearsal.py again PROJECT                     the re-keyed elements' artifacts deleted, for the next arm
    rehearsal.py gather FROM KEPT                  the jobs' kept trees as one
    rehearsal.py pack JOB KEPT                     what the job log carries, as `PILOT:` lines
    rehearsal.py unpack LOG... OUT                 those lines back

A change after BASE is applied; one before it is undone, which re-keys the same elements. SERIES names the jobs.
`slow` adds one command that burns CPU for a share of the plain arm's wall. `state.json` holds what one step leaves the next.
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
BURN = (
    'end=$(( $(date +%s) + {seconds} )); while [ "$(date +%s)" -lt "$end" ]; do '
    "head -c 200000000 /dev/zero | sha256sum > /dev/null; done"
)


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
            json.dumps(
                {"sha": row["sha"], "at": row["at"], "subject": row["subject"], "how": how, "rekeyed": moved}
            ),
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
    state = json.loads(STATE.read_text())
    state["how"] = apply_change(project, job(name)["sha"], series()["base"])
    now = shown(project, series()["target"])
    state["rekeyed"] = sorted(n for n, (key, _) in now.items() if state["base"].get(n) != key)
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


def fault(project, name):
    this = job(name)
    path = Path(project) / "elements" / this.get("element", "-")
    state = json.loads(STATE.read_text())
    if this.get("fault") == "slow":
        plain = [row for row in ledger() if row[3] == "plain"][-1]
        state["added_s"] = round(this["share"] * int(plain[4]))
        add_command(path, BURN.format(seconds=state["added_s"]), end=False)
        print(f"{name}: {this['element']} burns {state['added_s']} s more, {this['share']:.0%} of the plain {plain[4]} s")
    elif this.get("fault") == "fail":
        add_command(path, "exit 1", end=True)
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


def pack(name, kept):
    """The run directory of this job's own bundle and what the kit said: the log is what can be read back."""
    out = io.BytesIO()
    with tarfile.open(fileobj=out, mode="w:xz") as tar:
        for path in map(Path, ("state.json", "bga-comment.md", "capture.err", "report.err", "left.txt", "host.txt")):
            if path.is_file():
                tar.add(path, f"{name}/{path}")
        for path in Path(kept).glob("*.tsv"):
            tar.add(path, f"{name}/{path.name}")
        stamps = {row[0] for row in ledger() if row[3] == "captured"} if (Path(kept) / "builds.tsv").exists() else set()
        for path in Path(kept).rglob("*.tar.gz"):
            if path.name.split(".")[0] not in stamps or path.stat().st_mtime < STATE.stat().st_mtime:
                continue
            with tarfile.open(path) as bundle:
                for member in bundle:
                    if re.fullmatch(r"[^/]+/run/[^/]+\.json", member.name):
                        member.name = f"{name}/run/{member.name.rsplit('/', 1)[1]}"
                        tar.addfile(member, bundle.extractfile(member))
    text = base64.b64encode(out.getvalue()).decode()
    for at in range(0, len(text), 3000):
        print("PILOT:" + text[at : at + 3000])


def unpack(*args):
    *logs, out = args
    for log in logs:
        text = "".join(re.findall(r"PILOT:([A-Za-z0-9+/=]+)", Path(log).read_text()))
        with tarfile.open(fileobj=io.BytesIO(base64.b64decode(text))) as tar:
            tar.extractall(out, filter="data")


if __name__ == "__main__":
    steps = {f.__name__: f for f in (pick, warm, change, fault, again, gather, pack, unpack)}
    steps[sys.argv[1]](*sys.argv[2:])

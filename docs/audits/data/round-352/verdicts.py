"""Each judged build of the three series by the kit's own command, from whole bundles (UX-4300). PYTHONPATH picks the `bga`.

    verdicts.py BUNDLES [ROUND ...]      BUNDLES/round-N/JOB/{run,probe}.bga-bundle.tar.gz

The history of rounds 344 and 348 is their own first wave; round 352's is each finished normal build of both, judged ones included.
round, build, kind (normal, or its slowdown), class, elements built, CPU, wall s, x of the build before the slowdown (sum of the elements),
element ratio, its gate, the total's, the efficiency gate, exit code, what the comment says of single elements.
"""

import json
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
KIT = ["--band-from-class", "10", "--elements-from-class", "15", "--format", "ci-comment"]
KIT += ["--fail-on-regression", "--fail-on-efficiency-regression"]
#: How the comment's sentences on single elements begin, and what each goes by. The last is on the machine.
SAYS = {
    "Slower": "red",
    "Much more CPU time": "CPU",
    "By the clock alone": "clock",
    "The median element took": "machine",
}


def inside(path, name):
    with tarfile.open(path) as tar:
        return json.load(tar.extractfile(name))


class Build:
    """One bundle; `None` in `slowed` is a normal build, which a slowed job's probe is too."""

    def __init__(self, path, round_, job, wave):
        self.path, self.round, self.wave = path, round_, wave
        self.probe = path.name.startswith("probe")
        self.name, self.type = job["name"] + (" before" if self.probe else ""), job.get("type", "review")
        self.slowed = None if self.probe else job.get("fault")
        self.stamp = inside(path, "bundle.json")["stamp"]
        self.context = inside(path, "capture/run/run-context.json")
        self.spans = [s for s in inside(path, "capture/run/trace.json")["spans"] if "|BUILD|" in s["task_key"]]
        self.finished = job.get("fault") not in ("fail", "cancel") and all(s["status"] == "SUCCESS" for s in self.spans)

    def work(self):
        return sum(s["dur_us"] for s in self.spans)


def read(bundles, round_):
    asked = json.loads((HERE.parent / f"round-{round_}/series.json").read_text())
    jobs = [(job, wave) for wave in ("history", "reviews") for job in asked[wave]]
    found = [
        Build(path, round_, job, wave)
        for job, wave in jobs
        for path in sorted((bundles / f"round-{round_}" / job["name"]).glob("*.bga-bundle.tar.gz"))
    ]
    return [build for build in found if build.finished]


def judge(build, past, flags=()):
    """The kit's `judge`: the unpacked capture against the class's kept bundles."""
    with tempfile.TemporaryDirectory() as tmp:
        kept, comment = Path(tmp) / "kept", Path(tmp) / "comment.md"
        kept.mkdir()
        for other in past:
            shutil.copy2(other.path, kept / f"{other.stamp}.bga-bundle.tar.gz")
        with tarfile.open(build.path) as tar:
            tar.extractall(tmp, filter="data")
        if build.probe:  # captured under the type `probe`, so that the live job did not keep it as history
            context = Path(tmp) / "capture/run/run-context.json"
            context.write_text(context.read_text().replace('"probe"', json.dumps(build.type)))
        ask = ["compare", "@class", f"{tmp}/capture/run", "--bundles", str(kept), "-o", str(comment), *KIT, *flags]
        done = subprocess.run(
            [sys.executable, "-m", "bga.cli", *ask], capture_output=True, text=True, cwd=tmp
        )  # -m reads the folder it is in first
        return done.returncode, comment.read_text() if comment.exists() else done.stderr


def cpu(build):
    model = next(iter(re.findall(r'"([^"]*(?:EPYC|Xeon|XEON)[^"]*)"', json.dumps(build.context))), "?")
    return re.sub(r"\(R\)|AMD |Intel |INTEL|XEON|PLATINUM|Processor|\d+-Core|CPU.*", "", model).strip()


def line(build, past, before):
    code, text = judge(build, past)
    gates = {g: re.search(rf"\| {g}[^|]*\| ([^|]+) \|", text) for g in ("Element", "Wall-clock", "Whole-build")}
    ratio = re.search(r"x([\d.]+) of the expected", text)
    said = []
    for start, by in SAYS.items():
        for told in re.findall(rf"^{start}(.*)$", text, re.M):
            named = re.findall(r"`components/(?:_private/)?([^`]+)\.bst`[^(]*\((x[\d.]+)\)", told)
            said.append(f"{by}: {', '.join(map(' '.join, named))}" if named else by)
    clock = build.context["wall_clock"]
    real = f"{build.work() / before.work():.2f}" if before and build.slowed else "-"
    row = [build.round, build.name, build.slowed or "normal", build.type, len(build.spans), cpu(build)]
    row += [round((clock["end_us"] - clock["start_us"]) / 1e6), real, ratio.group(1) if ratio else "-"]
    row += [m.group(1).strip() if m else "-" for m in gates.values()]
    return "\t".join(map(str, [*row, code, " / ".join(said) or "-"]))


def main(bundles, *rounds):
    rounds = list(map(int, rounds)) or [344, 348, 352]
    builds = {n: read(Path(bundles), n) for n in sorted({344, 348, *rounds})}
    earlier = [b for n in (344, 348) for b in builds[n] if not b.slowed and not b.probe]
    todo = []
    for number in rounds:
        probes = {b.name.removesuffix(" before"): b for b in builds[number] if b.probe}
        past = earlier if number == 352 else [b for b in builds[number] if b.wave == "history"]
        for build in builds[number]:
            if build.wave == "reviews":
                todo.append((build, [b for b in past if b.type == build.type], probes.get(build.name)))
    with ThreadPoolExecutor(4) as pool:
        for row in pool.map(lambda ask: line(*ask), todo):
            print(row, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])

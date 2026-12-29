"""Each judged build of the series by the kit's own command, over the class's finished history builds (UX-4220). PYTHONPATH picks the `bga`.

    verdicts.py OUT      OUT is what `round-344/rehearsal.py unpack` wrote

name, elements built, CPU, wall s, real slowdown (the work of this build over that of the build before the fault, on one machine),
element ratio, its gate, the total's gate, the efficiency gate, exit code, the elements that the comment names.
"""

import json
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "round-344"))
import replay

SERIES = json.loads((HERE / "series.json").read_text())
KIT = ["--band-from-class", "10", "--elements-from-class", "15", "--format", "ci-comment"]
KIT += ["--fail-on-regression", "--fail-on-efficiency-regression"]


def work(run):
    spans = json.loads((run / "trace.json").read_text())["spans"]
    return sum(s["dur_us"] for s in spans if "|BUILD|" in s["task_key"] and s["status"] == "SUCCESS")


def cpu(job):
    model = re.search(r"model name\s*: (.*)", (job / "host.txt").read_text()).group(1)
    return re.sub(r"\(R\)|AMD |Intel |INTEL|XEON|PLATINUM|Processor|\d+-Core|CPU.*", "", model).strip()


def finished(job):
    return (job / "run/trace.json").exists() and "build success" in (job / "host.txt").read_text()


def judge(out, name, past, flags):
    """`past` lands as it was built: the kept tree of the job, class by class."""
    with tempfile.TemporaryDirectory() as tmp:
        kept, comment = Path(tmp) / "kept", Path(tmp) / "comment.md"
        kept.mkdir()
        for other in past:
            files = replay.load(out / other / "run")
            stamp = (out / other / "builds.tsv").read_text().split("\t")[0]
            replay.bundled(kept / f"{stamp}.bga-bundle.tar.gz", MANIFESTS[other], files, 0)
        done = subprocess.run(
            [
                "bga",
                "compare",
                "@class",
                str(out / name / "run"),
                "--bundles",
                str(kept),
                "-o",
                str(comment),
                *KIT,
                *flags,
            ],
            capture_output=True,
            text=True,
        )
        return done.returncode, comment.read_text() if comment.exists() else done.stderr


MANIFESTS = {}


def main(out, *flags):
    out = Path(out)
    history = [j for j in SERIES["history"] if finished(out / j["name"])]
    MANIFESTS.update({j["name"]: replay.manifest_of(replay.load(out / j["name"] / "run")) for j in history})
    asked = [j for j in SERIES["reviews"] if finished(out / j["name"])]

    def line(this):
        name, job = this["name"], out / this["name"]
        code, text = judge(out, name, [j["name"] for j in history if j["type"] == this["type"]], flags)
        gates = {g: re.search(rf"\| {g}[^|]*\| ([^|]+) \|", text) for g in ("Element", "Wall-clock", "Whole-build")}
        ratio = re.search(r"x([\d.]+) of the expected time", text)
        named = re.search(r"^(?:Slower|Much slower[^:]*): (.*)$", text, re.M)
        real = f"{work(job / 'run') / work(job / 'probe'):.2f}" if (job / "probe").is_dir() else "-"
        wall = [r.split("\t") for r in (job / "builds.tsv").read_text().splitlines()]
        wall = max((r for r in wall if r[1] == this["type"]), key=lambda r: r[0])[4]
        rekeyed = len(json.loads((job / "state.json").read_text())["rekeyed"])
        said = [m.group(1).strip() if m else "-" for m in gates.values()]
        who = re.sub(r"`components/(?:_private/)?([^`]+)\.bst`", r"\1", named.group(1)) if named else "-"
        return "\t".join(
            map(str, [name, rekeyed, cpu(job), wall, real, ratio.group(1) if ratio else "-", *said, code, who])
        )

    print(len(history), "history builds")
    with ThreadPoolExecutor(4) as pool:
        for row in pool.map(line, asked):
            print(row, flush=True)


if __name__ == "__main__":
    main(*sys.argv[1:])

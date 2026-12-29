"""One line for each job of the rehearsal, from its unpacked readings (UX-4140).

    table.py OUT          OUT is what `rehearsal.py unpack` wrote

job, elements, CPU, plain and captured wall in seconds, their ratio, seconds added, what judged it, exit code, the gates that failed, headline, baseline.
"""

import json
import re
import sys
from pathlib import Path

SERIES = json.loads((Path(__file__).resolve().parent / "series.json").read_text())


def lines(path):
    return [row.split("\t") for row in path.read_text().splitlines()] if path.exists() else []


def main(out):
    out, landed, mine = Path(out), {}, {}
    seen = {tuple(r) for j in SERIES["history"] for r in lines(out / j["name"] / "builds.tsv")}
    for j in SERIES["history"]:
        landed |= {r[0]: j["name"] for r in lines(out / j["name"] / "builds.tsv") if r[3] == "captured"}
    for wave in ("history", "reviews"):
        for j in SERIES[wave]:
            here = out / j["name"]
            if not here.is_dir():
                continue
            rows = [r for r in lines(here / "builds.tsv") if wave == "history" or tuple(r) not in seen]
            mine = {r[3]: r for r in rows}
            wall = {arm: int(r[4]) for arm, r in mine.items()}
            verdict = [v for v in lines(here / "verdicts.tsv") if v[0] == mine.get("captured", [""])[0]]
            by, code = verdict[0][3:5] if verdict else ("-", "-")
            text = (here / "bga-comment.md").read_text() if (here / "bga-comment.md").exists() else ""
            errors = (here / "report.err").read_text() if (here / "report.err").exists() else ""
            headline = re.search(r"^\*\*(.+?)\*\*(?: — wall-clock (.*))?", text, re.M)
            base = re.search(r"Baseline: ([^\s;]+)", errors)
            state = json.loads((here / "state.json").read_text())
            cpu = re.search(r"model name\s*: (.*)", (here / "host.txt").read_text()).group(1)
            failed = [g for g in ("Wall-clock", "Whole-build") if re.search(rf"\| {g}[^|]*\| FAIL", text)]
            plain, own = wall.get("plain"), wall.get("captured")
            print(
                *(
                    j["name"],
                    len(state["rekeyed"]),
                    re.sub(r"\(R\)|AMD |Intel |Processor|\d+-Core|CPU.*", "", cpu).strip(),
                ),
                *(plain or "-", own or "-", f"{own / plain:.3f}" if plain and own else "-", state.get("added_s", 0)),
                *(by, code, "+".join(failed) or "-", " ".join(filter(None, headline.groups())) if headline else "-"),
                landed.get(base.group(1), "?") if base else "-",
                sep="\t",
            )


main(sys.argv[1])

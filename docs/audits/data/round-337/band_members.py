"""What `bga compare --band-from-class` answers when some of the class's last builds failed or were cold (UX-4000).

band_members.py STORE OUT : STORE is a project `plant_store.py` made, OUT a directory for the variants.
"""

import json
import os
import random
import shutil
import subprocess
import sys

source, out = os.path.join(sys.argv[1], ".bga", "runs"), sys.argv[2]
rng = random.Random(1)


def edit(path, change):
    with open(path) as handle:
        context = json.load(handle)
    change(context)
    os.remove(path)  # a hard link to the source store's own
    with open(path, "w") as handle:
        json.dump(context, handle)


def length(factor=None, seconds=None):
    def change(context):
        clock = context["wall_clock"]
        took = seconds * 1e6 if seconds else (clock["end_us"] - clock["start_us"]) * factor
        clock["end_us"] = clock["start_us"] + int(took)

    return change


def failed(low, high):
    def change(context):
        context["build_outcome"].update(failed_elements=["components/bison.bst"], failed_count=1)
        length(seconds=rng.uniform(low, high))(context)

    return change


def cold(context):
    context["queue_summary"]["build"] = {"processed": 90, "skipped": 0, "failed": 0}


def of_one_class(stamp):
    with open(os.path.join(source, stamp, "run", "run-context.json")) as handle:
        context = json.load(handle)
    return context["build_class"]["type"] == "review" and context["host_manifest"]["cpu_model"] == "EPYC A"


stamps = [s for s in sorted(os.listdir(source)) if of_one_class(s)][-14:]
CASES = {
    "nothing changed": {},
    "candidate +40%": {-1: length(1.4)},
    "candidate +40%, 5 of the 10 failed": {**dict.fromkeys((3, 5, 7, 9, 11), failed(300, 2000)), -1: length(1.4)},
    "candidate +4%, 6 of the 10 failed": {**dict.fromkeys((3, 4, 5, 7, 9, 11), failed(299, 301)), -1: length(1.04)},
    "one of the 10 was cold": {6: cold},
}
for name, changes in CASES.items():
    project = os.path.join(out, name.replace(" ", "-"))
    shutil.rmtree(project, ignore_errors=True)
    for stamp in stamps:
        shutil.copytree(
            os.path.join(source, stamp), os.path.join(project, ".bga", "runs", stamp), copy_function=os.link
        )
    with open(os.path.join(project, "project.conf"), "w") as handle:
        handle.write("name: x\n")
    for index, change in changes.items():
        edit(os.path.join(project, ".bga", "runs", stamps[index], "run", "run-context.json"), change)
    said = subprocess.run(
        ["bga", "compare", "@prev", "@last", "--band-from-class"], cwd=project, capture_output=True, text=True
    )
    print(f"== {name}: exit {said.returncode}")
    for line in (said.stdout + said.stderr).splitlines():
        if line.lstrip().startswith(("Verdict", "Judged", "Error")):
            print("  ", line.strip()[:200])

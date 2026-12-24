import os, re, subprocess, sys, json

R, MAIN, S = map(os.path.abspath, sys.argv[1:4])  # this checkout, one of main, an empty directory
X = R + "/examples/19-recc-cache-only"
sys.path[:0] = [X, R]
import shared_cache as s

m = s.Machine(S, "m")
m.bst("build", "giant.bst", log="prime.log")
outs = {}
for name, root in (("warm", R), ("main", MAIN), ("here", R)):
    m.bst("artifact", "delete", "giant.bst", log="del.log")
    d = f"{m.dir}/{name}"
    os.makedirs(d)
    os.chdir(root)
    argv = ["strace", "-f", "-qq", "-e", "trace=socket", "-o", d + "/st", "--"] if 0 else []
    r = subprocess.run(
        [
            *argv,
            sys.executable,
            "-m",
            "bga.cli",
            "capture",
            "run",
            "--recc-metrics",
            "redirect",
            "--invocation-log",
            d + "/inv.jsonl",
            X,
            d + "/p.json",
            "--",
            "bst",
            *m.options,
            "build",
            "giant.bst",
        ],
        env={**m.env, "PYTHONPATH": root},
        cwd=root,
        capture_output=True,
        text=True,
    )
    t = r.stdout + r.stderr
    t = re.sub(re.escape(d), "D", t)
    t = re.sub(r"/tmp/[\w./-]+", "TMP", t)
    t = re.sub(r"\d+(\.\d+)?", "N", t)
    t = re.sub(r"\b[0-9a-fN]{6,}\b", "H", t)
    outs[name] = (r.returncode, sorted(set(t.splitlines())))
    j = json.load(open(d + "/p.json"))
    print(name, r.returncode, sorted(j) == 0 or len(j), sorted(os.listdir(d)))
    outs[name + "k"] = (set(j), set(j["recc"]["giant.bst"]))
import difflib

print("\n".join(l for l in difflib.unified_diff(outs["main"][1], outs["here"][1], n=0, lineterm="")))
print(
    "report keys only here",
    outs["herek"][0] - outs["maink"][0],
    outs["herek"][1] - outs["maink"][1],
    "gone",
    outs["maink"][1] - outs["herek"][1],
)

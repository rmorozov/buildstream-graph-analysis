"""UX-2274: a seeded generator writes a BuildStream project from named topology parameters.

    python3 -m tools.vcpu.topology --seed S [--family F] [--param k=v ...] --out DIR
        (--toolchain-manifest FILE | --toolchain-sha HEX)

The project lands in DIR/topo-<sha12>: the name hashes the canonical project parameters (seed
included), GENERATOR_VERSION and the staged toolchain's manifest sha, never the lab plan
(cores, arms, tenant, repeats, seeds). `bga-topology.json` at its root holds the parameters, the
plan, `defaults`, W, CP and every step's declared virtual seconds: steps[element][kind][key].
Same parameters, same bytes. Pure Python; the host's gcc, make, ninja and cmake are not needed.

Each element builds one shared library (a link step), or one executable for `link-final` and
for lto elements, whose last unit is `main`; an executable is never linked against. A unit is
eight lines and one symbol; a library's last unit also calls its dependencies' last symbols, so
every unit resolves at its link (`-Wl,--no-undefined`). An lto element has partitions + 1
units, every function `noinline, used`, and declares lto1 keys `wpa` and `ltrans0`..`ltrans<P>`.
CP assumes max_jobs when it is an integer, else one job; `critical_path(topo, jobs)` redoes it.
"""

import argparse
import hashlib
import json
import math
import pathlib
import shutil
import sys

from tools.vcpu.stage import MANIFEST

GENERATOR_VERSION = 2
FAMILIES = ("chain", "wide", "layered", "fanin-objects", "fanin-libs", "mixed")
BUILD_SYSTEMS = ("make", "ninja", "cmake-make", "cmake-ninja")
ARMS = ("off", "auto", "patched", "fixed")
KNOB_WORDS = ("N", "N/2", "safe")
ATTR = "__attribute__((noinline, used))"
MIXED_UNITS = "giant:256@0.1,narrow:2"

PROJECT_DEFAULTS = {
    "family": "layered",
    "depth": 4,
    "width": 4,
    "edge_p": 0.5,
    "units": None,
    "unit_s": "1.0,0.5",
    "link_s": 0.0,
    "link_inputs": 16,
    "build_system": "make",
    "notparallel": 0.0,
    "lto": 0.0,
    "partitions": 4,
    "lto_as_s": 0.0,
    "dtlto": None,
    "recc": 0.0,
    "recc_mode": "cold",
    "max_jobs": "N",
    "builders": 4,
}
PLAN_DEFAULTS = {"cores": "4,8,13,16,32,64", "arms": ",".join(ARMS), "tenant": [], "repeats": 1, "seeds": []}


class _Draw:
    """Draws keyed by their parts: a sha256 stream, so no draw depends on another's order."""

    def __init__(self, parts):
        self.key = "\x1f".join(str(p) for p in parts)

    def _u(self, n):
        return (int.from_bytes(hashlib.sha256(f"{self.key}\x1f{n}".encode()).digest()[:8], "big") + 1) / 2**64

    def random(self):
        return self._u(0)

    def gauss(self):
        return math.sqrt(-2 * math.log(self._u(1))) * math.cos(2 * math.pi * self._u(2))


def _rng(*parts):
    return _Draw(parts)


def _items(value):
    return [s.strip() for s in value.split(",") if s.strip()] if isinstance(value, str) else list(value)


def _bounded(value, lo, hi, name, cast):
    out = cast(value)
    if not lo <= out <= hi:
        raise ValueError(f"{name}={value!r}: outside {lo}..{hi}")
    return out


def _units(value):
    if isinstance(value, int):
        value = str(value)
    if isinstance(value, str) and value.strip().isdigit():
        return [["u", _bounded(value, 1, 4096, "units", int), None]]
    entries = []
    for item in _items(value) if isinstance(value, str) else value:
        if isinstance(item, str):
            name, _, rest = item.partition(":")
            count, _, share = rest.partition("@")
            item = [name, count, share or None]
        entries.append(
            [
                str(item[0]),
                _bounded(item[1], 1, 4096, "units", int),
                None if item[2] is None else _bounded(item[2], 0, 1, "units share", float),
            ]
        )
    bare = [e for e in entries if e[2] is None]
    if len(bare) != 1 or sum(e[2] or 0 for e in entries) > 1:
        raise ValueError(f"units={value!r}: want one entry without a share, shares summing to at most 1")
    return entries


def _pair(value, name):
    pair = [float(x) for x in _items(value)]
    if len(pair) != 2 or pair[0] < 0 or pair[1] < 0:
        raise ValueError(f"{name}={value!r}: want mean,sigma")
    return pair


def _mix(value):
    entries = []
    for item in _items(value):
        name, _, share = item.partition(":") if isinstance(item, str) else (item[0], ":", item[1])
        if name not in BUILD_SYSTEMS:
            raise ValueError(f"build_system={name!r}: not one of {BUILD_SYSTEMS}")
        entries.append([name, float(share or 1.0)])
    total = sum(e[1] for e in entries)
    return [[n, round(s / total, 6)] for n, s in entries]


def _knob(value, name):
    if isinstance(value, str) and value in KNOB_WORDS:
        return value
    return _bounded(value, 1, 4096, name, int)


def _dtlto(value):
    if value in (None, "", "0", "off", 0):
        return None
    if isinstance(value, dict):
        value = [value["modules"], value["backend_s"], value["burners"]]
    modules, backend_s, burners = _items(value)
    return {"modules": int(modules), "backend_s": float(backend_s), "burners": int(burners)}


def _tenant(value):
    windows = json.loads(value) if isinstance(value, str) else value
    return [[float(x) for x in w] for w in windows]


def resolve(params=None, seed=0):
    """Overrides -> (project, plan): both fully resolved and typed, so spellings of one topology agree."""
    over = dict(params or {})
    unknown = sorted(set(over) - set(PROJECT_DEFAULTS) - set(PLAN_DEFAULTS))
    if unknown:
        raise ValueError(f"unknown parameters {unknown}")
    raw = {**PROJECT_DEFAULTS, **{k: v for k, v in over.items() if k in PROJECT_DEFAULTS}}
    family = raw["family"]
    if family not in FAMILIES:
        raise ValueError(f"family={family!r}: not one of {FAMILIES}")
    cap = 256 if family == "fanin-libs" else 4096
    project = {
        "seed": int(seed),
        "family": family,
        "depth": 1 if family == "wide" else _bounded(raw["depth"], 1, 64, "depth", int),
        "width": 1 if family == "chain" else _bounded(raw["width"], 1, 128, "width", int),
        "edge_p": _bounded(raw["edge_p"], 0, 1, "edge_p", float),
        "units": _units(raw["units"] if raw["units"] is not None else (MIXED_UNITS if family == "mixed" else 8)),
        "unit_s": _pair(raw["unit_s"], "unit_s"),
        "link_s": _bounded(raw["link_s"], 0, 1e9, "link_s", float),
        "link_inputs": _bounded(raw["link_inputs"], 1, cap, "link_inputs", int),
        "build_system": _mix(raw["build_system"]),
        "notparallel": _bounded(raw["notparallel"], 0, 1, "notparallel", float),
        "lto": _bounded(raw["lto"], 0, 1, "lto", float),
        "partitions": _bounded(raw["partitions"], 1, 64, "partitions", int),
        "lto_as_s": _bounded(raw["lto_as_s"], 0, 1e9, "lto_as_s", float),
        "dtlto": _dtlto(raw["dtlto"]),
        "recc": _bounded(raw["recc"], 0, 1, "recc", float),
        "recc_mode": raw["recc_mode"],
        "max_jobs": _knob(raw["max_jobs"], "max_jobs"),
        "builders": _knob(raw["builders"], "builders"),
    }
    if project["recc_mode"] != "cold":  # every run starts a fresh cache: a warm mode would be a label, not a run
        raise ValueError("recc_mode: cold only; warm is not modelled")
    plan_raw = {**PLAN_DEFAULTS, **{k: v for k, v in over.items() if k in PLAN_DEFAULTS}}
    arms = _items(plan_raw["arms"])
    if not set(arms) <= set(ARMS):
        raise ValueError(f"arms={arms}: not within {ARMS}")
    plan = {
        "cores": [_bounded(c, 1, 4096, "cores", int) for c in _items(plan_raw["cores"])],
        "arms": arms,
        "tenant": _tenant(plan_raw["tenant"]),
        "repeats": _bounded(plan_raw["repeats"], 1, 1000, "repeats", int),
        "seeds": [int(s) for s in _items(plan_raw["seeds"])],
    }
    return project, plan


def _name_of(project, toolchain_sha):
    canonical = json.dumps(
        {"generator_version": GENERATOR_VERSION, "toolchain_manifest_sha": toolchain_sha, "project": project},
        sort_keys=True,
        separators=(",", ":"),
    )
    digest = hashlib.sha256(canonical.encode()).hexdigest()
    return f"topo-{digest[:12]}", digest


def _lognormal(rng, mean, sigma):
    if mean == 0 or sigma == 0:
        return mean
    return math.exp(math.log(mean) - sigma * sigma / 2 + sigma * rng.gauss())


def _draw_units(project, eid):
    roll, acc = _rng(project["seed"], "units", eid).random(), 0.0
    bare = next((name, count) for name, count, share in project["units"] if share is None)
    for name, count, share in project["units"]:
        if share is not None and roll < acc + share:
            return name, count
        acc += share or 0.0
    return bare


def _plan_graph(project):
    """[(id, role, deps, units)] in dependency order."""
    fam, depth, width, seed = project["family"], project["depth"], project["width"], project["seed"]
    if fam == "chain":
        return [
            (f"chain-{i:02d}", "chain", [f"chain-{i - 1:02d}"] if i else [], _draw_units(project, f"chain-{i:02d}")[1])
            for i in range(depth)
        ]
    if fam == "wide":
        return [(f"wide-{i:03d}", "wide", [], _draw_units(project, f"wide-{i:03d}")[1]) for i in range(width)]
    if fam == "layered":
        out = []
        for d in range(depth):
            for w in range(width):
                eid = f"L{d}-w{w:02d}"
                deps = [
                    f"L{d - 1}-w{b:02d}"
                    for b in range(width)
                    if d and _rng(seed, "edge", eid, b).random() < project["edge_p"]
                ]
                out.append((eid, "layer", deps, _draw_units(project, eid)[1]))
        return out
    if fam == "fanin-objects":
        return [("link-final", "link-final", [], project["link_inputs"])]
    if fam == "fanin-libs":
        libs = [
            (f"lib-{i:04d}", "lib", [], _draw_units(project, f"lib-{i:04d}")[1]) for i in range(project["link_inputs"])
        ]
        return libs + [("link-final", "link-final", [e[0] for e in libs], 1)]
    classes = [_draw_units(project, f"mixed-{i}") for i in range(width)]
    if not any(c[0] == "giant" for c in classes):
        classes[0] = next(((n, c) for n, c, _ in project["units"] if n == "giant"), classes[0])
    seen, out = {}, []
    for cls, count in classes:
        role = "giant" if cls == "giant" else "narrow"
        out.append((f"{role}-{seen.get(role, 0):02d}", role, [], count))
        seen[role] = seen.get(role, 0) + 1
    return out


def _pick(entries, rng):
    roll, acc = rng.random(), 0.0
    for name, share in entries:
        acc += share
        if roll < acc:
            return name
    return entries[-1][0]


def _obj(build_system, k):
    return f"u_{k:04d}.c.o" if build_system.startswith("cmake") else f"u_{k:04d}.o"


def _element(project, spec, libs):
    eid, role, deps, units = spec
    seed = project["seed"]
    lto = role not in ("link-final",) and _rng(seed, "lto", eid).random() < project["lto"]
    exe = lto or role == "link-final"
    if lto:
        units = project["partitions"] + 1
    build_system = _pick(project["build_system"], _rng(seed, "bs", eid))
    steps = {"cc1": {}, "as": {}, "link": {}}
    for k in range(units):
        steps["cc1"][f"u_{k:04d}.c"] = round(_lognormal(_rng(seed, eid, f"u{k}"), *project["unit_s"]), 6)
        steps["as"][_obj(build_system, k)] = 0.0
    artifact = eid if exe else f"lib{eid}.so"
    steps["link"][artifact] = project["link_s"]
    if lto:
        steps["lto1"] = {"wpa": project["link_s"]}
        for k in range(project["partitions"] + 1):
            steps["lto1"][f"ltrans{k}"] = round(_lognormal(_rng(seed, eid, f"ltrans{k}"), *project["unit_s"]), 6)
            steps["as"][f"ltrans{k}"] = project["lto_as_s"]
    element = {
        "name": f"{eid}.bst",
        "role": role,
        "units": units,
        "deps": [f"{d}.bst" for d in deps],
        "link_deps": [f"{d}.bst" for d in deps if d in libs],
        "build_system": build_system,
        "lto": lto,
        "notparallel": _rng(seed, "np", eid).random() < project["notparallel"],
        "recc": _rng(seed, "recc", eid).random() < project["recc"],
        "artifact": artifact,
        "exec": exe,
    }
    return element, steps


def _duration(el, steps, jobs):
    j = 1 if el["notparallel"] else jobs

    def par(values):
        return max(max(values), sum(values) / j) if values else 0.0

    compile_s = [steps["cc1"][f"u_{k:04d}.c"] + steps["as"][_obj(el["build_system"], k)] for k in range(el["units"])]
    total = par(compile_s) + sum(steps["link"].values())
    if el["lto"]:
        ltrans = [v + steps["as"][k] for k, v in steps["lto1"].items() if k != "wpa"]
        total += steps["lto1"]["wpa"] + par(ltrans)
    return total


def critical_path(topo, jobs):
    """Longest dependency path of per-element durations, an element's steps spread over `jobs`."""
    done = {}
    for el in topo["elements"]:
        start = max((done[d] for d in el["deps"]), default=0.0)
        done[el["name"]] = start + _duration(el, topo["steps"][el["name"]], jobs)
    return round(max(done.values(), default=0.0), 6)


def build(params=None, seed=0, toolchain_sha="unstaged"):
    """The topology as one JSON-able dict, `bga-topology.json`'s content."""
    project, plan = resolve(params, seed)
    graph = _plan_graph(project)
    libs = {eid for eid, role, _, _ in graph if role != "link-final"}
    elements, steps = [], {}
    for eid, role, deps, units in graph:
        el, st = _element(project, (eid, role, deps, units), libs)
        if el["exec"]:
            libs.discard(eid)
        elements.append(el)
        steps[el["name"]] = st
    name, digest = _name_of(project, toolchain_sha)
    mean_s = project["unit_s"][0]
    dtlto = project["dtlto"]
    defaults = {
        "cc1": mean_s,
        "cpp": 0.0,
        "as": 0.0,
        "link": project["link_s"],
        "lto1": mean_s,
        "backend": dtlto["backend_s"] if dtlto else 0.0,
        "lld": 0.0,
        "lld-serial": 0.0,
        "burn": 0.0,
        "probe_s": 0.0,
    }
    topo = {
        "name": name,
        "sha256": digest,
        "generator_version": GENERATOR_VERSION,
        "toolchain_manifest_sha": toolchain_sha,
        "seed": project["seed"],
        "params": project,
        "plan": plan,
        "defaults": defaults,
        "target": "all.bst",
        "elements": elements,
        "steps": steps,
    }
    topo["W"] = round(sum(s for per in steps.values() for kind in per.values() for s in kind.values()), 6)
    topo["cp_jobs"] = project["max_jobs"] if isinstance(project["max_jobs"], int) else 1
    topo["CP"] = critical_path(topo, topo["cp_jobs"])
    return topo


def _unit_source(topo, el, k):
    eid = el["name"][:-4]
    sym = lambda e, i: "sym_" + e.replace("-", "_") + f"_u{i:04d}"
    last = k == el["units"] - 1
    attr = ATTR if el["lto"] else "/* plain */"
    if not last or (not el["exec"] and not el["link_deps"]):
        return (
            f"/* {eid} u{k:04d} */\n{attr}\nint {sym(eid, k)}(int x)\n{{\n    int y = x * 3 + {k};\n"
            f"    y ^= y >> 2;\n    return y + 1;\n}}\n"
        )
    callees = [sym(eid, i) for i in range(el["units"] - 1)] if el["exec"] else []
    callees += [sym(d[:-4], topo["_units"][d] - 1) for d in el["link_deps"]]
    head = "".join(f"extern int {c}(int);\n" for c in callees)
    calls = "".join(f"    y = {c}(y);\n" for c in callees)
    if el["exec"]:
        return f"{head}int main(int argc, char **argv)\n{{\n    int y = argc;\n{calls}    return y & 1;\n}}\n"
    return f"{head}int {sym(eid, k)}(int x)\n{{\n    int y = x;\n{calls}    return y + 1;\n}}\n"


def _flags(el):
    return "-O2 -flto -flto-partition=max" if el["lto"] else "-O0"


def _libs_arg(el):
    return " ".join(f"-l{d[:-4]}" for d in el["link_deps"])


def _makefile(el):
    srcs = " \\\n\t".join(f"u_{k:04d}.c" for k in range(el["units"]))
    cc = "recc gcc" if el["recc"] else "gcc"
    shared = "" if el["exec"] else " -shared -fPIC -Wl,--no-undefined"
    pic = "" if el["exec"] else " -fPIC"
    libs = f" -Wl,--no-as-needed {_libs_arg(el)}" if el["link_deps"] else ""
    text = (
        f"CC = {cc}\nCFLAGS = {_flags(el)}{pic}\nLDFLAGS = -L/usr/lib -Wl,-rpath-link,/usr/lib\n"
        f"SRCS = {srcs}\nOBJS = $(SRCS:.c=.o)\n\nall: {el['artifact']}\n\n"
        f"{el['artifact']}: $(OBJS)\n\t$(CC) $(CFLAGS){shared} -o $@ $(OBJS) $(LDFLAGS){libs}\n\n"
        "%.o: %.c\n\t$(CC) $(CFLAGS) -c -o $@ $<\n"
    )
    return text + (".NOTPARALLEL:\n" if el["notparallel"] else "")


def _ninja(el):
    cc = "recc gcc" if el["recc"] else "gcc"
    pic = "" if el["exec"] else " -fPIC"
    shared = "" if el["exec"] else " -shared -fPIC -Wl,--no-undefined"
    libs = f" -Wl,--no-as-needed {_libs_arg(el)}" if el["link_deps"] else ""
    objs = [f"u_{k:04d}.o" for k in range(el["units"])]
    lines = [
        f"cc = {cc}",
        f"cflags = {_flags(el)}{pic}",
        "ldflags = -L/usr/lib -Wl,-rpath-link,/usr/lib",
        "",
        "rule cc",
        "  command = $cc $cflags -c -o $out $in",
        "rule link",
        f"  command = $cc $cflags{shared} -o $out $in $ldflags{libs}",
        "",
    ]
    lines += [f"build {o}: cc {o[:-2]}.c" for o in objs]
    return "\n".join(lines + [f"build {el['artifact']}: link {' '.join(objs)}", f"default {el['artifact']}", ""])


def _cmake(el):
    eid = el["name"][:-4]
    srcs = "\n    ".join(f"u_{k:04d}.c" for k in range(el["units"]))
    add = f"add_executable({eid}" if el["exec"] else f"add_library({eid} SHARED"
    lines = ["cmake_minimum_required(VERSION 3.10)", f"project({eid} C)", f'set(CMAKE_C_FLAGS "{_flags(el)}")']
    if el["recc"]:
        lines.append("set(CMAKE_C_COMPILER_LAUNCHER recc)")
    if not el["exec"]:
        lines += ["set(CMAKE_POSITION_INDEPENDENT_CODE ON)", 'set(CMAKE_SHARED_LINKER_FLAGS "-Wl,--no-undefined")']
    lines += ["link_directories(/usr/lib)", f"{add}\n    {srcs})"]
    if el["link_deps"]:
        lines.append(f"target_link_libraries({eid} PRIVATE -Wl,--no-as-needed {_libs_arg(el)})")
    return "\n".join(lines) + "\n"


def _recipe(el):
    jobs = "1" if el["notparallel"] else "%{max-jobs}"
    bs = el["build_system"]
    artifact, dest = el["artifact"], "/usr/bin" if el["exec"] else "/usr/lib"
    # make reads its width from MAKEFLAGS, which bga's shim replaces with the pool's auth; an argv -jN would mint its own
    pooled = bs in ("make", "cmake-make")
    width = "" if pooled else f" -j{jobs}"
    if bs.startswith("cmake"):
        gen = "Ninja" if bs.endswith("ninja") else "Unix Makefiles"
        configure = [f'cmake -S . -B build -G "{gen}"']
        build_cmd, artifact = f"cmake --build build{width}", f"build/{artifact}"
    else:
        configure, build_cmd = [], f"{bs}{width}"
    deps = ["toolchain.bst"] + el["deps"]
    text = "kind: manual\ndepends:\n" + "".join(f"- filename: {d}\n  type: build\n" for d in deps)
    if pooled:
        text += f"environment:\n  MAKEFLAGS: -j{jobs}\n"
    text += f"sources:\n- kind: local\n  path: src/{el['name'][:-4]}\nconfig:\n  strip-commands: []\n"
    if configure:
        text += "  configure-commands:\n" + "".join(f"  - {c}\n" for c in configure)
    text += f"  build-commands:\n  - {build_cmd}\n  install-commands:\n"
    # the staged toolchain has cmake and no coreutils: an install with mkdir or cp exits 127
    text += f'  - cmake -E make_directory "%{{install-root}}{dest}"\n  - cmake -E copy {artifact} "%{{install-root}}{dest}/"\n'
    return text


def write(topo, out_root, toolchain_dir=None):
    """Write the project under out_root/<name>; returns its path."""
    root = pathlib.Path(out_root) / topo["name"]
    if root.exists():
        shutil.rmtree(root)
    topo = {**topo, "_units": {el["name"]: el["units"] for el in topo["elements"]}}
    (root / "elements").mkdir(parents=True)
    tool = root / "files" / "toolchain"
    if toolchain_dir:
        shutil.copytree(toolchain_dir, tool, symlinks=True)
        staged = tool / MANIFEST  # the lab and C2 read `as_folded` here, not the stager's manifest
        topo["as_folded"] = staged.exists() and "as" in json.loads(staged.read_text("utf-8")).get("folded", [])
    else:
        tool.mkdir(parents=True)
        (tool / ".staged-by-the-lab").write_text("", encoding="utf-8")
    elements = root / "elements"
    (elements / "toolchain.bst").write_text("kind: import\nsources:\n- kind: local\n  path: files/toolchain\n", "utf-8")
    for el in topo["elements"]:
        src = root / "src" / el["name"][:-4]
        src.mkdir(parents=True)
        for k in range(el["units"]):
            (src / f"u_{k:04d}.c").write_text(_unit_source(topo, el, k), "utf-8")
        bs = el["build_system"]
        if bs == "make":
            (src / "Makefile").write_text(_makefile(el), "utf-8")
        elif bs == "ninja":
            (src / "build.ninja").write_text(_ninja(el), "utf-8")
        else:
            (src / "CMakeLists.txt").write_text(_cmake(el), "utf-8")
        (elements / el["name"]).write_text(_recipe(el), "utf-8")
    depended = {d for el in topo["elements"] for d in el["deps"]}
    sinks = sorted(el["name"] for el in topo["elements"] if el["name"] not in depended)
    (elements / "all.bst").write_text("kind: stack\ndepends:\n" + "".join(f"- {s}\n" for s in sinks), "utf-8")
    (root / "project.conf").write_text(f"name: {topo['name']}\nmin-version: 2.0\nelement-path: elements\n", "utf-8")
    del topo["_units"]
    (root / "bga-topology.json").write_text(json.dumps(topo, indent=1, sort_keys=True) + "\n", "utf-8")
    return root


def main(argv=None):
    ap = argparse.ArgumentParser(prog="python3 -m tools.vcpu.topology", description=(__doc__ or "").splitlines()[0])
    ap.add_argument("--seed", type=int, required=True)
    ap.add_argument("--family", choices=FAMILIES)
    ap.add_argument("--param", action="append", default=[], metavar="k=v")
    ap.add_argument("--out", required=True)
    ap.add_argument("--toolchain-dir")
    sha = ap.add_mutually_exclusive_group(required=True)
    sha.add_argument("--toolchain-manifest", help="file whose sha256 names the staged toolchain")
    sha.add_argument("--toolchain-sha")
    args = ap.parse_args(argv)
    params = dict(p.partition("=")[::2] for p in args.param)
    if args.family:
        params["family"] = args.family
    if args.toolchain_manifest:
        tsha = hashlib.sha256(pathlib.Path(args.toolchain_manifest).read_bytes()).hexdigest()
    else:
        tsha = args.toolchain_sha
    topo = build(params, args.seed, tsha)
    root = write(topo, args.out, args.toolchain_dir)
    print(f"{root} W={topo['W']} CP={topo['CP']} (jobs {topo['cp_jobs']})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

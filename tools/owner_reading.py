#!/usr/bin/env python3
"""UX-2017: the owner's 16-core reading, one command, one JSON (`python3 tools/owner_reading.py --out reading.json`).

Checks the host (bwrap and userns, on ARM a writable `/nix`, BuildStream 2.8, `bga` on PATH, `/usr/bin/time`), stages the
toolchain, runs `bga doctor --jobserver` on 11-serial-giant and refuses to measure on a failed check, then runs the
legs of UX-1280, UX-1520, UX-1548, UX-1858's 16-core arm and UX-2216's patched pool. After each leg the JSON is
rewritten whole: host line and load, per build the arm, repeat, wall, cores busy, peak and the books' final row,
every `::notice` raw. A second run of the same command on the same head resumes: a finished leg is not run again,
a failed or interrupted one is. `reading.logs.tar.gz` beside the JSON carries every leg's logs. `--plan` prints the legs and
the estimate and exits; `--dry-run` writes the JSON from a fake leg runner without building anything; `--only` and
`--skip` take leg names; `--fresh` starts over.
"""

import argparse
import collections
import datetime
import json
import os
import pathlib
import platform
import re
import shutil
import subprocess
import sys
import tarfile
import time
from dataclasses import dataclass, field
from typing import Callable, Optional

REPO = pathlib.Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO))  # run as a script from a fresh clone: `tools.` imports resolve against it
SCHEMA = "bga-owner-reading/1"
GIANT = "examples/11-serial-giant"
ARMS = f"{GIANT}/graviton_arms.sh"
TOOLCHAIN = REPO / "examples/05-cmake-cpp-toolchain/files/toolchain"
#: Every child's TMPDIR unless the caller set one: legs run programs they build there, which a noexec /tmp refuses.
SCRATCH = REPO / ".tmp/reading"
DONE = ("ok", "skipped")  # a resumed run never repeats these; failed and interrupted legs run again


@dataclass
class Leg:
    name: str
    rows: tuple
    minutes: int  # upper bound: the 16x A72 Graviton readings (UX-1014, run 36086044196)
    argv: list
    arms: tuple  # the fake runner's arms, and the arms a reader expects
    env: dict = field(default_factory=dict)
    repeats: int = 1  # graviton_arms.sh repeats three times itself; a python leg is run this many times
    needs: Optional[Callable[[], Optional[str]]] = None  # returns why the head cannot run the leg yet


def _gate_mode(text: Optional[str] = None) -> Optional[str]:
    usage = re.search(r"usage: \$0 ([a-z0-9|]+)", (REPO / ARMS).read_text() if text is None else text)
    if usage and "gate" in usage.group(1).split("|"):
        return None
    return "UX-1856 has not landed the gate, and UX-1858 has not added graviton_arms.sh's `gate` mode on this head"


def _arms(mode, minutes, rows, arms):
    return Leg(mode, rows, minutes, ["sh", ARMS, mode], arms)


LEGS = [
    Leg(
        "subpool",
        ("UX-1548",),
        3,
        [sys.executable, "tests/subpool_measure.py", "arms"],
        ("ceiling-idle", "widen-idle", "adaptive-idle", "ceiling-busy", "widen-busy", "adaptive-busy"),
        repeats=3,
    ),
    Leg("tokencost", ("UX-1520",), 2, [sys.executable, "tests/subpool_measure.py", "tokens"], ("bare", "client")),
    Leg(
        "calibrate",
        ("UX-1280",),
        8,
        [sys.executable, f"{GIANT}/calibrate_width.py", GIANT, "1", "2", "4", "8", "16"],
        ("calibrate",),
        env={"CALIBRATE_GIANT_LINES": "1800"},
    ),
    _arms("pairs", 13, ("UX-1280", "UX-1520"), ("off", "auto")),
    _arms("heavy", 60, ("UX-1280", "UX-1520"), ("off", "auto")),
    _arms("width", 25, ("UX-1280", "UX-2502"), ("quarter", "half", "most", "full", "plain")),
    _arms("uneven", 40, ("UX-1280", "UX-2503"), ("j-quarter", "j-half", "j-full", "auto", "pool-half")),
    _arms("cap3", 19, ("UX-1280",), ("off", "auto")),
    _arms("mixed8", 15, ("UX-1280",), ("off8", "auto8")),
    _arms("twogiants", 15, ("UX-1280",), ("off", "autocap")),
    _arms("widechain", 15, ("UX-1280",), ("off", "autocap")),
    _arms("overhead", 35, ("UX-1520",), ("none", "capture", "trace", "spine", "all")),
    _arms(
        "patched",
        40,
        ("UX-2216", "UX-2215"),
        tuple(f"{e}-{a}" for e in ("giant", "mixed") for a in ("off", "auto", "patched")),
    ),
    Leg("gate", ("UX-1858",), 15, ["sh", ARMS, "gate"], ("off", "on"), needs=_gate_mode),
    _arms("memgiant", 20, ("UX-1280",), ("off", "autocap")),  # last: it drives memory to 1.5x RAM by design
]
BY_NAME = {leg.name: leg for leg in LEGS}


def _now() -> str:
    return datetime.datetime.now(datetime.timezone.utc).isoformat(timespec="seconds")


def _sh(argv, **kw) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=kw.pop("timeout", 120), **kw)
    except (OSError, subprocess.TimeoutExpired) as exc:
        return subprocess.CompletedProcess(argv, 127, "", str(exc))


# --- the host line -----------------------------------------------------------------------------------------------


def _read(path) -> Optional[str]:
    try:
        return pathlib.Path(path).read_text().strip()
    except OSError:
        return None


def host() -> dict:
    lscpu = _sh(["lscpu"]).stdout
    fields = dict(line.split(":", 1) for line in lscpu.splitlines() if ":" in line)
    meminfo = dict(line.split(":", 1) for line in (_read("/proc/meminfo") or "").splitlines() if ":" in line)
    return {
        "model": fields.get("Model name", "").strip(),
        "cpus": os.cpu_count(),
        "usable_cpus": sorted(os.sched_getaffinity(0)),
        "threads_per_core": fields.get("Thread(s) per core", "").strip(),
        "cores_per_socket": fields.get("Core(s) per socket", "").strip(),
        "sockets": fields.get("Socket(s)", "").strip(),
        "smt_active": _read("/sys/devices/system/cpu/smt/active"),
        "mem_total_kb": int(meminfo.get("MemTotal", "0 kB").split()[0]),
        "kernel": os.uname().release,
        "os": (re.search(r'PRETTY_NAME="([^"]*)"', _read("/etc/os-release") or "") or [None, None])[1],
        "cgroup": _read("/proc/self/cgroup"),
        "cpuset": _read("/sys/fs/cgroup/cpuset.cpus.effective"),
        "cpu_max": _read("/sys/fs/cgroup/cpu.max"),
        "lscpu": lscpu,
        "free": _sh(["free", "-m"]).stdout,
    }


_HARDWARE = ("model", "cpus", "usable_cpus", "threads_per_core", "smt_active", "mem_total_kb", "cpuset", "cpu_max")


def _hardware(host_line: Optional[dict]) -> tuple:
    return tuple((host_line or {}).get(k) for k in _HARDWARE)


def head() -> dict:
    sha = _sh(["git", "rev-parse", "HEAD"], cwd=REPO).stdout.strip()
    dirty = _sh(["git", "status", "--porcelain", "--untracked-files=no"], cwd=REPO).stdout.strip()
    return {"sha": sha or None, "dirty": bool(dirty)}


# --- prerequisites, staging, doctor -------------------------------------------------------------------------------


def _check(cid, ok, detail, remedy) -> dict:
    return {"id": cid, "ok": bool(ok), "detail": detail, "remedy": None if ok else remedy}


def prerequisites() -> list:
    from tools.host_preflight import temp_dir

    apt = "sudo apt-get install -y bubblewrap lzip gcc make python3-venv time"
    out = [_check("python", sys.version_info >= (3, 9), sys.version.split()[0], "Python 3.9 or newer")]
    for tool in ("bwrap", "gcc", "make", "lzip"):
        path = shutil.which(tool)
        out.append(_check(tool, path, path or "not on PATH", apt))
    out.append(_check("time", os.access("/usr/bin/time", os.X_OK), "/usr/bin/time", apt))
    userns = _sh(["bwrap", "--unshare-net", "--unshare-pid", "--ro-bind", "/", "/", "--dev", "/dev", "/bin/true"])
    if shutil.which("bwrap"):  # without bwrap the probe has nothing to say past the line above
        remedy = "sudo sysctl -w kernel.apparmor_restrict_unprivileged_userns=0   # Ubuntu 24.04"
        out.append(_check("userns", userns.returncode == 0, userns.stderr.strip()[-200:] or "bwrap runs", remedy))
    temp = temp_dir(child_env()["TMPDIR"])  # the legs' helper is built in it and run from it
    out.append(_check("tmpdir", temp["status"] == "ok", temp["summary"], temp["remedy"]))
    if platform.machine() == "aarch64":  # nix_buildbox stages buildbox at `/`; x86_64's BuildStream wheel bundles it
        nix = pathlib.Path("/nix")
        out.append(
            _check(
                "nix",
                nix.is_dir() and os.access(nix, os.W_OK),
                "/nix writable",
                'sudo mkdir -p /nix && sudo chown "$(id -u):$(id -g)" /nix',
            )
        )
    venv = (
        "python3 -m venv ~/bga-venv && . ~/bga-venv/bin/activate && "
        "pip install 'BuildStream==2.8.2' 'buildstream-plugins==2.8.0' && pip install -e '.[nix]'"
    )
    bst = _sh(["bst", "--version"]).stdout.strip().splitlines()
    version = bst[-1] if bst else ""
    out.append(_check("buildstream", version.startswith("2.8"), version or "bst not on PATH", venv))
    from tools.nix_closure import zstd_backend  # the toolchain's closure is zstd

    out.append(_check("zstd", zstd_backend(), zstd_backend() or "no zstd reader", venv))
    bga = shutil.which("bga")
    out.append(_check("bga", bga, bga or "bga not on PATH", venv))
    return out


def advisories(info: dict) -> list:
    """What makes a reading weaker without making it wrong: recorded, never refused."""
    out = []
    if len(info["usable_cpus"]) != 16:
        out.append(f"{len(info['usable_cpus'])} usable CPUs, not 16: the reading is stated for this count")
    if info["smt_active"] == "1":
        out.append("SMT is on: threads are not cores, and the legs read nproc")
    free = shutil.disk_usage(REPO).free >> 30
    if free < 30:
        out.append(f"{free} GiB free under the clone: the legs' cache quota alone is 20 GiB")
    return out


def child_env(**extra) -> dict:
    """The environment of everything the reading starts: `TMPDIR` inside the clone, unless the caller chose one."""
    env = {**os.environ, **extra}
    if not env.get("TMPDIR"):
        SCRATCH.mkdir(parents=True, exist_ok=True)
        env["TMPDIR"] = str(SCRATCH)
    return env


def stage(log: pathlib.Path, staged: bool) -> dict:
    if staged and TOOLCHAIN.is_dir() and any(TOOLCHAIN.iterdir()):
        return {"ok": True, "detail": "staged by an earlier run of this reading"}
    with log.open("w") as handle:
        rc = subprocess.run(
            ["bash", "examples/stage_cpp_toolchain.sh"],
            cwd=REPO,
            env=child_env(),
            stdout=handle,
            stderr=subprocess.STDOUT,
        ).returncode
    last = (log.read_text(errors="replace").strip().splitlines() or [""])[-1][-300:]
    return {"ok": rc == 0, "detail": f"examples/stage_cpp_toolchain.sh exit {rc} ({log}): {last}"}


def doctor(own: pathlib.Path) -> dict:
    env = child_env(XDG_CACHE_HOME=str(own / "cache"), XDG_DATA_HOME=str(own / "data"))  # UX-2500
    run = _sh(
        ["bga", "doctor", "--jobserver", GIANT, "-f", "json", "--", "bst", "build", "all.bst"],
        cwd=REPO,
        timeout=600,
        env=env,
    )
    shutil.rmtree(own, ignore_errors=True)
    try:
        checks = json.loads(run.stdout)["checks"]
    except (ValueError, KeyError, TypeError):
        checks = []
    failed = [c for c in checks if c.get("status") == "fail"]
    return {"code": run.returncode, "failed": failed, "checks": checks, "stderr": run.stderr[-2000:]}


# --- one leg -------------------------------------------------------------------------------------------------------

_BUILD = re.compile(r"^(\S+) wall ([\d.]+)s .*?cpu (-?\d+)s mem (-?\d+)M giant-peak (\S+)")
_SUBPOOL = re.compile(
    r"^(ceiling|widen|adaptive)\s+(idle|busy)\s+peak\s+(\d+)\s+host cores ([\d.]+)\s+build cores "
    r"([\d.]+)\s+mem peak\s+(\d+) MiB\s+oom (\d+)\s+wall\s+([\d.]+)s"
)
_TOKENS = re.compile(r"^tokens (\S+) (\d+) ([\d.]+)us acquires (\d+)")


def _books(out: pathlib.Path, arm: str, repeat: int) -> Optional[dict]:
    """The ledger's `final` rows for one build: `balanced` and `unknown` are the books' verdict."""
    rows = []
    jsonl = out / f"{arm}-{repeat}.json.jobserver_ledger.jsonl"
    if jsonl.is_file():
        for line in jsonl.read_text(errors="replace").splitlines():
            if not line.strip():
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    else:
        try:
            rows = json.loads((out / f"{arm}-{repeat}.json").read_text()).get("jobserver_ledger") or []
        except (OSError, ValueError, AttributeError):
            return None
    finals = [
        {k: r.get(k) for k in ("source", "balanced", "unknown", "pool", "vault", "outstanding", "surplus")}
        for r in rows
        if isinstance(r, dict) and r.get("event") == "final"
    ]
    acquires = sum(1 for r in rows if isinstance(r, dict) and r.get("event") == "acquire")
    actions = collections.Counter(r["action"] for r in rows if isinstance(r, dict) and "action" in r)
    return {"final": finals, "acquires": acquires, "controller_actions": dict(actions), "rows": len(rows)}


def parse(leg: Leg, out: pathlib.Path, stdout: str) -> dict:
    builds, seen = [], {}
    lines = (out / "builds.txt").read_text().splitlines() if (out / "builds.txt").is_file() else []
    for line in lines:
        m = _BUILD.match(line)
        if not m:
            continue
        arm = m.group(1)
        seen[arm] = seen.get(arm, 0) + 1
        wall, cpu = float(m.group(2)), float(m.group(3))
        peak = m.group(5)
        builds.append(
            {
                "arm": arm,
                "repeat": seen[arm],
                "wall_s": wall,
                "cpu_s": cpu,
                "cores_busy": round(cpu / wall, 2) if wall else None,
                "mem_mb": int(m.group(4)),
                "peak": int(peak) if peak.isdigit() else None,
                "books": _books(out, arm, seen[arm]),
                "raw": line,
            }
        )
    for line in stdout.splitlines():
        m = _SUBPOOL.match(line.strip())
        if m:
            arm = f"{m.group(1)}-{m.group(2)}"
            seen[arm] = seen.get(arm, 0) + 1
            wall, cores = float(m.group(8)), float(m.group(4))
            builds.append(
                {
                    "arm": arm,
                    "repeat": seen[arm],
                    "wall_s": wall,
                    "cpu_s": round(cores * wall, 1),
                    "cores_busy": cores,
                    "build_cores": float(m.group(5)),
                    "mem_mb": int(m.group(6)),
                    "peak": int(m.group(3)),
                    "oom": int(m.group(7)),
                    "books": None,
                    "raw": line.strip(),
                }
            )
        m = _TOKENS.match(line.strip())
        if m:
            builds.append(
                {
                    "arm": m.group(1),
                    "repeat": int(m.group(2)),
                    "us_per_call": float(m.group(3)),
                    "acquires": int(m.group(4)),
                    "raw": line.strip(),
                }
            )
    notices = [line.strip() for line in stdout.splitlines() if "::notice" in line or "::error" in line]
    entry = {"builds": builds, "notices": notices}
    if leg.name == "patched" and lines:
        from tools import patched_arms

        entry["patched"] = patched_arms.read(out)  # UX-2215's slot seconds outside the sandbox, per build
    return entry


def run_leg(leg: Leg, out: pathlib.Path) -> tuple:
    """The real runner: `(exit code, stdout)`, every byte also in `out/leg.log`."""
    env = child_env(OUT=str(out), **leg.env)
    text = []
    with (out / "leg.log").open("w") as log:
        for _ in range(leg.repeats):
            proc = subprocess.Popen(
                leg.argv,
                cwd=REPO,
                env=env,
                stdout=subprocess.PIPE,
                stderr=subprocess.STDOUT,
                text=True,
                errors="replace",
            )
            for line in proc.stdout or ():
                sys.stdout.write(line)
                log.write(line)
                text.append(line)
            if proc.wait() != 0:
                return proc.returncode, "".join(text)
    return 0, "".join(text)


def fake_leg(leg: Leg, out: pathlib.Path) -> tuple:
    """`--dry-run`: the shape each real leg leaves behind, with no build."""
    text = []
    if leg.argv[:2] == ["sh", ARMS]:
        with (out / "builds.txt").open("w") as builds:
            for repeat in (1, 2, 3):
                for k, arm in enumerate(leg.arms):
                    wall = 100.0 + 10 * k + repeat
                    builds.write(
                        f"{arm} wall {wall}s head 1.0s tail 2.0s cpu {int(wall * 8)}s mem 900M giant-peak "
                        f"{8 + 8 * (k % 2)} pool auto idle 0.10 starved 0.00\n"
                    )
                    final = {
                        "event": "final",
                        "source": "controller",
                        "balanced": True,
                        "unknown": None,
                        "pool": 16,
                        "vault": 16,
                        "outstanding": 0,
                        "surplus": 0,
                    }
                    rows = [{"event": "acquire"}, {"event": "release"}, final]
                    (out / f"{arm}-{repeat}.json.jobserver_ledger.jsonl").write_text(
                        "".join(json.dumps(r) + "\n" for r in rows)
                    )
        for arm in leg.arms:
            text.append(f"::notice title={leg.name} {arm}::fake\n")
    elif leg.name == "subpool":
        for _ in range(leg.repeats):
            for arm in leg.arms:
                mode, load = arm.split("-")
                text.append(
                    f"{mode:9} {load}  peak 16  host cores 15.20  build cores 14.80  mem peak  1262 MiB  "
                    f"oom 0  wall  5.0s  jobs 16  vault 15/15\n"
                )
    elif leg.name == "tokencost":
        for repeat in (1, 2, 3):
            text += [f"tokens bare {repeat} 1700.0us acquires 0\n", f"tokens client {repeat} 3200.0us acquires 1000\n"]
    else:
        text.append(f"::notice title={leg.name}::fake\n")
    (out / "leg.log").write_text("".join(text))
    return 0, "".join(text)


# --- the run -------------------------------------------------------------------------------------------------------


def _write(path: pathlib.Path, reading: dict) -> None:
    reading["updated"] = _now()
    tmp = path.with_name(path.name + ".tmp")
    tmp.write_text(json.dumps(reading, indent=1, sort_keys=True) + "\n")
    os.replace(tmp, path)


def _tarball(state: pathlib.Path, dest: pathlib.Path) -> None:
    keep = re.compile(r"(\.log|\.txt|\.jsonl|^[a-z0-9]+-\d+\.json)$")
    with tarfile.open(dest, "w:gz") as tar:
        for path in sorted(state.rglob("*")):
            rel = path.relative_to(state)
            if (
                path.is_file()
                and keep.search(path.name)
                and not any(p.startswith(("run-", "xdg", "bga-own-cache")) for p in rel.parts)
            ):
                tar.add(path, arcname=str(pathlib.Path(state.name) / rel))


def plan(legs: list, reading: dict) -> int:
    todo = [leg for leg in legs if (reading["legs"].get(leg.name) or {}).get("status") not in DONE]
    total = sum(leg.minutes for leg in todo if not (leg.needs and leg.needs()))
    print(f"{len(todo)} of {len(legs)} legs to run, at most ~{total} min (16x A72 walls; a fast x86 host is quicker):")
    for leg in legs:
        why = leg.needs() if leg.needs else None
        state = (reading["legs"].get(leg.name) or {}).get("status")
        note = f"done ({state})" if state in DONE else f"skip: {why}" if why else f"~{leg.minutes} min"
        print(f"  {leg.name:10} {','.join(leg.rows):17} {note}")
    if any(leg.name == "memgiant" for leg in todo):
        print(
            "  memgiant drives memory to 1.5x RAM; the OOM killer may pick other processes. --skip memgiant to leave it."
        )
    return total


def _args(argv):
    parser = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    parser.add_argument("--out", default="reading.json", help="the JSON; its logs go to <out>.d and <out>.logs.tar.gz")
    parser.add_argument("--dry-run", action="store_true", help="run the fake leg runner: no checks, no builds")
    parser.add_argument("--plan", action="store_true", help="print the legs and the estimate, then exit")
    parser.add_argument("--only", nargs="+", choices=list(BY_NAME), help="run these legs alone")
    parser.add_argument("--skip", nargs="+", choices=list(BY_NAME), default=[], help="leave these legs out")
    parser.add_argument("--fresh", action="store_true", help="start over, keeping the old JSON as <out>.old")
    return parser.parse_args(argv)


def _open(out: pathlib.Path, state: pathlib.Path, fresh: bool, dry_run: bool, plan: bool = False) -> Optional[dict]:
    """The reading to continue, a new one, or None when the JSON on disk belongs to another head."""
    now = head()
    if out.is_file() and not fresh:
        reading = json.loads(out.read_text())
        was = reading.get("head", {}).get("sha")
        if reading.get("schema") != SCHEMA or was != now["sha"]:
            print(f"{out} was written on head {was}, this is {now['sha']}: --fresh starts over", file=sys.stderr)
            return None
        if reading.get("dry_run") != dry_run:  # a fake leg must never stand in for a measured one
            print(
                f"{out} is {'a dry run' if reading.get('dry_run') else 'measured'}: --fresh starts over",
                file=sys.stderr,
            )
            return None
        print(f"resuming {out}")
        return reading
    if out.is_file() and not plan:  # a preview moves nothing
        os.replace(out, out.with_name(out.name + ".old"))
        shutil.rmtree(state, ignore_errors=True)
    return {"schema": SCHEMA, "head": now, "started": _now(), "dry_run": dry_run, "legs": {}}


def _refusals(reading: dict, state: pathlib.Path) -> list:
    """Prerequisites, staging and the doctor, in that order; each runs only when everything before it passed."""
    reading["prerequisites"] = prerequisites()
    missing = [c for c in reading["prerequisites"] if not c["ok"]]
    if missing:
        return missing
    reading["staging"] = stage(state / "stage.log", (reading.get("staging") or {}).get("ok", False))
    if not reading["staging"]["ok"]:
        return [{"id": "staging", "detail": reading["staging"]["detail"], "remedy": "read the log"}]
    reading["doctor"] = doctor(state / "bga-own-cache")
    missing = [
        {"id": f"doctor {c.get('id')}", "detail": c.get("summary"), "remedy": c.get("remedy")}
        for c in reading["doctor"]["failed"]
    ]
    if reading["doctor"]["code"] and not missing:
        missing.append({"id": "doctor", "detail": reading["doctor"]["stderr"][-300:], "remedy": None})
    return missing


def _leg(leg: Leg, reading: dict, state: pathlib.Path, runner) -> None:
    entry = {"rows": list(leg.rows), "argv": leg.argv, "started": _now(), "load_before": list(os.getloadavg())}
    why = leg.needs() if leg.needs else None
    if why:
        reading["legs"][leg.name] = {**entry, "status": "skipped", "reason": why}
        return
    leg_dir = state / leg.name
    shutil.rmtree(leg_dir, ignore_errors=True)  # graviton_arms.sh appends to builds.txt: a rerun starts empty
    leg_dir.mkdir(parents=True)
    print(f"== {leg.name} ({', '.join(leg.rows)})", flush=True)
    t0 = time.monotonic()
    try:
        code, stdout = runner(leg, leg_dir)
    except Exception as exc:  # a broken leg is recorded; the next one still runs
        code, stdout = -1, f"{type(exc).__name__}: {exc}"
    finally:
        shutil.rmtree(SCRATCH, ignore_errors=True)
    parsed = parse(leg, leg_dir, stdout)
    refused = (parsed.get("patched") or {}).get("problems") and not reading.get("dry_run")  # retried, not DONE
    reading["legs"][leg.name] = {
        **entry,
        **parsed,
        "status": "ok" if code == 0 and not refused else "failed",
        "exit_code": code,
        "ended": _now(),
        "leg_wall_s": round(time.monotonic() - t0, 1),
        "tail": stdout[-3000:],
    }


def main(argv=None, runner=None) -> int:
    args = _args(argv)
    runner = runner or (fake_leg if args.dry_run else run_leg)
    out = pathlib.Path(args.out).resolve()
    state, logs = out.with_name(out.name + ".d"), out.with_name(out.name.removesuffix(".json") + ".logs.tar.gz")
    legs = [leg for leg in LEGS if (not args.only or leg.name in args.only) and leg.name not in args.skip]
    reading = _open(out, state, args.fresh, args.dry_run, args.plan)
    if reading is None:
        return 2
    state.mkdir(parents=True, exist_ok=True)
    now = host()
    if reading["legs"] and _hardware(reading.get("host")) != _hardware(now):  # finished legs keep the host they ran on
        print(f"{out} was measured on another CPU or memory set: --fresh starts over", file=sys.stderr)
        return 2
    reading["host"] = now
    reading["advisories"] = advisories(reading["host"])
    reading["estimate_min"] = plan(legs, reading)
    if args.plan:
        return 0
    missing = [] if args.dry_run else _refusals(reading, state)
    _write(out, reading)
    if missing:
        print("Not measuring - fix these first, then run the same command again:", file=sys.stderr)
        for check in missing:
            print(f"  {check['id']}: {check['detail']}", file=sys.stderr)
        for remedy in dict.fromkeys(c["remedy"] for c in missing if c["remedy"]):
            print(f"  -> {remedy}", file=sys.stderr)
        return 3
    for note in reading["advisories"]:
        print(f"note: {note}")
    for leg in legs:
        if (reading["legs"].get(leg.name) or {}).get("status") in DONE:
            continue
        reading["legs"][leg.name] = {"rows": list(leg.rows), "status": "interrupted"}
        _write(out, reading)
        _leg(leg, reading, state, runner)
        _write(out, reading)
        _tarball(state, logs)
    _tarball(state, logs)
    statuses = {name: leg["status"] for name, leg in reading["legs"].items()}
    print(f"\n{out}: " + ", ".join(f"{k} {v}" for k, v in statuses.items()))
    print(f"Send back {out.name} and {logs.name}.")
    return 1 if "failed" in statuses.values() else 0


if __name__ == "__main__":
    sys.exit(main())

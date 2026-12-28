"""UX-3182: what bst keeps of a failed element under `--jobserver-farm`, over farm.py's stand-in farm.

    PATH=$PATH:VENV/bin python3 docs/audits/data/round-297-recc/farm/faults.py OUT ARM...

Each build is printed with what bst said of each element and its state in `bst show` after it: `failed` is a failure in the
cache, `buildable` is built again next time.

arms: fault   the farm fails every action: a compile under bga's wrapper (auth), make -j1, `notparallel`, a link, recc by its
              full path (no wrapper), kind manual, `command-subdir`, a build root of its own; then the farm up
      shared  two elements on one build root at once: the farm fails shA's compile, shB has a syntax error of its own
      own     elements at fault themselves, the farm up: a syntax error, no such directory, a compile with no recc, no source
      cached  the same elements without the flag, then with it: a failure that is in the cache is read
      tolerant  an element whose plugin runs `exit 1` and goes on, without the flag and with it
      noflag  `own` with no --jobserver-farm: whole elements, on a farm that works
      TERM    the farm's casd is sent TERM in the middle of a compile
      KILL    its casd and what runs under it are KILLed there
"""

import glob
import os
import shutil
import signal
import subprocess
import sys
import time

sys.path.insert(0, os.path.abspath(__file__).rsplit("/docs/", 1)[0] + "/examples/19-recc-cache-only")
import farm as F

PROBE = """from buildstream import Element


class Probe(Element):
    BST_MIN_VERSION = "2.0"

    def configure(self, node):
        pass

    def preflight(self):
        pass

    def get_unique_key(self):
        return 1

    def configure_sandbox(self, sandbox):
        sandbox.set_environment(self.get_environment())

    def stage(self, sandbox):
        self.stage_dependency_artifacts(sandbox)

    def assemble(self, sandbox):
        self.info(f"the command ended with {sandbox.run(['sh', '-c', 'exit 1'])}")
        sandbox.get_virtual_directory().open_directory("out", create=True)
        return "/out"


def setup():
    return Probe
"""
LEND = ["--bst-patch", "jobserver", "--jobserver-farm", "8"]
HEAD = """kind: {kind}
depends:
- filename: toolchain.bst
  type: build
  config:
    digest-environment: RECC_REMOTE_PLATFORM_chrootRootDigest
- filename: recc.bst
  type: build
sandbox:
  remote-apis-socket: {{path: /tmp/reapi.sock, action-cache-enable-update: true}}
environment: {{RECC_SERVER: 'unix:/tmp/reapi.sock', RECC_PROJECT_ROOT: '%{{build-root}}'}}
variables: {{{variables}}}
config:
{first}  strip-commands: []
  build-commands:
"""
GOOD, BAD = "echo 'int f_{0}(void){{return 1;}}' > a.c", "echo 'int broken(' > a.c"
CC = "recc gcc -c a.c -o a.o"
MAKE = "printf 'a.o: a.c\\n\\t$(CC) -c a.c -o a.o\\n' > Makefile\nmake {} CC='recc gcc' a.o"
FAULTS = {
    "auth": [GOOD, CC],
    "makej1": [GOOD, MAKE.format("-j1")],
    "notparallel": [GOOD, MAKE.format("-j%{{max-jobs}}")],
    "link": [GOOD, "gcc -c a.c -o a.o\nRECC_LINK=1 recc gcc -shared -o a.so a.o"],
    "fullpath": [GOOD, "/usr/bin/" + CC],
    "manual": [GOOD, CC],
    "subdir": [GOOD, CC],
    "ownroot": [GOOD, CC],
}
OWN = {
    "syntax": [BAD, CC],
    "nodir": [GOOD, "recc gcc -c a.c -o nodir/a.o"],
    "norecc": [GOOD, "gcc -c a.c -o nodir/a.o"],
    "nosource": [GOOD, "recc gcc -c missing.c -o a.o"],
    "plainfile": [GOOD + "; echo x > plain", "recc gcc -c a.c -o plain/a.o"],
}
SHARED = {
    "shA": [GOOD, "cmake -E sleep 2", CC],
    "shB": [BAD, "cmake -E sleep 6", "gcc -c a.c"],
}
VARIABLES = {"notparallel": "notparallel: True", "subdir": "command-subdir: sub", "ownroot": "build-root: /own"}
VARIABLES |= dict.fromkeys(SHARED, "build-root: /src")


def project(out, commands):
    where = f"{out}/project"
    os.makedirs(f"{where}/elements")
    subprocess.run(["cp", "-al", f"{F.X}/files", f"{F.X}/project.conf", where], check=True)
    for name in ("toolchain", "recc"):
        shutil.copy(f"{F.X}/elements/{name}.bst", f"{where}/elements")
    for name, lines in commands.items():
        kind = "manual" if name == "manual" else "cmake"
        first = "" if kind == "manual" else "  configure-commands: []\n"
        text = HEAD.format(kind=kind, first=first, variables=VARIABLES.get(name, ""))
        for line in lines:
            text += "  - |\n" + "".join(f"    {part}\n" for part in line.format(name).split("\n"))
        text += "  install-commands:\n  - cmake -E make_directory %{install-root}/x\n"
        with open(f"{where}/elements/{name}.bst", "w") as handle:
            handle.write(text)
    with open(f"{where}/elements/all.bst", "w") as handle:
        handle.write("kind: stack\ndepends:\n" + "".join(f"- {name}.bst\n" for name in commands))
    return where


def tolerant(where):
    """Its own plugin: it stages as `kind: manual` and reads its command's exit code itself."""
    os.makedirs(f"{where}/plugins")
    for path, text in ((f"{where}/plugins/probe.py", PROBE), (f"{where}/plugins/__init__.py", "")):
        with open(path, "w") as handle:
            handle.write(text)
    with open(f"{where}/project.conf") as handle:
        text = handle.read()
    os.unlink(f"{where}/project.conf")  # a link to the example's
    with open(f"{where}/project.conf", "w") as handle:
        handle.write(text + "- origin: local\n  path: plugins\n  elements:\n  - probe\n")
    text = HEAD.format(kind="probe", first="", variables="").split("config:\n  strip")[0]
    text = text.replace("  config:\n    digest-environment: RECC_REMOTE_PLATFORM_chrootRootDigest\n", "")
    with open(f"{where}/elements/probe.bst", "w") as handle:
        handle.write(text)


def build(out, where, commands, flags, during=None, name="run"):
    conf = F.BUILD + F.FARM.format(port=F.FARMS[-1].port, execution=F.EXECUTION.format(port=F.FARMS[-1].port))
    d = F.capture(out, name, where, conf, "all.bst", flags, during)
    log = max(glob.glob(f"{d}/build-*.log"), key=os.path.getmtime)
    env = {**os.environ, "XDG_CONFIG_HOME": f"{d}/xdg", "XDG_CACHE_HOME": f"{d}/cache", "XDG_DATA_HOME": f"{d}/data"}
    names = [f"{name}.bst" for name in commands]
    show = ["bst", "--no-interactive", "-o", "recc", "on", "show", "--deps", "none", "-f", "%{name} %{state}", *names]
    lines = subprocess.run(show, cwd=where, env=env, capture_output=True, text=True).stdout.splitlines()
    state = dict(line.split() for line in lines if line.split()[:1] and line.split()[0] in names)
    with open(log, errors="replace") as handle:
        text = handle.read().splitlines()
    for name in names:
        said = [
            line
            for line in text
            if name in line and ("FAILURE" in line or "SUCCESS" in line or "the command ended" in line)
        ]
        last = [
            line.split("SUCCESS")[-1].split("FAILURE")[-1].strip()
            for line in said
            if "Command failed" in line or "the command ended" in line
        ]
        built = "FAILURE" if any("FAILURE" in line for line in said) else "SUCCESS" if said else "not run"
        print(f"  {name:16} {built:8} then {state.get(name)}", *last[-1:], sep="  ", flush=True)


def ender(sig):
    def act(process, _watch):
        F.until(lambda: F.FARMS[-1].actions() > 0 or process.poll() is not None)
        time.sleep(1)
        pid = F.FARMS[-1].process.pid
        if sig == signal.SIGKILL:
            subprocess.run(["pkill", "-KILL", "-P", str(pid)])
        F.FARMS[-1].process.send_signal(sig)
        return f"{F.FARMS[-1].actions()} action(s) had begun"

    return act


def main():
    out = os.path.abspath(sys.argv[1])
    [box] = glob.glob(
        os.path.dirname(shutil.which("bst")) + "/../lib/python3*/site-packages/buildstream/subprojects/buildbox"
    )
    os.environ["PATH"] += f":{os.path.realpath(box)}"
    for arm in sys.argv[2:]:
        here = f"{out}/{arm}"
        os.makedirs(here)
        commands = {
            "fault": FAULTS,
            "shared": SHARED,
            "own": OWN,
            "noflag": OWN,
            "cached": OWN,
            "tolerant": {"probe": []},
        }.get(arm, {"auth": FAULTS["auth"]})
        where = project(here, commands)
        if arm == "tolerant":
            tolerant(where)
        fails, ends = arm in ("fault", "shared"), arm in ("TERM", "KILL")
        F.FARMS.append(F.Farm(here, os.path.realpath(box), 0 if fails else None, "30" if ends else "0"))
        flags = LEND[:2] if arm in ("noflag", "cached", "tolerant") else LEND
        try:
            print(f"== {arm}", flush=True)
            build(here, where, commands, flags, ender(getattr(signal, f"SIG{arm}")) if ends else None)
            if arm in ("cached", "tolerant"):
                print("== then, the flag given", flush=True)
                build(here, where, commands, LEND, name="run" if arm == "cached" else "other")
            if arm == "fault":
                F.FARMS[-1].fail_after(None)
                print("== then, the farm up", flush=True)
                build(here, where, commands, flags)
        finally:
            F.FARMS[-1].stop()
            for name in ("farm/store", "run/cache", "other/cache"):
                shutil.rmtree(f"{here}/{name}", ignore_errors=True)


if __name__ == "__main__":
    main()

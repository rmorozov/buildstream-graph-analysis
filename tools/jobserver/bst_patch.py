"""UX-2212: run pip BuildStream through bga's runtime patch, refusing any BuildStream whose hooked code moved.

bga side (Python 3.11+): `launch(cmd, env)` resolves `bst` to its pip console script and returns
`[python, this file, *argv]`; `preflight` runs it once with BGA_BST_PATCH=check before the pool opens.
bst side (bst's own interpreter, stdlib only, 3.10+): `main` hashes the source of the 29 objects the patch reads
or replaces against the table read from pip 2.8.0, 2.8.1 and 2.8.2, loads `bst_scheduler.py` beside it,
installs it, and calls `buildstream._frontend:cli`. One moved source exits 2 before any setattr.
BGA_BST_PATCH=digests prints the table's rows for the installed BuildStream, for the release-watch run.
UX-3182: with BGA_BST_PATCH_FARM set, `bst_farm.py` and its own table too, in every mode; without it neither is read.

The module body is imports and definitions: the forkserver re-runs this file as `__mp_main__`.
"""

import contextlib
import ctypes
import hashlib
import importlib
import importlib.machinery
import importlib.util
import inspect
import json
import os
import re
import shlex
import shutil
import signal
import stat
import subprocess
import sys

CHECK_SECONDS = 30
PR_SET_PDEATHSIG, PR_GET_PDEATHSIG = 1, 2
DEATH_ENV = "BGA_BST_PATCH_DEATH"  # `preflight` started this check with a death signal, as the keeper starts bst
HOOKS = "BuildQueue builders past the first"
SCHEDULER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bst_scheduler.py")
FARM = os.path.join(os.path.dirname(os.path.abspath(__file__)), "bst_farm.py")
FARM_ENV = "BGA_BST_PATCH_FARM"  # the lender's FIFO, or `check` in the check run: `--jobserver-farm` alone sets it
#: label -> buildstream submodule:qualname, the 29 objects the Decision hashes.
OBJECTS = {
    "Resources.reserve": "_scheduler.resources:Resources.reserve",
    "Resources.release": "_scheduler.resources:Resources.release",
    "Queue.__init__": "_scheduler.queues.queue:Queue.__init__",
    "Queue.harvest_jobs": "_scheduler.queues.queue:Queue.harvest_jobs",
    "Queue._job_done": "_scheduler.queues.queue:Queue._job_done",
    "BuildQueue": "_scheduler.queues.buildqueue:BuildQueue",
    "Scheduler.__init__": "_scheduler.scheduler:Scheduler.__init__",
    "Scheduler.run": "_scheduler.scheduler:Scheduler.run",
    "Scheduler._sched": "_scheduler.scheduler:Scheduler._sched",
    "Scheduler._sched_queue_jobs": "_scheduler.scheduler:Scheduler._sched_queue_jobs",
    "Scheduler.job_completed": "_scheduler.scheduler:Scheduler.job_completed",
    "Scheduler._connect_signals": "_scheduler.scheduler:Scheduler._connect_signals",
    "Scheduler.terminate": "_scheduler.scheduler:Scheduler.terminate",
    "Scheduler._terminate_jobs_real": "_scheduler.scheduler:Scheduler._terminate_jobs_real",
    "Scheduler._handle_exception": "_scheduler.scheduler:Scheduler._handle_exception",
    "Scheduler._interrupt_event": "_scheduler.scheduler:Scheduler._interrupt_event",
    "Job.start": "_scheduler.jobs.job:Job.start",
    "Job.terminate": "_scheduler.jobs.job:Job.terminate",
    "Job.child_action": "_scheduler.jobs.job:Job.child_action",
    "Job._parent_child_completed": "_scheduler.jobs.job:Job._parent_child_completed",
    "ElementJob.parent_complete": "_scheduler.jobs.elementjob:ElementJob.parent_complete",
    "_signals.terminator": "_signals:terminator",
    "_signals.terminator_handler": "_signals:terminator_handler",
    "_signals.suspendable": "_signals:suspendable",
    "_signals.suspend_handler": "_signals:suspend_handler",
    "SandboxBuildBoxRun._run_buildbox": "sandbox._sandboxbuildboxrun:SandboxBuildBoxRun._run_buildbox",
    "utils._kill_process_tree": "utils:_kill_process_tree",
    "App._interrupt_handler": "_frontend.app:App._interrupt_handler",
    "App._global_exception_handler": "_frontend.app:App._global_exception_handler",
}
#: label -> sha256 of inspect.getsource: one digest read on pip 2.8.0 (3.10), 2.8.1 (3.12), 2.8.2 (3.10 to 3.13).
DIGESTS = {
    "Resources.reserve": ("e60b822e34b24e5768ca9f2587ab5b93639cbef9f359d847c0f393b2fb1799c6",),
    "Resources.release": ("618bd60f7ada087dd734c1ddd2bf32e9cbedac9c5ae82ec4d3768a4dbc8db35d",),
    "Queue.__init__": ("da4b97b23b38e18d74e667c48477bbb0428ad98c8ff6fa59657a12d0e1642d93",),
    "Queue.harvest_jobs": ("31ae80d1960328bf3052f827b9d04f58d8e2a55ff3fbb52f99678ea1eb7c670d",),
    "Queue._job_done": ("10ae2212d159ab921031719a12abd95c987a910a744a03fce5d33f1f7ed7930e",),
    "BuildQueue": ("996b1a8c9445e02b4fbc0e5e7a7a9c11955e892f9e40b8ff7ca26dce2b83d3d0",),
    "Scheduler.__init__": ("34c4c10b59cfb9b1b4b283259eb106165acd532c71f1c671080e310bf333e97d",),
    "Scheduler.run": ("6cb72260bce757256e8337bc5a1d7f5d248da8fea2eb490a8d0b5ed9b51b7fb5",),
    "Scheduler._sched": ("f34a92f26d5b916272de047166eb36bb7e827dcc622268fa9307fa6377398e73",),
    "Scheduler._sched_queue_jobs": ("05e452551dc80359de8b45171d3aebdc40abff7c1ae08a53ff2e4ab9f94a4d65",),
    "Scheduler.job_completed": ("fa92e29f833d4a357066706d43aff535cbd4ee636d4b1ffc54233324f26eb648",),
    "Scheduler._connect_signals": ("b10678cc53a31d8d0f4b9b7bbbd87d493e5d6b1c3d6061590d292cdffecf515c",),
    "Scheduler.terminate": ("56f76cc4b55e4aaadc90a3aa071c96b4aa46840f757b5b8103edcbb26481e1dc",),
    "Scheduler._terminate_jobs_real": ("3fcf69cb4e1445ac36915d61b2b678a481dc875f8cd29e94d1ce9d421e601be5",),
    "Scheduler._handle_exception": ("abe889ed5b741cf40f693d130d95acbeb8001f2c01475c85e5a78ec483d963f3",),
    "Scheduler._interrupt_event": ("010937d29587dcb6273109ef1404054f5fa93f3a4a6dd1084a9bbc49dac68d12",),
    "Job.start": ("42ad19985b6eabb680c1781e46656c1fa42a3411326b0cc3961fbeb582648909",),
    "Job.terminate": ("e791e3e1405bed0724c3e3256aeea3c6feeba2e847be0304c326c68b0e03981d",),
    "Job.child_action": ("9ca750c8b4e97725b1cb635c5be59255794fdac6890bb99ec9f7ae82367f5088",),
    "Job._parent_child_completed": ("eccd45701f2569cf305c94886147e5a1c002842bf0ffefadc6c55355556e48ab",),
    "ElementJob.parent_complete": ("be44e13f451c04170a25eac715449d39388634be0021cd4d527719edd018c7bc",),
    "_signals.terminator": ("0422833ee1127daed6b38ef8421c6bb23a1ffb203787ff8b4c4fd49890c4613d",),
    "_signals.terminator_handler": ("45dae12951905ff47f3483dc55a28c7576d1005c2f7e94abebf4c4a2e1aa302d",),
    "_signals.suspendable": ("22a59f225f29788f96597a9d768969448edafe66e37546ba5921f96a83a11d34",),
    "_signals.suspend_handler": ("a9a0808dda1eb958bf15594d3aedc080327e4ccea63b8ac9cc3ee66bab2a5012",),
    "SandboxBuildBoxRun._run_buildbox": ("7c3aecf4e23c49a5ad2be4e2d92be96fcf3e71503112a0dcfbbc1e9e14542e81",),
    "utils._kill_process_tree": ("6238fac83684f6be4e3bea77e3136a0de97d8af09ff1b7ec0176ab290152b54d",),
    "App._interrupt_handler": ("cc51b3c730d7a62174ac35db021431174ecd6940942b7b4fac49537e7f16891d",),
    "App._global_exception_handler": ("798b98af7c00e5c4ac61c395f155f0d037e6b239d359209dbe8801fb149d1340",),
}
_PYTHON = re.compile(r"python(\d+(\.\d+)?)?")
SHIM = b".bst_run_wrapped import shim_main"  # in the `bst` a capture puts before a script's own
_CLI_IMPORT = re.compile(r"^\s*from buildstream\._frontend import cli\s*$", re.M)
_CHECKED = re.compile(r"^bga: bst-patch: check passed on BuildStream (\S+); ", re.M)


class Refused(Exception):
    """A refusal; the message is the one line bga prints."""


def _head(path):
    """`(first 4 KiB, None)` of a readable regular file, else `(None, why)`; a FIFO is never opened."""
    try:
        if not stat.S_ISREG(os.stat(path).st_mode):
            return None, "not a regular file"
        with open(path, "rb") as handle:
            return handle.read(4096), None
    except FileNotFoundError:
        return None, "not found"
    except OSError as error:
        return None, f"cannot be read: {error.strerror}"


def _program(words):
    """The program a #! line runs: `env`'s first argument that is no option or NAME=VALUE, else the first word."""
    if os.path.basename(words[0]) != "env":
        return words[0]
    skip = False
    for word in words[1:]:
        if skip:
            skip = False
        elif word in ("-u", "-C", "-P", "--unset", "--chdir"):
            skip = True
        elif not word.startswith("-") and "=" not in word:
            return word
    return "env"


def _kind(head):
    """What a file is, from its first bytes: "a shell script (#!/bin/sh)", "a bash script", "an ELF binary"."""
    if head.startswith(b"\x7fELF"):
        return "an ELF binary"
    first = head.split(b"\n", 1)[0]
    if not first.startswith(b"#!"):
        return "a binary or a file with no #! line"
    if first.endswith(b"\r"):
        return "a script whose #! line ends in CRLF, which the kernel cannot run"
    words = first[2:].decode("utf-8", "replace").split()
    if not words:
        return "a file with an empty #! line"
    name = os.path.basename(_program(words))
    if name == "env":
        return "a script whose #! line is env with no program"
    return f"a shell script (#!{' '.join(words)})" if name == "sh" else f"a {name} script"


def _pip_script_python(path, search):
    """The interpreter of the pip console script at `path`, or the reason it is not one."""
    raw, why = _head(path)
    if raw is None:
        return None, why
    head = raw.decode("utf-8", "replace")
    kind = _kind(raw)
    lines = head.splitlines()
    if not lines or not lines[0].startswith("#!") or raw.split(b"\n", 1)[0].endswith(b"\r"):
        return None, kind
    shebang = lines[0][2:].split()
    name = os.path.basename(shebang[0]) if shebang else ""
    if len(shebang) == 1 and _PYTHON.fullmatch(name):
        python = shebang[0]
    elif len(shebang) == 2 and name == "env" and _PYTHON.fullmatch(shebang[1]):
        python = shutil.which(shebang[1], path=search)
    elif len(shebang) == 1 and name == "sh":
        try:
            words = shlex.split(lines[1]) if len(lines) > 1 else []
        except ValueError:
            return None, "line 2 does not parse"
        python = words[1] if len(words) == 4 and words[0] == "exec" and words[2:] == ["$0", "$@"] else None
        if python is None:
            return None, f"{kind}, not pip's exec trampoline"
    else:
        takes = shebang and _PYTHON.fullmatch(os.path.basename(_program(shebang)))
        return None, f"{kind} whose #! line takes arguments" if takes else kind
    if not python or not os.path.isabs(python) or not os.access(python, os.X_OK):
        return None, "its interpreter is not an executable path"
    if not _CLI_IMPORT.search(head):
        return None, "no `from buildstream._frontend import cli`"
    return python, None


def _resolve(cmd0, env, cwd):
    """`(found, realpath, search)` for `cmd0` as stock bst's exec reads it: against `cwd`, then each PATH entry."""
    env = os.environ if env is None else env
    base = cwd or os.getcwd()
    search = os.pathsep.join(os.path.join(base, entry or ".") for entry in env.get("PATH", "").split(os.pathsep))
    found = shutil.which(os.path.join(base, cmd0) if os.sep in cmd0 else cmd0, path=search)
    return found, os.path.realpath(found) if found else cmd0, search


def describe(cmd0, env=None, cwd=None):
    """What `cmd0` is, resolved as `launch` does: "`x` was not found", "P is not a regular file", "P is a bash script"."""
    found, path, _ = _resolve(cmd0, env, cwd)
    if not found:
        candidate = os.path.join(cwd or os.getcwd(), cmd0)
        if os.sep not in cmd0 or not os.path.lexists(candidate):
            return f"`{cmd0}` was not found" + ("" if os.sep in cmd0 else " on PATH")
        if os.path.islink(candidate) and not os.path.exists(candidate):
            return f"{candidate} is a dangling symlink"
        if not os.path.isfile(candidate):
            return f"{candidate} is not a regular file"
        return f"{candidate} is not executable"
    raw, why = _head(path)
    if raw is None:
        return f"{path}: {why}"
    return f"{path} is {_kind(raw)}"


def launch(cmd, env=None, cwd=None):
    """The argv that runs `cmd` (a `bst ...` command) through this patch; `Refused` for any other `bst`.

    `cwd`: where stock bst would run, which a relative `cmd[0]` or PATH entry is read against.
    """
    found, path, search = _resolve(cmd[0], env, cwd)
    python, why = (None, "not found on PATH") if not found else _pip_script_python(path, search)
    if python is None and found and SHIM in (_head(path)[0] or b""):
        each = filter(None, (shutil.which("bst", path=entry) for entry in search.split(os.pathsep)))
        real = next((shlex.quote(bst) for bst in each if _pip_script_python(bst, search)[0]), "the venv's bin/bst")
        raise Refused(
            "bga: --bst-patch: this capture runs inside another, whose own `bst` comes first on PATH; name the real one, "
            f"{real}, after -- (the capture around it then records no build), or run this capture on its own"
        )
    if python is None:
        raise Refused(
            f"bga: --bst-patch: {path} is not BuildStream's pip console script: {why}; name the venv's bin/bst after --"
        )
    return [python, os.path.abspath(__file__), *cmd[1:]]


def preflight(cmd, env, cwd, farm=False):
    """`(launch(cmd, env, cwd), version)` after one check-mode run; `Refused` carries the line the check printed.
    `farm`: the farm's own objects are checked too.

    `version` is the BuildStream the check line names, `"unknown"` when a passing check printed no such line.
    """
    argv = launch(cmd, env, cwd)
    prctl = ctypes.CDLL(None).prctl  # resolved before the fork: the child only calls it
    env = {name: value for name, value in env.items() if name != FARM_ENV} | ({FARM_ENV: "check"} if farm else {})
    try:
        done = subprocess.run(
            argv[:2],
            cwd=cwd,
            env={**env, "BGA_BST_PATCH": "check", DEATH_ENV: "1"},
            preexec_fn=lambda: prctl(PR_SET_PDEATHSIG, signal.SIGKILL, 0, 0, 0),
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=CHECK_SECONDS,
        )
    except subprocess.TimeoutExpired:
        raise Refused(f"bga: --bst-patch: the check run did not finish in {CHECK_SECONDS} s") from None
    except (OSError, subprocess.SubprocessError) as error:  # the latter: an INT raised in the child before its exec
        raise Refused(f"bga: --bst-patch: the check run did not start: {error}") from error
    if done.returncode != 0:
        last = next((x for x in reversed(done.stderr.splitlines()) if x.strip()), f"exited {done.returncode}")
        raise Refused(last if done.returncode == 2 else f"bga: --bst-patch: the check run failed: {last}")
    checked = _CHECKED.search(done.stderr)
    return argv, checked.group(1) if checked else "unknown"


def _refuse(why):
    print(f"bga: bst-patch: refused: {why}", file=sys.stderr)
    return 2


def _death_signal():
    """This process's own PR_GET_PDEATHSIG; 0 once an exec that changed credentials, or a fork, has cleared it."""
    value = ctypes.c_int(0)
    ctypes.CDLL(None).prctl(PR_GET_PDEATHSIG, ctypes.byref(value), 0, 0, 0)
    return value.value


def _digest(where):
    module, _, qualname = where.partition(":")
    obj = importlib.import_module(f"buildstream.{module}")
    for part in qualname.split("."):
        obj = getattr(obj, part)
    return hashlib.sha256(inspect.getsource(obj).encode()).hexdigest()


def _row(where):
    try:
        return _digest(where)
    except (ImportError, AttributeError, OSError, TypeError) as error:
        return f"unreadable ({type(error).__name__})"


def moved(objects=None, digests=None):
    """`(label, how)` of the first hooked object whose source is not in the table, else None."""
    digests = DIGESTS if digests is None else digests
    for label, where in (OBJECTS if objects is None else objects).items():
        try:
            digest = _digest(where)
        except (ImportError, AttributeError, OSError, TypeError) as error:
            return label, f"unreadable ({type(error).__name__})"
        if digest not in digests.get(label, ()):
            return label, "moved"
    return None


def _load_scheduler(name="bga_bst_scheduler", path=None):
    loader = importlib.machinery.SourceFileLoader(name, path or SCHEDULER)
    spec = importlib.util.spec_from_loader(loader.name, loader)
    if spec is None:
        raise ImportError(f"cannot load {path or SCHEDULER}")
    module = importlib.util.module_from_spec(spec)
    sys.modules[loader.name] = module
    loader.exec_module(module)
    return module


def _open_vault(path):
    fd = os.open(path, os.O_RDWR | os.O_NONBLOCK | os.O_CLOEXEC)
    if not stat.S_ISFIFO(os.fstat(fd).st_mode):
        os.close(fd)
        raise OSError(f"{path} is not a FIFO")
    return fd


def tickets_fd(env=None):
    """UX-2221: the withdraw-ticket FIFO `BGA_BST_PATCH_TICKETS` names, popped; None unset, or unopened with one line."""
    path = (os.environ if env is None else env).pop("BGA_BST_PATCH_TICKETS", "")
    if not path:
        return None
    try:
        return _open_vault(path)
    except OSError as error:
        print(f"bga: bst-patch: no withdraw tickets ({error}); a withdraw waits for the vault", file=sys.stderr)
        return None


def builds_floor(env=None):
    """UX-2670: the builds `BGA_BST_PATCH_FLOOR` guarantees, popped; None unset or not a positive number."""
    value = (os.environ if env is None else env).pop("BGA_BST_PATCH_FLOOR", "")
    return int(value) if value.isascii() and value.isdigit() and int(value) > 0 else None


def scarce_fd(env=None):
    """UX-2670: the file `BGA_BST_PATCH_SCARCE` names, popped; None unset, -1 unopened (it then reads as scarce)."""
    path = (os.environ if env is None else env).pop("BGA_BST_PATCH_SCARCE", "")
    try:
        return os.open(path, os.O_RDONLY | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK) if path else None
    except OSError as error:
        print(f"bga: bst-patch: memory reads as scarce ({error}); every token starts a build", file=sys.stderr)
        return -1


def waits_fd(env=None):
    """UX-2760: `<gate>.waits`, `0`: the byte that tells a relay a build waits; None with no gate named, or unopened."""
    gate = (os.environ if env is None else env).get("BST_TRACE_JOBSERVER_GATE", "")
    try:
        flags = os.O_RDWR | os.O_CREAT | os.O_CLOEXEC | os.O_NOFOLLOW | os.O_NONBLOCK
        fd = os.open(gate + ".waits", flags, 0o644) if gate else None
        if fd is None:
            return None
        try:
            os.pwrite(fd, b"0", 0)  # a FIFO is refused here (ESPIPE)
        except OSError:
            os.close(fd)
            raise
        return fd
    except OSError as error:
        print(f"bga: bst-patch: the relays are not told of a waiting build ({error})", file=sys.stderr)
        return None


def clean_fd(env=None):
    """UX-2220: the keeper's C fd that `BGA_KEEPER_CLEAN` (`fd:dev:ino`) names, popped, non-inheritable, armed `A`."""
    value = (os.environ if env is None else env).pop("BGA_KEEPER_CLEAN", "")
    try:
        fd, dev, ino = (int(part) for part in value.split(":"))
        info = os.fstat(fd)
        if (info.st_dev, info.st_ino) != (dev, ino):
            return None
        os.set_inheritable(fd, False)
        os.write(fd, b"A")  # UX-2236: armed; the keeper reads a reap with no byte as never armed
        return fd
    except (ValueError, OSError):
        return None


def run_cli(cli, scheduler, clean):
    """`cli()`'s exit re-raised; first one `C` on `clean` when bst holds no token (`idle()`) and ended no job."""
    try:
        done = SystemExit(cli())
    except SystemExit as exited:
        done = exited
    if clean is not None and scheduler.idle() and not scheduler.ended:
        with contextlib.suppress(OSError):  # EPIPE: the keeper is gone; EBADF: a launcher closed it
            os.write(clean, b"C")
    raise done


def _unfit(mode):
    """Why this process may not go on in `mode`, or None."""
    if mode not in ("jobserver", "check", "digests"):
        return "BGA_BST_PATCH is unset; start this through `bga capture run --bst-patch jobserver`"
    if mode == "check" and DEATH_ENV in os.environ and not _death_signal():  # UX-2233
        return (
            f"the keeper's death signal did not reach {sys.executable} (setuid, setgid, file capabilities, or a wrapper "
            "that forks), so bst would outlive a killed keeper"
        )
    return None


def _leave_own_path():
    here = os.path.dirname(os.path.realpath(__file__))
    if sys.path and os.path.realpath(sys.path[0] or os.getcwd()) == here:
        del sys.path[0]


def main(argv):
    """Check, patch, then run bst's own CLI with `argv`; the exit code on any refusal."""
    clean = clean_fd()
    tickets = tickets_fd()
    builds = (builds_floor(), scarce_fd(), waits_fd())
    farm = os.environ.pop(FARM_ENV, "")
    mode = os.environ.get("BGA_BST_PATCH")
    if unfit := _unfit(mode):
        return _refuse(unfit)
    _leave_own_path()
    try:
        buildstream = importlib.import_module("buildstream")
    except ImportError as error:
        return _refuse(f"this interpreter cannot import buildstream ({error})")
    version = getattr(buildstream, "__version__", "unknown")
    try:
        route = _load_scheduler("bga_bst_farm", FARM) if farm else None
    except Exception as error:
        return _refuse(f"the farm patch did not load: {type(error).__name__}: {error}")
    objects = {**OBJECTS, **(route.OBJECTS if route else {})}
    if mode == "digests":
        print(json.dumps({label: _row(where) for label, where in objects.items()}, indent=1))
        return 0
    hit = moved() or (route and moved(route.OBJECTS, route.DIGESTS))
    if hit:
        return _refuse(f"{hit[0]} {hit[1]} on BuildStream {version}; nothing patched")
    matched = f"{len(objects)} hooked sources matched"
    try:
        scheduler = _load_scheduler()
        if mode == "check":
            scheduler.selftest()
            print(f"bga: bst-patch: check passed on BuildStream {version}; {matched}", file=sys.stderr)
            return 0
        vault = os.environ.get("BST_TRACE_JOBSERVER", "")
        scheduler.install(
            _open_vault(vault),
            os.environ.get("BGA_BST_PATCH_LEDGER"),
            os.environ.get("BST_TRACE_JOBSERVER_AUDITED") == "1",
            tickets,
            builds,
        )
        if route is not None:
            route.install(farm, vault, os.environ.get("BGA_BST_PATCH_LEDGER"))
    except Exception as error:  # any failure to load or install is a refusal, never a stock run
        return _refuse(f"the scheduler patch did not load: {type(error).__name__}: {error}")
    print(
        f"bga: bst-patch: jobserver live on BuildStream {version}; {HOOKS} take a token from {vault}; {matched}",
        file=sys.stderr,
    )
    cli = importlib.import_module("buildstream._frontend").cli
    sys.argv = ["bst", *argv]
    run_cli(cli, scheduler, clean)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

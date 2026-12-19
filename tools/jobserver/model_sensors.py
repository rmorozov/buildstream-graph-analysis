"""The controller's sensors swapped for a meter's files, under a live manifest only (UX-2273).

The seam is `bind_cpu_sampler` and `psi_paths`; `controller.py` and `memory.py` are not touched. Imported
only when `--model-manifest` is typed: no environment variable enables it. `replaced()` is the one source of
the overrides and of the stamp every modelled file carries; `refusal()` and `verify()` run before the pool opens.
"""

import dataclasses
import fcntl
import json
import os
import re
import socket
import stat
import struct
import termios
import time
from typing import Callable, Optional
from urllib.parse import quote

SCHEMA_PREFIX = "bga-vcpu-manifest/"
HZ = 100  # USER_HZ: the unit of the stat file's jiffies
STALE_S = 0.5  # a stat older than this is no sample
VERIFY_S = 5.0
DROP_S = 2.0
_NONCE = re.compile(r"[0-9a-f]{32}")
OUTPUTS = ("raw_log", "wrapped_log", "invocation_log", "cpu_samples", "argv_log", "host_samples")  # beside the report


class ModelRefused(Exception):
    """The capture is refused before the pool opens."""


#: (input, reader, source, key into `_values`): the one table the overrides and the stamp are built from.
SENSORS = (
    ("busy cores", "controller.cpu_sampler", "accountant", "sampler"),
    ("cpu pressure", "controller psi_paths cpu", "accountant", "psi_cpu"),
    ("memory pressure", "controller psi_paths memory", "accountant", "psi_memory"),
    ("capacity", "pool_capacity", "manifest", "capacity"),
    ("ceiling and seed cores", "resolve_jobserver_ceiling", "manifest", "cores"),
    ("wrapper and distributor cap", "BST_TRACE_WRAPPER_CAP", "manifest", "cores"),
    ("gcc -flto cap", "BST_TRACE_LTO_CAP", "manifest", "lto_cap"),
    ("opening share", "opening_share", "manifest", "meminfo"),
    ("mem_available", "controller psi_paths meminfo", "manifest", "meminfo"),
)


@dataclasses.dataclass
class ModelRun:
    """What one modelled capture replaced; `vault_close` is the vault's FIONREAD once the pool stopped."""

    manifest: dict
    cores: int
    model_dir: str
    sampler: Callable
    psi_paths: dict
    env: dict
    stamp: dict
    no_hook: bool = False
    vault_close: Optional[int] = None

    def note_close(self, fifo: Optional[str]) -> None:
        """Record the vault's FIONREAD once the pool stopped (every pool mode)."""
        self.vault_close = vault_count(fifo) if fifo else None

    def final_stamp(self) -> dict:
        return {**self.stamp, "vault_close": self.vault_close, "no_hook": self.no_hook}


def load_manifest(path: str) -> dict:
    try:
        mode = os.stat(path).st_mode & 0o777
        with open(path, encoding="utf-8") as handle:
            manifest = json.load(handle)
    except (OSError, ValueError) as error:
        raise ModelRefused(f"--model-manifest {path}: {error}") from error
    if mode & 0o077:
        raise ModelRefused(f"--model-manifest {path}: mode {mode:o}, the nonce file must be 0600")
    if not isinstance(manifest, dict) or not str(manifest.get("schema", "")).startswith(SCHEMA_PREFIX):
        raise ModelRefused(f"--model-manifest {path}: not a {SCHEMA_PREFIX}* manifest")
    cores = manifest.get("cores")
    if not isinstance(cores, int) or isinstance(cores, bool) or cores < 1:
        raise ModelRefused(f"--model-manifest {path}: cores {cores!r} is not a positive integer")
    if not _NONCE.fullmatch(str(manifest.get("nonce", ""))):
        raise ModelRefused(f"--model-manifest {path}: nonce is not 32 hex digits")
    for key in ("dir", "control"):
        if not isinstance(manifest.get(key), str) or not manifest[key]:
            raise ModelRefused(f"--model-manifest {path}: no {key}")
    return manifest


def refusal(facts: dict) -> Optional[str]:
    """Why a modelled capture over these facts exits 2, or None; every path is a name or None."""
    out = facts["output"]
    if not str(out).endswith(".modelled.json"):
        return f"a modelled capture's output must end .modelled.json, not {out!r}"
    for flag in OUTPUTS:
        path = facts.get(flag)
        if path and ".modelled." not in os.path.basename(path):
            return f"--{flag.replace('_', '-')} {path!r} must carry .modelled. (a name that says so)"
    for flag in ("run_dir", "json", "plan", "admission"):
        if facts.get(flag):
            return f"a modelled capture refuses --{flag.replace('_', '-')}" + (
                " (BGA_ADMISSION=1)" if flag == "admission" else ""
            )
    if facts.get("no_hook") and facts.get("jobserver") and facts.get("pool") != "fixed":
        return (
            "--model-no-hook is refused where a controller runs (P6-1): without the hook's END lines the "
            f"memory gate holds a controlled pool at its seed (pool {facts.get('pool')!r})"
        )
    return None


def _exists(path: str) -> bool:
    return os.path.isfile(path)


def verify(manifest: dict, bind_dir: str, timeout: float = VERIFY_S) -> str:
    """The meter's files exist and its control socket answers the nonce; returns the listener id."""
    model_dir = manifest["dir"]
    for name in ("stat", "pressure/cpu", "pressure/memory", "meminfo", "self_cgroup"):
        if not _exists(os.path.join(model_dir, name)):
            raise ModelRefused(f"the meter's {name} does not exist under {model_dir}")
    listen_dir = os.path.join(bind_dir, "model")
    os.makedirs(listen_dir, exist_ok=True)
    nonce = manifest["nonce"]
    deadline = time.monotonic() + timeout
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(manifest["control"])
            sock.sendall(f"listen {quote(os.fsencode(listen_dir), safe='/')} {nonce}\n".encode())
            line = b""
            while not line.endswith(b"\n"):
                sock.settimeout(max(0.01, deadline - time.monotonic()))
                chunk = sock.recv(256)
                if not chunk:
                    break
                line += chunk
    except (OSError, ValueError) as error:
        raise ModelRefused(f"the meter's control socket {manifest['control']}: {error}") from error
    words = line.decode("utf-8", "replace").split()
    if len(words) != 3 or words[0] != "ok" or words[2] != nonce:
        raise ModelRefused(f"the meter's control socket did not answer ok <id> <nonce>: {line!r}")
    return words[1]


def drop(manifest: dict, listener: str, timeout: float = DROP_S) -> bool:
    """Ask the meter to drop the listener `verify` opened; False when the meter is gone or does not say ok."""
    try:
        with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as sock:
            sock.settimeout(timeout)
            sock.connect(manifest["control"])
            sock.sendall(f"drop {listener}\n".encode())
            return sock.recv(256).startswith(b"ok")
    except (OSError, ValueError):
        return False


def sampler(model_dir: str, cores: int, clock: Callable = time.monotonic) -> Callable:
    """`read_sample`: the stat file, extrapolated to the read instant; None past STALE_S; never affine keys."""
    path = os.path.join(model_dir, "stat")

    def read_sample() -> Optional[dict]:
        try:
            with open(path, encoding="utf-8") as handle:
                record = json.load(handle)
            age = max(0.0, clock() - float(record["mono"]))
            if age > STALE_S:
                return None
            return {
                "cpu_busy_jiffies": record["cpu_busy_jiffies"] + record["busy_rate"] * age * HZ,
                "cpu_total_jiffies": record["cpu_total_jiffies"] + cores * age * HZ,
                "cores": cores,
            }
        except (OSError, ValueError, KeyError, TypeError):
            return None

    return read_sample


def vault_count(fifo: str) -> Optional[int]:
    """The vault's FIONREAD: tokens in the FIFO no client has read; None when unreadable, never 0."""
    try:
        fd = os.open(fifo, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW)
    except OSError:
        return None
    try:
        if not stat.S_ISFIFO(os.fstat(fd).st_mode):
            return None  # a sandbox swapped the vault: no count
        buffer = struct.pack("i", 0)
        return struct.unpack("i", fcntl.ioctl(fd, termios.FIONREAD, buffer))[0]
    except OSError:
        return None
    finally:
        os.close(fd)


def replaced(manifest: dict, readers: tuple, clock: Callable = time.monotonic) -> ModelRun:
    """The overrides and the stamp, built from `SENSORS` and `readers` (`tools.vcpu.readers.SITES`) alone."""
    cores, model_dir = manifest["cores"], manifest["dir"]
    pressure = os.path.join(model_dir, "pressure")
    available = {
        "sampler": sampler(model_dir, cores, clock),
        "psi_cpu": os.path.join(pressure, "cpu"),
        "psi_memory": os.path.join(pressure, "memory"),
        "capacity": cores,
        "cores": cores,
        "lto_cap": str(cores),
        "meminfo": os.path.join(model_dir, "meminfo"),
    }
    overrides = {key: available[key] for _, _, _, key in SENSORS}
    psi_paths = {
        "cpu": overrides["psi_cpu"],
        "memory": overrides["psi_memory"],
        "meminfo": overrides["meminfo"],
        "cgroup_root": os.path.join(model_dir, "cgroup"),
        "self_cgroup": os.path.join(model_dir, "self_cgroup"),
    }
    stamp = {
        "cores": cores,
        "model_dir": model_dir,
        "manifest_schema": manifest["schema"],
        "replaced": [{"input": i, "reader": r, "source": s} for i, r, s, _ in SENSORS],
        "readers": [
            {"file": f, "function": fn, "call": c, "disposition": d, "why": why} for f, fn, c, d, why in readers
        ],
    }
    return ModelRun(
        manifest=manifest,
        cores=cores,
        model_dir=model_dir,
        sampler=overrides["sampler"],
        psi_paths=psi_paths,
        env={"BST_TRACE_LTO_CAP": overrides["lto_cap"]},
        stamp=stamp,
    )

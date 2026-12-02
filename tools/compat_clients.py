#!/usr/bin/env python3
"""UX-1480: pinned jobserver clients for the compatibility guards.

make 4.4 (`fifo:`), ninja 1.13, lld 22 (ThinLTO) are what a modern build runs
and the host lacks, gold 1.16 what CI's runner lacks. Each is a store path
whose closure `nix_closure` stages under `--dest`; a shim per tool runs it
through the closure's own loader with `--argv0` set to the shim, so `$(MAKE)`
in a recipe names the shim, not an unrunnable store path. `client()` in
`tests/jobserver_peak` stages on first use: a guard never skips for want of one.
"""

import argparse
import os
import shlex
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from tools import nix_closure, nix_toolchain

#: tool -> (store path, binary under it). x86_64 only: CI's runner and the dev container.
PINS = {
    "make": ("/nix/store/fnvsac4yaw2146ig4p54xnnm6b6alkjw-gnumake-4.4.1", "bin/make"),
    "ninja": ("/nix/store/xlyizfr1j0c5v3yzv73zds9b0jzkqv8h-ninja-1.13.1", "bin/ninja"),
    "ld.lld": ("/nix/store/7f1kk05hksbv87prinv2h1bqxw8jlg47-lld-22.1.8", "bin/ld.lld"),
    "ld.gold": (nix_toolchain.TOOLCHAIN_PINS["x86_64"]["binutils"]["store_path"], "bin/ld.gold"),
}

ENV_DIR = "BGA_COMPAT_DIR"


def default_dir() -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.environ.get(ENV_DIR) or os.path.join(base, "bga", "compat")


def _paths(dest: str, tool: str) -> tuple:
    # Keyed by the store path's own name: a moved pin finds nothing staged, and each pin keeps its own glibc.
    key, root = os.path.basename(PINS[tool][0]), os.path.abspath(dest)
    return os.path.join(root, "trees", key), os.path.join(root, "shims", key, tool)


def _write_shim(dest: str, tool: str) -> str:
    tree, shim = _paths(dest, tool)
    store, binary = PINS[tool]
    prefix = nix_toolchain.run_prefix(tree) or sys.exit(f"compat_clients: {tool}: no loader staged under {tree}")
    os.makedirs(os.path.dirname(shim), exist_ok=True)
    words = " ".join(shlex.quote(part) for part in [*prefix, "--argv0"])
    with open(shim, "w") as handle:
        handle.write(f'#!/bin/sh\nexec {words} "$0" {shlex.quote(tree + store + "/" + binary)} "$@"\n')
    os.chmod(shim, 0o700)
    return shim


def stage(dest: str, tools=None, cache_dir=None) -> dict:
    """Stage each tool's closure and shim; returns tool -> seconds spent."""
    cache_dir = cache_dir or nix_closure.default_cache_dir()
    spent = {}
    for tool in tools or sorted(PINS):
        started = time.monotonic()
        nix_closure.stage_closure(_paths(dest, tool)[0], [PINS[tool][0]], cache_dir)
        _write_shim(dest, tool)
        spent[tool] = time.monotonic() - started
    return spent


def shim(tool: str, dest=None):
    """The staged shim's path, or None when it is not staged."""
    path = _paths(dest or default_dir(), tool)[1]
    return path if os.access(path, os.X_OK) else None


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("--dest", default=None, help=f"default ${ENV_DIR} or ~/.cache/bga/compat")
    parser.add_argument("--tool", action="append", choices=sorted(PINS), help="default: every pin")
    parser.add_argument("--cache-dir", default=None)
    args = parser.parse_args(argv)
    dest = args.dest or default_dir()
    for tool, seconds in stage(dest, args.tool, args.cache_dir).items():
        print(f"{tool}\t{shim(tool, dest)}\t{seconds:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

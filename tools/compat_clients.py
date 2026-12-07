#!/usr/bin/env python3
"""UX-1480: pinned jobserver clients for the compatibility guards.

make 4.4 (`fifo:`), ninja 1.13, lld 22 (ThinLTO) are what a modern build runs
and the host lacks, gold 1.16 what CI's runner lacks; UX-1522 adds clang 22,
meson 1.12, samurai 1.3, cmake 4.1 and the aarch64 row. Each is a store path
whose closure `nix_closure` stages under `--dest`; a shim per tool runs it
through the closure's own loader with `--argv0` set to the shim, so `$(MAKE)`
in a recipe names the shim, not an unrunnable store path. `client()` in
`tests/jobserver_peak` stages on first use: a guard never skips for want of one.
"""

import argparse
import glob
import os
import platform
import shlex
import sys
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if REPO not in sys.path:
    sys.path.insert(0, REPO)

from tools import nix_closure, nix_toolchain

#: arch -> tool -> (store path, binary under it); clang, samu and meson come from the
#: nixos-unstable channel (glibc 2.44), aarch64's make and ninja from nixos-25.11's.
ARCH_PINS = {
    "x86_64": {
        "make": ("/nix/store/fnvsac4yaw2146ig4p54xnnm6b6alkjw-gnumake-4.4.1", "bin/make"),
        "ninja": ("/nix/store/xlyizfr1j0c5v3yzv73zds9b0jzkqv8h-ninja-1.13.1", "bin/ninja"),
        "ld.lld": ("/nix/store/7f1kk05hksbv87prinv2h1bqxw8jlg47-lld-22.1.8", "bin/ld.lld"),
        "ld.gold": (nix_toolchain.TOOLCHAIN_PINS["x86_64"]["binutils"]["store_path"], "bin/ld.gold"),
        "clang": ("/nix/store/wm26sna0l1wydbvgv33mgw4y9rl2z7jh-clang-22.1.8", "bin/clang"),
        "samu": ("/nix/store/al31sgrddscn42cmpr808g6zsvp9ivs8-samurai-1.3", "bin/samu"),
        "meson": ("/nix/store/6mk0s2650yv5ss001l93hm7kigz02dkf-meson-1.12.1", "bin/meson"),
        "cmake": (nix_toolchain.TOOLCHAIN_PINS["x86_64"]["cmake"]["store_path"], "bin/cmake"),
    },
    "aarch64": {
        "make": ("/nix/store/1kxihdh72rdyl170dh19zka2nmd179cc-gnumake-4.4.1", "bin/make"),
        "ninja": ("/nix/store/3x6xcdaq2pl3g3f3r1jjac4cg2l3crz6-ninja-1.13.1", "bin/ninja"),
        "ld.lld": ("/nix/store/sg7ycgmbjs0lzcp7cdsfbanrcm1y81y8-lld-22.1.8", "bin/ld.lld"),
        "ld.gold": (nix_toolchain.TOOLCHAIN_PINS["aarch64"]["binutils"]["store_path"], "bin/ld.gold"),
        "clang": ("/nix/store/9pznb91ha3syny3qspfqgaa8f5cxr2gm-clang-22.1.8", "bin/clang"),
        "samu": ("/nix/store/wdpry2biwznablmyrcxbjq9bfwlmk6nl-samurai-1.3", "bin/samu"),
        "meson": ("/nix/store/rkill65x104kf6d429xb21iwp7khcfkz-meson-1.12.1", "bin/meson"),
        "cmake": (nix_toolchain.TOOLCHAIN_PINS["aarch64"]["cmake"]["store_path"], "bin/cmake"),
    },
}
#: The x86_64 row: CI's runner and the dev container.
PINS = ARCH_PINS["x86_64"]
#: What the CLI stages without `--all`: clang's closure alone is 1.6 GB.
DEFAULT = ("ld.gold", "ld.lld", "make", "ninja")

ENV_DIR = "BGA_COMPAT_DIR"


def default_dir() -> str:
    base = os.environ.get("XDG_CACHE_HOME") or os.path.expanduser("~/.cache")
    return os.environ.get(ENV_DIR) or os.path.join(base, "bga", "compat")


def pins(arch=None) -> dict:
    """This machine's row of `ARCH_PINS` (KeyError for an unpinned arch)."""
    return ARCH_PINS[arch or platform.machine()]


def _paths(dest: str, tool: str) -> tuple:
    # Keyed by the store path's own name: a moved pin finds nothing staged, and each pin keeps its own glibc.
    key, root = os.path.basename(pins()[tool][0]), os.path.abspath(dest)
    return os.path.join(root, "trees", key), os.path.join(root, "shims", key, tool)


def _binary_line(target: str, prefix: list) -> str:
    return "exec " + " ".join(shlex.quote(part) for part in [*prefix, "--argv0"]) + f' "$0" {shlex.quote(target)}'


def _script_line(tree: str, store: str, target: str, prefix: list):
    """A Python-script pin's (meson) exec line, or None: its interpreter finds its prefix by its own path."""
    head = b""
    if os.path.isfile(target):
        with open(target, "rb") as handle:
            head = handle.readline()
    if not head.startswith(b"#!"):
        return None
    site = shlex.quote(":".join(glob.glob(f"{tree}{store}/lib/python*/site-packages")))
    words = " ".join(shlex.quote(part) for part in [*prefix, tree + head[2:].split()[0].decode(), target])
    return f"PYTHONPATH={site} exec {words}"


def _write_shim(dest: str, tool: str) -> str:
    tree, shim = _paths(dest, tool)
    store, binary = pins()[tool]
    prefix = nix_toolchain.run_prefix(tree) or sys.exit(f"compat_clients: {tool}: no loader staged under {tree}")
    os.makedirs(os.path.dirname(shim), exist_ok=True)
    target = tree + store + "/" + binary
    line = _script_line(tree, store, target, prefix) or _binary_line(target, prefix)
    with open(shim, "w") as handle:
        handle.write(f'#!/bin/sh\n{line} "$@"\n')
    os.chmod(shim, 0o700)
    return shim


def stage(dest: str, tools=None, cache_dir=None) -> dict:
    """Stage each tool's closure and shim; returns tool -> seconds spent."""
    cache_dir = cache_dir or nix_closure.default_cache_dir()
    spent = {}
    for tool in tools or sorted(pins()):
        started = time.monotonic()
        nix_closure.stage_closure(_paths(dest, tool)[0], [pins()[tool][0]], cache_dir)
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
    parser.add_argument("--tool", action="append", choices=sorted(PINS), help=f"default: {', '.join(DEFAULT)}")
    parser.add_argument("--all", action="store_true", help="every pin: adds clang, cmake, meson, samu")
    parser.add_argument("--cache-dir", default=None)
    args = parser.parse_args(argv)
    dest = args.dest or default_dir()
    for tool, seconds in stage(dest, sorted(pins()) if args.all else args.tool or DEFAULT, args.cache_dir).items():
        print(f"{tool}\t{shim(tool, dest)}\t{seconds:.1f}s")
    return 0


if __name__ == "__main__":
    sys.exit(main())

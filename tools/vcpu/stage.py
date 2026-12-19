#!/usr/bin/env python3
"""UX-2272: stages the model toolchain, the payload ahead of the compile tools.

`python3 -m tools.vcpu.stage DEST [--source TREE]` hardlink-clones TREE (examples/05's staged toolchain)
into DEST when given, then, in DEST:

- builds payload.c with the host cc and installs it as bga-model/libexec/{cc1,cc1plus,as,collect2,lto1},
  each beside a `<name>-real` relative symlink to the pinned helper (lto-wrapper is left alone: it starts
  the lto1s and passes uncharged);
- Pre-1: asks the driver `-print-prog-name` for each under the shim's own -B flags and needs the payload;
  `as` alone answering elsewhere (a gcc built --with-as) is folded into cc1 and written to the manifest;
- rewrites the four driver shims with the payload directory as the first -B;
- Pre-4: needs a ninja in the tree and exits 2 naming it when none is staged (`--pinned-ninja` stages
  compat_clients' pin and links usr/bin/ninja first);
- writes bga-model/toolchain.json and its sha256 beside it (bga-model/toolchain.sha256), the staged
  toolchain's manifest sha that UX-2274's topology name hashes.

Exit 2 names what is missing; nothing is skipped.
"""

import argparse
import glob
import hashlib
import json
import os
import shutil
import subprocess
import sys
from typing import Optional

from tools import compat_clients, nix_closure, nix_toolchain, sysroot_manifest, toolchain_params

REAL_DIR = "/bga-model/libexec"
PAYLOAD_C = os.path.join(os.path.dirname(os.path.abspath(__file__)), "payload.c")
HELPERS = ("cc1", "cc1plus", "collect2", "lto1")
INSTALLED = HELPERS + ("as",)
MANIFEST, STAMP = "bga-model/toolchain.json", "bga-model/toolchain.sha256"


class StageError(Exception):
    """Something the model toolchain needs is not in the tree."""


def build_payload(out: str, real_dir: str = REAL_DIR, cc: str = "cc") -> str:
    """payload.c built with `real_dir` baked in as where the `-real` links live."""
    subprocess.run([cc, "-O1", "-Wall", f'-DREAL_DIR="{real_dir}"', "-o", out, PAYLOAD_C], check=True, timeout=120)
    return out


def source_sha256() -> str:
    with open(PAYLOAD_C, "rb") as handle:
        return hashlib.sha256(handle.read()).hexdigest()


def find_ninja(dest: str) -> Optional[str]:
    found = [os.path.join(dest, "usr", "bin", "ninja")] + sorted(glob.glob(dest + "/nix/store/*-ninja-*/bin/ninja"))
    return next((os.path.relpath(path, dest) for path in found if os.path.exists(path)), None)


def _write(path: str, text: str, mode: int = 0o644) -> None:
    """Replace `path` through a temp file: a hardlinked clone's file is never written in place."""
    temp = f"{path}.tmp{os.getpid()}"
    with open(temp, "w", encoding="utf-8") as handle:
        handle.write(text)
    os.chmod(temp, mode)
    os.replace(temp, path)


def _link(source: str, dest_path: str) -> None:
    if os.path.lexists(dest_path):
        os.unlink(dest_path)
    try:
        os.link(source, dest_path)
    except OSError:
        shutil.copy2(source, dest_path)


def _real_of(dest: str, name: str) -> str:
    path = os.path.join(dest, "usr", "bin", "as") if name == "as" else sysroot_manifest.helper_path(dest, name)
    if path is None or not os.path.lexists(path):
        raise StageError(f"{name}: not found in {dest} (one match under the gcc libexec, or usr/bin/as)")
    return path


def _answers(dest: str, name: str, driver: Optional[list]) -> str:
    """Where the driver, with the shim's -B flags and the payload directory first, finds `name`."""
    flags = toolchain_params.flags_for(toolchain_params.parameters(dest), [dest + REAL_DIR + "/"])
    argv = (driver or toolchain_params.driver_argv({"driver": "gcc"}, dest)) + flags + nix_toolchain.probe_flags(dest)
    result = subprocess.run(
        argv + [f"-print-prog-name={name}"], capture_output=True, text=True, stdin=subprocess.DEVNULL, timeout=60
    )
    return os.path.normpath(result.stdout.strip()) if result.returncode == 0 and result.stdout.strip() else ""


def _write_shims(dest: str) -> dict:
    params = toolchain_params.reroot(toolchain_params.parameters(dest), os.sep)
    shas = {}
    for name in sorted(nix_toolchain.DRIVERS):
        target = nix_toolchain.shim_target(dest, name)
        if target is None:
            raise StageError(f"usr/bin/{name}: not a driver shim (the pinned closure's shims are rewritten, not made)")
        text = toolchain_params.shim_text(target, params, [REAL_DIR + "/"])
        _write(os.path.join(dest, "usr", "bin", name), text, 0o755)
        shas[name] = hashlib.sha256(text.encode()).hexdigest()
    return shas


def stage(dest: str, driver: Optional[list] = None, cc: str = "cc") -> dict:
    dest = os.path.abspath(dest)
    ninja = find_ninja(dest)
    if ninja is None:
        raise StageError(
            "ninja: none staged and no pin names one (nix_toolchain.TOOLCHAIN_PINS, nix_store_fetch.PINS); "
            "stage a pinned ninja first"
        )
    reals = {name: _real_of(dest, name) for name in INSTALLED}
    libexec = dest + REAL_DIR
    os.makedirs(libexec, exist_ok=True)
    first = os.path.join(libexec, INSTALLED[0])
    build_payload(first + ".new", REAL_DIR, cc)
    os.replace(first + ".new", first)
    for name in INSTALLED:
        if name != INSTALLED[0]:
            _link(first, os.path.join(libexec, name))
        link = os.path.join(libexec, name + "-real")
        if os.path.lexists(link):
            os.unlink(link)
        os.symlink(os.path.relpath(reals[name], libexec), link)
    folded = []
    for name in INSTALLED:
        want = os.path.join(libexec, name)
        if _answers(dest, name, driver) == want:
            continue
        if name != "as":
            raise StageError(f"{name}: the driver answers {_answers(dest, name, driver) or 'nothing'}, not {want}")
        folded.append(name)
        for leftover in (want, want + "-real"):
            os.unlink(leftover)
    shims = _write_shims(dest)
    manifest = {
        "schema": "bga-vcpu-toolchain/1",
        "payload_source_sha256": source_sha256(),
        "real_dir": REAL_DIR,
        "real": {name: os.path.relpath(path, dest) for name, path in sorted(reals.items()) if name not in folded},
        "folded": folded,
        "ninja": ninja,
        "shims": dict(sorted(shims.items())),
    }
    text = json.dumps(manifest, sort_keys=True, indent=1) + "\n"
    _write(os.path.join(dest, MANIFEST), text)
    sha = hashlib.sha256(text.encode()).hexdigest()
    _write(os.path.join(dest, STAMP), sha + "\n")
    return {"sha256": sha, "folded": folded, "manifest": manifest}


def stage_ninja(dest: str, cache_dir: Optional[str] = None) -> str:
    """compat_clients' pinned ninja closure into DEST, and `usr/bin/ninja` pointed at it; the path staged."""
    store, binary = compat_clients.pins()["ninja"]
    nix_closure.stage_closure(dest, [store], cache_dir or nix_closure.default_cache_dir())
    nix_toolchain._relative_link(os.path.abspath(dest), "/usr/bin/ninja", f"{store}/{binary}")
    return store


def clone(source: str, dest: str) -> None:
    """`cp -al` where it works, `cp -a` across filesystems."""
    if os.path.exists(dest):
        raise StageError(f"{dest}: exists; stage into a fresh directory")
    if subprocess.run(["cp", "-al", source, dest], capture_output=True).returncode != 0:
        shutil.rmtree(dest, ignore_errors=True)
        subprocess.run(["cp", "-a", source, dest], check=True)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("dest", help="the model toolchain's root")
    parser.add_argument("--source", help="a staged toolchain to hardlink-clone into DEST first")
    parser.add_argument("--cc", default="cc", help="the host C compiler that builds the payload")
    parser.add_argument("--pinned-ninja", action="store_true", help="stage the pinned ninja when none is (network)")
    args = parser.parse_args(argv)
    try:
        if args.source:
            clone(args.source, args.dest)
        if args.pinned_ninja and find_ninja(os.path.abspath(args.dest)) is None:
            stage_ninja(args.dest)
        done = stage(args.dest, cc=args.cc)
    except StageError as error:
        print(f"stage: {error}", file=sys.stderr)
        return 2
    print(done["sha256"] + ("  as: folded" if done["folded"] else ""))
    return 0


if __name__ == "__main__":
    sys.exit(main())

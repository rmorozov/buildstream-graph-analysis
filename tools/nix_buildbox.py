#!/usr/bin/env python3
"""UX-1009: `buildbox-casd`/`buildbox-run` for a host BuildStream 2.8.2's
own wheel does not carry one for.

PyPI publishes six `manylinux_2_28_x86_64` wheels for 2.8.2 plus the
sdist; aarch64 pip builds from the sdist, which bundles neither binary.
Both are located the same way regardless (`utils._get_host_tool_internal`
in `_cas/casdprocessmanager.py` and `sandbox/_sandboxbuildboxrun.py`,
read from the downloaded sdist 2026-11-30): a bare `PATH` lookup, no
sysroot involved, so there is nothing for `nix_toolchain`'s `-B`/shim
machinery to do here - staging the pin's own `bin/` onto `PATH` is the
whole fix.

A pinned root, not `nix_closure --root` typed straight into the
workflow: the store path is then declared and tested exactly like
`nix_toolchain.TOOLCHAIN_PINS`, rather than living only as a CI YAML
string no unit test reads.
"""

import argparse
import os
import platform
import sys

from tools import nix_closure

#: `References` on this store path all reach the same aarch64 glibc
#: `nix_store_fetch`/`nix_toolchain` pin (UX-1009). x86_64 is not
#: pinned here: its BuildStream wheel bundles both binaries already.
BUILDBOX_PINS = {
    "aarch64": {
        "version": "1.4.7",
        "store_path": ("/nix/store/adhcidhjjrgih5hhfqcnddi5pz1flcsz-buildbox-1.4.7"),
    },
}


#: UX-1970: the same buildbox for `bin/recc`, both arches; x86_64 is here and
#: not in `BUILDBOX_PINS` because that one puts nix's casd on x86's `PATH`.
RECC_PINS = {
    "x86_64": {
        "version": "1.4.7",
        "store_path": "/nix/store/7h05jis8vbm397r7nn5w2fs42fd3cp29-buildbox-1.4.7",
    },
    "aarch64": BUILDBOX_PINS["aarch64"],
}


def recc_pin(arch=None) -> dict:
    """This machine's pinned recc closure, or a refusal."""
    arch = arch or platform.machine()
    if arch not in RECC_PINS:
        raise SystemExit(f"nix_buildbox: no pinned recc for {arch!r} (pinned: {', '.join(sorted(RECC_PINS))})")
    return RECC_PINS[arch]


def stage_recc(dest: str, arch=None, cache_dir=None) -> str:
    """The recc closure under `dest`, and `dest/usr/bin/recc` -> its `bin/recc`
    (absolute: it resolves once the sandbox mounts `dest` at `/`). Returns the link."""
    store_path = recc_pin(arch)["store_path"]
    nix_closure.stage_closure(dest, [store_path], cache_dir or nix_closure.default_cache_dir())
    link_at = dest.rstrip("/") + "/usr/bin/recc"
    os.makedirs(os.path.dirname(link_at), exist_ok=True)
    if os.path.lexists(link_at):
        os.unlink(link_at)
    os.symlink(store_path + "/bin/recc", link_at)
    return link_at


def pin(arch=None) -> dict:
    """This machine's pinned buildbox, or a refusal - never another
    arch's, for `nix_store_fetch.host_arch`'s reason."""
    arch = arch or platform.machine()
    if arch not in BUILDBOX_PINS:
        raise SystemExit(
            f"nix_buildbox: no pinned buildbox for {arch!r} "
            f"(pinned: {', '.join(sorted(BUILDBOX_PINS))}) - x86_64's "
            f"BuildStream wheel bundles its own (UX-1009)"
        )
    return BUILDBOX_PINS[arch]


def bin_dir(dest: str, arch=None) -> str:
    """Where the pin's own `buildbox-casd`/`buildbox-run` land under
    `dest`, for the caller to prepend to `PATH`."""
    return dest.rstrip("/") + pin(arch)["store_path"] + "/bin"


#: What bst looks up -> the unwrapped binary: nix's `buildbox-run` wrapper
#: prefixes its own bwrap onto PATH, shadowing the capture's bwrap shim.
LINKS = {"buildbox-casd": "buildbox-casd", "buildbox-run": "buildbox-run-bubblewrap"}


def link(dest: str, arch=None) -> str:
    """`LINKS` in `<dest>/nix/bga-buildbox/bin`, for `PATH`. Returns it."""
    out = dest.rstrip("/") + "/nix/bga-buildbox/bin"
    os.makedirs(out, exist_ok=True)
    for name, target in LINKS.items():
        if os.path.lexists(os.path.join(out, name)):
            os.unlink(os.path.join(out, name))
        os.symlink(os.path.join(bin_dir(dest, arch), target), os.path.join(out, name))
    return out


def stage(dest: str, arch=None, cache_dir=None) -> str:
    """The pinned closure under `dest`; only `/` runs (absolute interp)."""
    nix_closure.stage_closure(dest, [pin(arch)["store_path"]], cache_dir or nix_closure.default_cache_dir())
    return link(dest, arch)


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("dest", help="the sysroot root to stage under")
    parser.add_argument("--arch", default=None)
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--recc", action="store_true", help="stage recc's closure and /usr/bin/recc (UX-1970)")
    args = parser.parse_args(argv)
    if args.recc:
        print(stage_recc(args.dest, args.arch, args.cache_dir))
        return 0
    path = stage(args.dest, args.arch, args.cache_dir)
    if not os.path.isdir(path):
        raise SystemExit(f"nix_buildbox: staged, but {path} is missing")
    print(path)
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""UX-3270: bazel-remote, the REAPI cache server `examples/19-recc-cache-only/shared_cache.py` runs, from its own release.

python3 -m tools.bazel_remote DEST      fetch, check the sha256, print DEST/bazel-remote
"""

import argparse
import hashlib
import os
import platform
import sys
import urllib.request

VERSION = "2.6.4"
URL = "https://github.com/buchgr/bazel-remote/releases/download/v{version}/bazel-remote-{version}-linux-{arch}"
PINS = {
    "x86_64": ("amd64", "6a6b64666c2238ec6b49b7b29f5e41e4149de09417a0028897c9bffe40376876"),
    "aarch64": ("arm64", "295e54fd58841211b00fb204cafc13affc6a13d8946a4520c0ecdce22626ef93"),
}


def _is_pinned(data: bytes, arch: str) -> bool:
    return hashlib.sha256(data).hexdigest() == PINS[arch][1]


def stage(dest: str, arch=None) -> str:
    """The pinned binary in `dest`; fetched unless the one there is it. Nothing else is ever left there to run."""
    arch = arch or platform.machine()
    if arch not in PINS:
        raise SystemExit(f"bazel_remote: no pinned build for {arch!r} (pinned: {', '.join(sorted(PINS))})")
    path = os.path.join(dest, "bazel-remote")
    if os.path.exists(path):
        with open(path, "rb") as handle:
            if _is_pinned(handle.read(), arch):
                os.chmod(path, 0o700)
                return path
    with urllib.request.urlopen(URL.format(version=VERSION, arch=PINS[arch][0]), timeout=120) as response:
        data = response.read()
    if not _is_pinned(data, arch):
        raise SystemExit(f"bazel_remote: {VERSION} for {arch} is not the pinned file; nothing was written")
    os.makedirs(dest, exist_ok=True)
    with open(path + ".part", "wb") as handle:
        handle.write(data)
    os.chmod(path + ".part", 0o700)
    os.replace(path + ".part", path)
    return path


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=(__doc__ or "").splitlines()[0])
    parser.add_argument("dest", help="the directory to put it in")
    print(stage(parser.parse_args(argv).dest))
    return 0


if __name__ == "__main__":
    sys.exit(main())

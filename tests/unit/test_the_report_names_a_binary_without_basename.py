"""UX-1431: the report's per-record binary and build-driver reads give
`os.path.basename`'s answer without calling it - 12.3M calls on a
1M-process log; the report on 248,545 processes 26.9 s -> 23.7 s.
"""

import os

import pytest

from tools import bst_native_build_tracer as tracer

COMMANDS = [
    "",
    "make",
    "/usr/bin/make -j8 install",
    "gmake all",
    "ninja -C build",
    "/usr/bin/ninja",
    "cmake -E env VERBOSE=1 /usr/bin/make -f Makefile",
    "env DESTDIR=/x cmake --build . --target install",
    "cmake -B build -H.",
    "/usr/bin/cc -c makefile.c -o maker.o",
    "sh -c ninjas",
    "automake --add-missing",
    "/opt/ninja/bin/samurai",
    "./configure --prefix=/usr",
    "dir/ make",
    "a/b/",
]


def _reference_driver(cmd):
    if "--build" in cmd:
        return True
    return any(os.path.basename(token) in tracer._BUILD_DRIVER_BINARIES for token in cmd.split())


def _reference_binary(cmd):
    first = cmd.split(" ", 1)[0] if cmd else ""
    return os.path.basename(first) if first else "(unknown)"


@pytest.mark.parametrize("cmd", COMMANDS)
def test_the_driver_reading_is_basenames(cmd):
    assert tracer._is_element_build_driver(cmd) is _reference_driver(cmd)


@pytest.mark.parametrize("cmd", COMMANDS)
def test_the_binary_name_is_basenames(cmd):
    assert tracer._binary_name(cmd) == _reference_binary(cmd)


def _reference_candidates(cmd):
    candidates = []
    for token in cmd.split():
        if "=" in token.split("/")[-1] and token[:1].isalpha():
            continue
        if token.startswith("-"):
            break
        candidates.append(os.path.basename(token))
        if candidates[-1] not in tracer._ARGV0_WRAPPERS:
            break
    return candidates


@pytest.mark.parametrize("cmd", COMMANDS + ["env A=1 /usr/bin/time /bin/sh ../configure"])
def test_the_executable_candidates_are_basenames(cmd):
    assert tracer._executable_candidates(cmd) == _reference_candidates(cmd)

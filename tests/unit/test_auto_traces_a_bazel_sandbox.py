"""UX-3062: under `--trace-spine=auto` a sandbox that runs bazel carries the spine, whatever the census says.

The shipped shim, written as a capture writes it, over a stand-in bwrap that prints the argv it was given."""

import json
import os
import subprocess

import pytest

from tests.unit.test_bwrap_shim import REAL_BWRAP_ARGV
from tools.bst_native_build_tracer import format_census_coverage, write_bwrap_shim
from tools.native_trace.bwrap_shim import extract_element_name

SPINE = "/tmp/.bst-native-trace/spine"
ELEMENT = extract_element_name(REAL_BWRAP_ARGV)
#: As BuildStream 2.8.2 batches an element's commands, and the plugin's own.
BATCH = "(set -ex; sh -c -e 'mkdir -p out\n{}\n') || exit 1"
RUNS = [
    "bazel --output_user_root /bazel-home build //:all --distdir _bst_distdir",
    "/usr/bin/bazel build //...",
    "cd src && bazelisk build //...",
    "HOME=/x bazel test //...",
    'OUT="$(bazel info output_base)"',
    "bazel-9.0.0 build //...",
    "bazelisk-linux-amd64 build //...",
    "bazel",
    "bazel-real build //...",
    "${BAZEL:-bazel} build //...",
    "$BAZEL build //...",
    "bazel>log 2>&1",
    "./bazelw build //...",
    "bazel build \"it's //...",
]
DOES_NOT = [
    "cp -r bazel-bin/app /out",
    "make -C bazel-out",
    "sed -i s/a/b/ MODULE.bazel",
    "grep bazel_dep x",
    "install libbazel.so",
    "make",
]


@pytest.fixture(scope="module")
def shim(tmp_path_factory):
    where = tmp_path_factory.mktemp("shim")
    (where / "real").write_text('#!/bin/sh\nfor a in "$@"; do printf "%s\\0" "$a"; done\n')
    (where / "real").chmod(0o755)
    (where / "census.json").write_text(json.dumps({ELEMENT: False}))
    write_bwrap_shim(str(where))
    return where


def _argv(shim, command, policy="auto", spine=SPINE, kinds=None):
    env = {name: value for name, value in os.environ.items() if not name.startswith("BST_TRACE_")}
    env |= {
        "BST_TRACE_REAL_BWRAP": str(shim / "real"),
        "BST_TRACE_BIND_SRC": str(shim),
        "BST_TRACE_BIND_DST": "/tmp/.bst-native-trace",
        "BST_TRACE_PRELOAD_SO": "/tmp/.bst-native-trace/hook.so",
        "BST_TRACE_LOG_DST": "/tmp/.bst-native-trace/trace.log",
    }
    if spine:
        env["BST_TRACE_SPINE"] = spine
    if policy:
        env |= {"BST_TRACE_SPINE_POLICY": policy, "BST_TRACE_SPINE_CENSUS": str(shim / "census.json")}
    if kinds:
        env["BST_TRACE_ELEMENT_KINDS"] = str(kinds)
    argv = [str(shim / "bwrap"), *REAL_BWRAP_ARGV[:-1], command]
    done = subprocess.run(argv, env=env, capture_output=True, text=True, timeout=30, check=True)
    return done.stdout.split("\0")[:-1]


@pytest.mark.parametrize("line", RUNS)
def test_a_command_that_runs_bazel_is_traced(shim, line):
    command = BATCH.format(line)
    assert _argv(shim, command)[-6:] == [SPINE, "--", "sh", "-c", "-e", command]


@pytest.mark.parametrize("line", DOES_NOT)
def test_a_word_that_only_looks_like_it_is_not(shim, line):
    assert SPINE not in _argv(shim, BATCH.format(line))


def test_the_plugins_kind_is_enough(shim, tmp_path):
    kinds = tmp_path / "kinds.json"
    kinds.write_text(json.dumps({ELEMENT: "bazel_build"}))
    assert SPINE in _argv(shim, "./build.sh", kinds=kinds)
    assert SPINE not in _argv(shim, "./build.sh")


def test_off_and_on_are_what_they_were(shim):
    assert SPINE not in _argv(shim, RUNS[0], policy=None, spine=None)
    assert SPINE in _argv(shim, "make", policy=None)


def test_the_census_line_does_not_call_the_spine_unneeded(tmp_path):
    (tmp_path / "project.conf").write_text("name: p\nmin-version: 2.0\nelement-path: .\n")
    (tmp_path / "a.bst").write_text("kind: manual\n")
    assert "not needed" in format_census_coverage(str(tmp_path), {"a.bst": False})
    (tmp_path / "a.bst").write_text("kind: bazel_build\n")
    assert "not needed" not in format_census_coverage(str(tmp_path), {"a.bst": False})

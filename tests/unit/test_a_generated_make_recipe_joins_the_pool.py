"""UX-2334: a generated make recipe takes its width from MAKEFLAGS, so bga's shim injects the pool's auth into it."""

import re

import pytest

from tools.jobserver import shim_policy
from tools.vcpu import topology

AUTH = "--jobserver-auth=fifo:/tmp/pool"


def _recipe(tmp_path, bs, **over):
    topo = topology.build({"family": "wide", "width": 2, "units": "2", "build_system": bs, **over}, 1, "unstaged")
    root = topology.write(topo, tmp_path)
    return [(root / "elements" / el["name"]).read_text() for el in topo["elements"]]


def _setenv(recipe: str) -> list:
    """The `--setenv` pairs BuildStream composes from the recipe's `environment:` (one level, as written)."""
    block = re.search(r"^environment:\n((?:  .+\n)+)", recipe, re.M)
    pairs = [line.strip().split(": ", 1) for line in block[1].splitlines()] if block else []
    return [w for name, value in pairs for w in ("--setenv", name, value.replace("%{max-jobs}", "13"))]


@pytest.mark.parametrize("bs", ["make", "cmake-make"])
def test_the_shim_injects_the_pool_into_a_make_recipe(tmp_path, bs):
    for recipe in _recipe(tmp_path, bs):
        commands = [line for line in recipe.splitlines() if line.startswith("  - ")]
        assert not any(re.search(r"(^|\s)-j", c) for c in commands if "make" in c or "--build" in c), commands
        promise = shim_policy.recipe_promise(_setenv(recipe))
        env, _unset, policy = shim_policy.kind_job_env("manual", AUTH, jobs_present=promise)
        assert (promise, policy, env) == ("MAKEFLAGS", "make", [("MAKEFLAGS", AUTH)])


def test_a_not_parallel_element_stays_pinned(tmp_path):
    for recipe in _recipe(tmp_path, "make", notparallel=1):
        assert "MAKEFLAGS: -j1" in recipe

"""UX-2331: every command a generated recipe runs is a tool the staged toolchain has; it has no coreutils."""

import pytest

from tools.vcpu import topology

STAGED = {"cmake", "make", "ninja"}  # examples/05's usr/bin carries these and no mkdir, cp or install


@pytest.mark.parametrize("family", topology.FAMILIES)
@pytest.mark.parametrize("bs", topology.BUILD_SYSTEMS)
def test_each_recipe_command_starts_with_a_staged_tool(family, bs, tmp_path):
    topo = topology.build({"family": family, "build_system": bs}, 1, "unstaged")
    root = topology.write(topo, tmp_path)
    for el in topo["elements"]:
        text = (root / "elements" / el["name"]).read_text()
        commands = [line.strip()[2:] for line in text.splitlines() if line.startswith("  - ")]
        assert commands, el["name"]
        assert {c.split()[0] for c in commands} <= STAGED, (el["name"], commands)

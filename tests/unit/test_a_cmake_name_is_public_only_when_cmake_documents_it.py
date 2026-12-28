"""UX-2717: a `CMAKE_*` macro keeps its name in an anonymized command line only when CMake documents the variable."""

import pytest

from bga import anonymize, cmake_names

KEY = bytes(range(32))
DOCUMENTED = [
    "CMAKE_BUILD_TYPE",
    "CMAKE_INSTALL_PREFIX",
    "CMAKE_CXX_FLAGS",
    "CMAKE_CXX_FLAGS_RELEASE",
    "CMAKE_Fortran_COMPILER_LAUNCHER",
    "CMAKE_EXE_LINKER_FLAGS_RELWITHDEBINFO",
    "CMAKE_POLICY_DEFAULT_CMP0077",
    "CMAKE_EXPORT_COMPILE_COMMANDS",
    "CMAKE_INSTALL_LIBDIR",
    "CMAKE_CUDA_FLAGS",
    "CMAKE_REQUIRED_FLAGS",
]
#: A project's own, one that starts with a documented name, and one with a build type or a language of the project's.
OWN = [
    "CMAKE_ACMECORP_LICENSE_SERVER",
    "CMAKE_CXX_FLAGS_ACMECORP",
    "CMAKE_ACMELANG_FLAGS",
    "CMAKE_INSTALL_ACMEDIR",
    "CMAKE_POLICY_DEFAULT_CMPACME",
    "CMAKE_BUILD_TYPE_ACMECORP",
    "CMAKE_PROJECT_ACMECORP_INCLUDE",
]


def _word(name, tmp_path):
    pmap = anonymize.PseudonymMap(str(tmp_path / "map.json"))
    return anonymize.rebuild_command(f"cmake -D{name}=ON -D{name}:BOOL=ON", KEY, pmap, frozenset({"cmake"}))


@pytest.mark.parametrize("name", DOCUMENTED)
def test_a_documented_name_stays(name, tmp_path):
    out = _word(name, tmp_path)
    assert f"-D{name}=" in out and f"-D{name}:BOOL=" in out


@pytest.mark.parametrize("name", OWN)
def test_a_projects_own_name_is_a_pseudonym(name, tmp_path):
    out = _word(name, tmp_path)
    assert name not in out and "ACME" not in out and out.count("-Dm-") == 2


def test_no_pattern_takes_a_part_the_project_picks():
    assert "<" not in cmake_names.DOCUMENTED.pattern
    assert not cmake_names.DOCUMENTED.fullmatch("CMAKE_")

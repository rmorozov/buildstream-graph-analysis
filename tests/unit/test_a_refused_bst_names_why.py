"""UX-2200: `--bst-patch` refuses a wrapper naming what it read and the remedy, never a wrong reason.

A `bst` that is not pip's console script is refused by `bst_patch.launch`; any other name by the tracer's
`bst_patch_refusal`. Each says what the file is (a shell script, a bash script, an ELF binary), resolved the way
`launch` resolves it, and ends "name the venv's bin/bst after --".
"""

import os

import pytest

from tools import bst_native_build_tracer as tracer
from tools.jobserver import bst_patch

REMEDY = "name the venv's bin/bst after --"
SHELLS = [
    pytest.param("#!/bin/sh\nexec real-bst \"$@\"\n", "a shell script (#!/bin/sh)", id="sh"),
    pytest.param("#!/bin/sh", "a shell script (#!/bin/sh)", id="one-line sh"),
    pytest.param("#!/bin/bash\nexec real-bst \"$@\"\n", "a bash script", id="bash"),
    pytest.param("#! /nix/store/abc-bash-5.2/bin/bash -e\nexec real-bst\n", "a bash script", id="nix bash -e"),
    pytest.param("#!/usr/bin/env bash\nexec real-bst\n", "a bash script", id="env bash"),
    pytest.param("#!/usr/bin/env -S bash -e\nexec real-bst\n", "a bash script", id="env -S bash -e"),
    pytest.param("#!/usr/bin/env -u FOO bash\nexec real-bst\n", "a bash script", id="env -u NAME bash"),
    pytest.param("#!/usr/bin/env -C /tmp bash\nexec real-bst\n", "a bash script", id="env -C dir bash"),
    pytest.param("#!/usr/bin/env FOO=1 bash\nexec real-bst\n", "a bash script", id="env NAME=VALUE bash"),
    pytest.param("#!/usr/bin/env\nexec real-bst\n", "env with no program", id="env alone"),
    pytest.param("#!/bin/sh\r\nexec real-bst\r\n", "ends in CRLF", id="CRLF"),
]


def _file(path, text, mode=0o755):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(text.encode())
    path.chmod(mode)
    return path


def _wrapper_refusal(cmd, cwd):
    return tracer.bst_patch_refusal(True, "dynamic", None, cmd, str(cwd))


def _no_wrong_reason(text):
    assert "not an executable path" not in text and "shell or wrapper" not in text


@pytest.mark.parametrize("text,kind", SHELLS)
def test_a_wrapper_named_bst_names_what_it_is_and_the_remedy(tmp_path, text, kind):
    script = _file(tmp_path / "venv" / "bst", text)
    with pytest.raises(bst_patch.Refused) as refused:
        bst_patch.launch(["bst", "build", "t.bst"], {"PATH": str(script.parent)})
    line = str(refused.value)
    assert kind in line and REMEDY in line and str(script) in line
    _no_wrong_reason(line)


@pytest.mark.parametrize("text,kind", SHELLS)
def test_a_wrapper_under_another_name_names_what_it_is_and_the_remedy(tmp_path, text, kind):
    _file(tmp_path / "build.sh", text)
    line = _wrapper_refusal(["./build.sh", "t.bst"], tmp_path)
    assert kind in line and REMEDY in line and "needs `bst` itself" in line and line.endswith("nothing was captured")
    _no_wrong_reason(line)


def test_an_env_shebang_with_no_program_is_not_called_an_env_script(tmp_path):
    _file(tmp_path / "build.sh", "#!/usr/bin/env\n")
    assert "a env script" not in _wrapper_refusal(["./build.sh"], tmp_path)


def test_a_trampoline_whose_python_is_gone_keeps_its_own_reason(tmp_path):
    body = "'''exec' /nowhere/python3 \"$0\" \"$@\"\n' '''\nfrom buildstream._frontend import cli\n"
    script = _file(tmp_path / "venv" / "bst", "#!/bin/sh\n" + body)
    with pytest.raises(bst_patch.Refused, match="its interpreter is not an executable path"):
        bst_patch.launch(["bst"], {"PATH": str(script.parent)})


def test_an_elf_wrapper_is_named_an_elf_binary(tmp_path):
    elf = tmp_path / "build.sh"
    elf.write_bytes(b"\x7fELF\x02\x01\x01" + bytes(64))
    elf.chmod(0o755)
    assert "an ELF binary" in _wrapper_refusal(["./build.sh"], tmp_path)


def test_a_relative_wrapper_is_read_in_the_projects_directory_not_the_processs(tmp_path, monkeypatch):
    _file(tmp_path / "proj" / "build.sh", "#!/bin/bash\n")
    (tmp_path / "elsewhere").mkdir()
    monkeypatch.chdir(tmp_path / "elsewhere")
    assert "a bash script" in _wrapper_refusal(["./build.sh"], tmp_path / "proj")


def test_a_wrapper_on_path_is_found_there(tmp_path, monkeypatch):
    _file(tmp_path / "tools" / "build.sh", "#!/bin/sh\n")
    monkeypatch.setenv("PATH", str(tmp_path / "tools"))
    line = _wrapper_refusal(["build.sh", "t.bst"], tmp_path)
    assert str(tmp_path / "tools" / "build.sh") in line and "a shell script (#!/bin/sh)" in line


def test_a_misspelt_wrapper_is_not_found_not_traced(tmp_path, monkeypatch):
    monkeypatch.setenv("PATH", "/usr/bin")
    for cmd, said in ((["./buid.sh"], "`./buid.sh` was not found"), (["buid.sh"], "`buid.sh` was not found on PATH")):
        line = _wrapper_refusal(cmd, tmp_path)
        assert said in line and REMEDY in line


def test_a_dangling_symlink_is_named_dangling_not_a_non_regular_file(tmp_path):
    (tmp_path / "build.sh").symlink_to(tmp_path / "gone")
    line = _wrapper_refusal(["./build.sh"], tmp_path)
    assert "dangling symlink" in line and "not a regular file" not in line and REMEDY in line


@pytest.mark.timeout(10)
def test_a_fifo_a_directory_and_a_plain_file_each_get_their_own_reason(tmp_path):
    os.mkfifo(tmp_path / "fifo.sh", 0o755)
    (tmp_path / "dir.sh").mkdir()
    _file(tmp_path / "plain.sh", "#!/bin/sh\n", mode=0o644)
    for name, said in (
        ("fifo.sh", "not a regular file"),
        ("dir.sh", "not a regular file"),
        ("plain.sh", "is not executable"),
    ):
        line = _wrapper_refusal([f"./{name}"], tmp_path)
        assert said in line and REMEDY in line
        assert "a shell script" not in line


def test_the_tracer_refuses_a_wrapper_end_to_end_with_the_remedy(tmp_path, capsys):
    _file(tmp_path / "build.sh", "#!/bin/sh\n")
    code = tracer.main(
        [
            "run",
            "--jobserver",
            "4",
            "--bst-patch",
            "jobserver",
            str(tmp_path),
            str(tmp_path / "o.json"),
            "--",
            "./build.sh",
            "t.bst",
        ]
    )
    err = capsys.readouterr().err
    assert code == 2 and "a shell script (#!/bin/sh)" in err and REMEDY in err

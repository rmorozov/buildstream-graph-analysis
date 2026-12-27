"""UX-3182: bst builds an element here beside a farm, the farm has the tree its compiles name, and a farm's fault is
never the element's own; and with no `--jobserver-farm`, or no farm in bst's configuration, nothing of it acts."""

import json
import os
import sys
import types

import pytest

from tests.unit.test_bwrap_shim import _argv_with_jobs
from tests.unit.test_the_bst_patch_refuses_moved_code import _digests, _run, _stub, launcher  # noqa: F401
from tools import bst_native_build_tracer as tracer
from tools import cache_servers
from tools.jobserver import bst_farm, bst_patch
from tools.jobserver.ledger import farm_line, summarize_farm
from tools.native_trace.bwrap_shim import build_shim_argv, extract_element_name

TREE, LINK = "a" * 64, "b" * 64


class SandboxError(Exception):
    def __init__(self, message, detail=None):
        super().__init__(message)
        self.detail = detail


class SandboxUnavailableError(Exception):
    pass


class Digest:
    def __init__(self, hash, size_bytes):
        self.hash, self.size_bytes = hash, size_bytes


class Bst:
    """The modules of bst that `install` wraps; the farm's side of the CAS is `lacks` and `error`."""

    def __init__(self, tmp, monkeypatch, farm=("exec", "action"), dummy=None, listening=True):
        self.routed, self.asked, self.ran = [], [], []
        self.lacks, self.error, self.exit, self.during = [], None, 0, lambda: None
        self.ledger, self.pipe = tmp / "ledger", tmp / "farm"
        self.ledger.touch()
        os.mkfifo(self.pipe)
        self.fd = os.open(self.pipe, os.O_RDWR | os.O_NONBLOCK)
        if listening:
            (tmp / "lend.sock").touch()
        bst = self

        class Context:
            platform = types.SimpleNamespace(_use_dummy_sandbox=bool(dummy), _use_dummy_sandbox_reason=dummy)
            remote_execution_specs = None

            def initialize_remotes(self):
                self.remote_execution_specs = types.SimpleNamespace(
                    exec_spec="exec" in farm or None, action_spec="action" in farm or None
                )

            def get_cascache(self):
                return bst

        class Element:
            name, BST_RUN_COMMANDS = "a.bst", True

            def __init__(self, context):
                self.context, self.__build_result = context, None

            def __set_build_result(self, success, description, detail=None):
                self.__build_result = (success, description, detail)

            def _get_build_result(self):
                return self.__build_result

            def fail(self, description, detail=None):
                self.__set_build_result(success=False, description=description, detail=detail)

            def succeed(self):
                self.__set_build_result(success=True, description="succeeded")

            def load(self, result):  # as bst reads a cached one
                self.__build_result = result

            def _get_context(self):
                return self.context

            def _get_full_name(self):
                return self.name

            def __sandbox(self, stdout=None, stderr=None, config=None, allow_remote=True):
                bst.routed.append(allow_remote)

            def assemble(self, config):
                self.__sandbox(config=config)

            def shell(self):
                self.__sandbox(allow_remote=False)

        class SandboxBuildBoxRun:
            re_remote, socket = "farm", "/casd"

            def __init__(self, context):
                self.context = context

            @staticmethod
            def check_sandbox_config(config):
                if config.build_arch != "x86-64":
                    raise SandboxUnavailableError(f"{config.build_arch} is not a compatible ISA")

            def _get_context(self):
                return self.context

            def _get_config(self):
                return types.SimpleNamespace(remote_apis_socket_path=self.socket)

            def _get_element_name(self):
                return "a.bst"

            def _execute_action(self, action, flags):
                bst.ran.append((action, flags))
                bst.during()
                return types.SimpleNamespace(exit_code=bst.exit)

        class Command:
            @staticmethod
            def FromString(data):
                said = json.loads(data)
                pairs = [types.SimpleNamespace(name=name, value=value) for name, value in said["env"].items()]
                return types.SimpleNamespace(environment_variables=pairs, working_directory=said["cwd"])

        self.command = tmp / "command"
        self.environ(RECC_REMOTE_PLATFORM_chrootRootDigest=f"{TREE}/100")
        made = {
            "element": {"Element": Element},
            "_context": {"Context": Context},
            "sandbox._sandboxbuildboxrun": {"SandboxBuildBoxRun": SandboxBuildBoxRun},
            "_exceptions": {"SandboxError": SandboxError, "SandboxUnavailableError": SandboxUnavailableError},
            "_protos.build.bazel.remote.execution.v2.remote_execution_pb2": {"Command": Command, "Digest": Digest},
        }
        for name, holds in made.items():
            parts = ["buildstream", *name.split(".")]
            for depth in range(1, len(parts)):
                monkeypatch.setitem(sys.modules, ".".join(parts[:depth]), types.ModuleType(parts[depth - 1]))
            module = types.ModuleType(name)
            vars(module).update(holds)
            monkeypatch.setitem(sys.modules, ".".join(parts), module)
        bst_farm.install(str(self.pipe), str(tmp / "jobserver"), str(self.ledger))
        self.context = Context()
        self.context.initialize_remotes()
        self.element, self.sandbox = Element(self.context), SandboxBuildBoxRun(self.context)

    def environ(self, cwd="buildstream/project/a.bst", **env):
        self.command.write_text(json.dumps({"env": env, "cwd": cwd}))

    def objpath(self, digest):
        assert digest == "command-digest"
        return self.command

    def missing_blobs_for_directory(self, digest, *, remote):
        self.asked.append((digest.hash, digest.size_bytes, remote))
        if self.error:
            raise self.error
        yield from self.lacks

    def execute(self):
        return self.sandbox._execute_action(types.SimpleNamespace(command_digest="command-digest"), 0)

    def consented(self):
        try:
            return os.read(self.fd, 8)
        except BlockingIOError:
            return b""

    def rows(self):
        return [json.loads(line) for line in self.ledger.read_text().splitlines() if line]


def config(arch="x86-64"):
    return types.SimpleNamespace(build_arch=arch)


def test_an_element_is_built_here_and_one_byte_says_there_is_a_farm(tmp_path, monkeypatch):
    bst = Bst(tmp_path, monkeypatch)
    bst.context.initialize_remotes()
    assert bst.consented() == b"F", "once"
    bst.element.assemble(config())
    assert bst.routed == [False] and not bst.rows()
    assert bst.execute().exit_code == bst.execute().exit_code == 0
    assert [(row["event"], row["element"], row["root"]) for row in bst.rows()] == [("farm_here", "a.bst", "a.bst")]


@pytest.mark.parametrize(
    "cwd",
    [
        "buildstream/project/a.bst",
        "buildstream/project/deep/a.bst",
        "buildstream-build",  # one root for every element
        "buildstream/project/a.bst/sub",  # `command-subdir`
        "src/sub",
        "",
    ],
)
def test_the_row_carries_the_name_a_client_of_that_directory_gives(tmp_path, monkeypatch, cwd):
    bst = Bst(tmp_path, monkeypatch)
    bst.environ(cwd=cwd)
    bst.execute()
    [row] = bst.rows()
    assert (row["element"], row["root"]) == ("a.bst", extract_element_name(["--dir", f"/{cwd}"]) or "")


def test_the_socket_is_there_before_the_first_sandbox_is(tmp_path, monkeypatch):
    """The shim looks for it as a sandbox starts, so the hook waits for the lender's tick."""
    late = []

    def sleep(_seconds):
        late.append(1)
        if len(late) == 3:
            (tmp_path / "lend.sock").touch()

    monkeypatch.setattr(bst_farm.time, "sleep", sleep)
    Bst(tmp_path, monkeypatch, listening=False)
    assert len(late) == 3


@pytest.mark.parametrize(("dummy", "arch"), [(None, "aarch64"), ("no bubblewrap", "x86-64")])
def test_an_element_this_host_cannot_build_goes_whole_and_is_named(tmp_path, monkeypatch, dummy, arch):
    """Attack 5."""
    bst = Bst(tmp_path, monkeypatch, dummy=dummy)
    bst.element.assemble(config(arch))
    assert bst.routed == [True]
    [row] = bst.rows()
    assert row["event"] == "farm_whole" and (dummy or arch) in row["why"]


@pytest.mark.parametrize("farm", [(), ("exec",), ("action",)])
def test_without_both_services_the_hooks_are_stock(tmp_path, monkeypatch, farm, capsys):
    """Attacks 26 and 27: no byte, so the lender never listens."""
    bst = Bst(tmp_path, monkeypatch, farm=farm)
    bst.element.assemble(config())
    bst.exit = 1
    assert bst.execute().exit_code == 1
    assert (bst.consented(), bst.routed, bst.asked, bst.rows()) == (b"", [True], [], [])
    assert capsys.readouterr().err.count("--jobserver-farm does nothing") == 1


def test_a_sandbox_that_asked_to_stay_here_is_left_alone(tmp_path, monkeypatch):
    bst = Bst(tmp_path, monkeypatch)
    bst.element.shell()
    assert bst.routed == [False] and not bst.rows()


def test_each_tree_a_compile_names_is_sent_before_the_element_runs(tmp_path, monkeypatch):
    """Attacks 15 and 34: three prefixes, once a digest, and nothing that is not one."""
    bst = Bst(tmp_path, monkeypatch)
    bst.environ(
        RECC_REMOTE_PLATFORM_chrootRootDigest=f"{TREE}/100",
        RECC_COMPILE_REMOTE_PLATFORM_chrootRootDigest=f"{TREE}/100",
        RECC_LINK_REMOTE_PLATFORM_chrootRootDigest=f"{LINK}/7",
        RECC_REMOTE_PLATFORM_OSFamily="linux",
        OTHER_REMOTE_PLATFORM_x=f"{'c' * 64}/1",
    )
    bst.during = lambda: bst.asked.append("ran")
    assert bst.execute().exit_code == 0
    assert bst.asked == [(TREE, 100, "farm"), (LINK, 7, "farm"), "ran"]


@pytest.mark.parametrize("lacks", ["socket", "re_remote"])
def test_a_sandbox_with_no_way_to_the_farm_sends_nothing_and_fails_as_stock(tmp_path, monkeypatch, lacks):
    bst = Bst(tmp_path, monkeypatch)
    setattr(bst.sandbox, lacks, None)
    bst.exit = 1
    assert bst.execute().exit_code == 1 and not bst.asked


@pytest.mark.parametrize("how", ["missing", "remote error"])
def test_a_tree_the_farm_did_not_take_is_the_farms_error(tmp_path, monkeypatch, how):
    bst = Bst(tmp_path, monkeypatch)
    if how == "missing":
        bst.lacks = ["blob"]
    else:
        bst.error = RuntimeError("UNAVAILABLE")
    with pytest.raises(SandboxError, match="lacks 1 blobs" if how == "missing" else "UNAVAILABLE"):
        bst.execute()
    assert not bst.ran


@pytest.mark.parametrize(
    ("said", "words"),
    [
        ("a.bst", "a compile sent to the farm failed under build root /buildstream/project/a.bst"),
        ("other.bst", "not kept in the cache, because this build's compiles go to a farm"),
        (None, "not kept in the cache, because this build's compiles go to a farm"),  # no wrapper, or its row lost
    ],
)
def test_no_failure_of_an_element_that_may_use_the_farm_is_kept(tmp_path, monkeypatch, said, words):
    """Attack 28: bst caches an element's failure and never a `SandboxError`; what a sandbox says is only words."""
    bst = Bst(tmp_path, monkeypatch)
    bst.exit = 2
    fault = json.dumps({"event": "farm_fault", "element": said}) + "\n"
    bst.ledger.write_text(json.dumps({"event": "farm_fault", "element": "a.bst"}) + "\n")  # an earlier run's

    def during():
        with open(bst.ledger, "a") as handle:
            handle.write(fault if said else "")

    bst.during = during
    assert bst.execute().exit_code == 2, "the plugin reads its exit code as under stock bst"
    bst.environ(cwd="elsewhere")
    bst.during = lambda: None
    bst.execute()
    with pytest.raises(SandboxError) as raised:
        bst.element.fail("Command failed", detail="the element's own")
    assert str(raised.value) == f"Command failed; {words}", "stock's own words first"
    assert raised.value.detail == "the element's own" and bst.element._get_build_result() is None


@pytest.mark.parametrize("why", ["success", "read", "no command", "a retry", "no socket", "whole"])
def test_what_is_not_such_a_failure_is_recorded_as_stock_does(tmp_path, monkeypatch, why):
    bst = Bst(tmp_path, monkeypatch, dummy="no bubblewrap" if why == "whole" else None)
    bst.exit = 1
    if why == "no socket":
        bst.sandbox.socket = None
    if why == "whole":
        bst.element.assemble(config())
    elif why != "no command":
        assert bst.execute().exit_code == 1
    if why == "a retry":  # its next sandbox has run nothing yet
        bst.element.assemble(config())
    if why == "read":
        bst.element.load((False, "Command failed", None))
    elif why == "success":  # a plugin that goes on after a command that failed
        bst.element.succeed()
    else:
        bst.element.fail("Command failed")
    assert bst.element._get_build_result() == (
        (True, "succeeded", None) if why == "success" else (False, "Command failed", None)
    )


# The digest table


def test_the_farms_table_has_a_row_an_object_and_none_of_the_patchs_own():
    assert set(bst_farm.OBJECTS) == set(bst_farm.DIGESTS)
    assert not set(bst_farm.OBJECTS) & set(bst_patch.OBJECTS)
    assert all(len(digest) == 64 for digests in bst_farm.DIGESTS.values() for digest in digests)


@pytest.mark.parametrize("mode", ["check", "jobserver"])
@pytest.mark.parametrize("farm", ["", "/x/farm"])
def test_a_source_the_farm_hooks_moved_refuses_no_build_without_a_farm(tmp_path, launcher, mode, farm):  # noqa: F811
    """Attack 31: the stub has none of the farm's objects."""
    stub = _stub(tmp_path / "ok")
    (launcher.parent / "bst_farm.py").write_text(open(bst_farm.__file__).read())
    done, result = _run(launcher, stub, _digests(launcher, stub), mode=mode, extra={"BGA_BST_PATCH_FARM": farm})
    if farm:
        assert result["rc"] == 2 and "refused: Element.__sandbox unreadable" in done.stderr
    else:
        assert result["rc"] == 0 and "29 hooked sources matched" in done.stderr


FARM = '''
import os
OBJECTS, DIGESTS = {}, {}


def install(*args):
    print("farm installed", *args, "left" if "BGA_BST_PATCH_FARM" in os.environ else "popped")
'''


@pytest.mark.parametrize("farm", ["", "/x/farm"])
def test_the_farms_hooks_are_installed_with_the_flag_alone(tmp_path, launcher, farm):  # noqa: F811
    stub = _stub(tmp_path / "ok")
    (launcher.parent / "bst_farm.py").write_text(FARM)
    done, result = _run(launcher, stub, _digests(launcher, stub), extra={"BGA_BST_PATCH_FARM": farm})
    assert result["rc"] == 0, done.stderr
    assert ("farm installed" in done.stdout) is bool(farm)
    assert not farm or f"farm installed /x/farm {tmp_path / 'vault'} L popped" in done.stdout


@pytest.mark.parametrize("farm", [False, True])
def test_the_check_asks_for_the_farms_objects_with_the_flag_alone(monkeypatch, farm):
    seen = []
    monkeypatch.setattr(bst_patch, "launch", lambda cmd, env, cwd: [sys.executable, "x", *cmd[1:]])

    def run(argv, **kwargs):
        seen.append(kwargs["env"].get("BGA_BST_PATCH_FARM"))
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    monkeypatch.setattr(bst_patch.subprocess, "run", run)
    bst_patch.preflight(["bst"], {"BGA_BST_PATCH_FARM": "inherited"}, ".", farm=farm)
    assert seen == ["check" if farm else None]


# The sandbox


def _sandbox(bind, *env):
    """The variables the last word sets, and the mounts, of a joined sandbox."""
    argv = build_shim_argv(
        real_bwrap="/usr/bin/bwrap",
        bst_args=[*env, *_argv_with_jobs("-j4")],
        bind_src=str(bind),
        bind_dst="/b",
        preload_so="/b/hook.so",
        trace_log="/b/trace.log",
        jobserver_fd=0,
        project_max_jobs=4,
        element_kind="make",
        wrapper_dir="/repo/client/wrappers",
    )
    sets = {argv[at + 1]: argv[at + 2] for at, word in enumerate(argv) if word == "--setenv"}
    return argv, sets


def test_the_wrapper_is_first_on_the_path_while_the_lender_listens(tmp_path):
    (tmp_path / "lend.sock").touch()
    argv, sets = _sandbox(tmp_path, "--setenv", "RECC_SERVER", "unix:/casd")
    assert "/repo/client/farm" in argv and argv[argv.index("/repo/client/farm") + 1] == "/b/farm"
    before = _sandbox(tmp_path / "none", "--setenv", "RECC_SERVER", "unix:/casd")[1]["PATH"]
    assert sets["PATH"] == f"/b/farm:{before}"
    assert (sets["BGA_TOKEN"], sets["BGA_LEND"]) == ("/b/bga-token", "/b/lend.sock")


@pytest.mark.parametrize(("socket", "recc"), [(False, True), (True, False)])
def test_a_sandbox_with_no_farm_or_no_recc_is_what_it_was(tmp_path, socket, recc):
    env = ["--setenv", "RECC_SERVER", "unix:/casd"] if recc else []
    if socket:
        (tmp_path / "lend.sock").touch()
    argv, sets = _sandbox(tmp_path, *env)
    assert "BGA_LEND" not in sets and "/repo/client/farm" not in argv and "/farm" not in sets["PATH"]


# The flag

SERVICES = {
    "execution-service": "http://farm:1",
    "action-cache-service": "http://farm:1",
    "storage-service": "http://farm:1",
}


def _conf(tmp_path, monkeypatch, *names):
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path))
    lines = "".join(f"  {name}: {{url: '{SERVICES[name]}'}}\n" for name in names)
    (tmp_path / "buildstream.conf").write_text(f"remote-execution:\n{lines}" if names else "{}\n")


@pytest.mark.parametrize("names", [(), ("execution-service",), ("action-cache-service", "storage-service")])
def test_a_flag_with_no_farm_to_use_is_said_once_and_dropped(tmp_path, monkeypatch, capsys, names):
    _conf(tmp_path, monkeypatch, *names)
    asked = []
    monkeypatch.setattr(tracer, "bst_patch_refusal", lambda *_: None)
    monkeypatch.setattr(tracer, "bst_patch_preflight", lambda *_, farm=False: asked.append(farm) or (["bst"], "2.8.2"))
    ran = {}

    def stop(*_, **kwargs):
        ran.update(kwargs)
        raise SystemExit(7)

    monkeypatch.setattr(tracer, "run_traced_build", stop)
    argv = ["run", "--jobserver", "4", "--bst-patch", "jobserver", "--jobserver-farm", "24"]
    with pytest.raises(SystemExit):
        tracer.main([*argv, str(tmp_path), str(tmp_path / "out.json"), "--", "bst", "build", "a.bst"])
    err = capsys.readouterr().err
    assert err.count("--jobserver-farm does nothing") == 1, err
    assert asked == [False] and ran["jobserver_farm"] is None


def test_a_configuration_with_both_services_is_a_farm(tmp_path, monkeypatch):
    _conf(tmp_path, monkeypatch, *SERVICES)
    assert cache_servers.no_farm(str(tmp_path), ["bst", "build", "a.bst"]) is None


def test_the_pool_is_given_the_farms_width(tmp_path, monkeypatch):
    for name in ("compile_hook", "compile_token", "compile_jsgate", "probe_bwrap_shim"):
        monkeypatch.setattr(tracer, name, lambda _: None)
    monkeypatch.setattr(tracer, "install_bwrap_shim", lambda _: "/usr/bin/bwrap")
    monkeypatch.setattr(tracer, "write_bwrap_shim", lambda where: os.path.join(where, "bwrap"))

    def pool(spec, **_):
        raise SystemExit(f"farm {spec.farm}")

    monkeypatch.setattr(tracer, "Pool", pool)
    for farm in (None, 7):
        with pytest.raises(SystemExit, match=f"^farm {farm}$"):
            tracer.run_traced_build(
                str(tmp_path), ["bst", "build", "a.bst"], str(tmp_path / "t"), jobserver=4, jobserver_farm=farm
            )


def test_a_capture_says_what_its_farm_did(tmp_path, monkeypatch, capsys):
    _conf(tmp_path, monkeypatch, *SERVICES)
    rows = [{"event": "farm_here", "element": "a.bst", "root": "a.bst"}, {"event": "final", "loans": 0, "extra": 0}]

    def build(*_, **kwargs):
        with open(kwargs["jobserver_ledger_path"], "w") as handle:
            handle.write("".join(json.dumps(row) + "\n" for row in rows))
        return 0

    monkeypatch.setattr(tracer, "bst_patch_refusal", lambda *_: None)
    monkeypatch.setattr(tracer, "bst_patch_preflight", lambda *_, farm=False: (["bst"], "2.8.2"))
    monkeypatch.setattr(tracer, "read_jobserver_metadata_for_build", lambda *_: (8, None, None, {}, {}))
    monkeypatch.setattr(tracer, "run_traced_build", build)
    (tmp_path / "raw").touch()
    argv = ["run", "--raw-log", str(tmp_path / "raw"), "--jobserver", "4", "--jobserver-pool", "dynamic"]
    argv += ["--bst-patch", "jobserver", "--jobserver-farm", "24"]
    assert tracer.main([*argv, str(tmp_path), str(tmp_path / "out.json"), "--", "bst", "build", "a.bst"]) == 0
    assert "bga: farm: 0 compiles lent their token" in capsys.readouterr().err


def test_the_flag_needs_the_patch_and_a_count(tmp_path, capsys):
    where = [str(tmp_path), str(tmp_path / "o"), "--", "bst", "build", "a.bst"]
    assert tracer.main(["run", "--jobserver", "4", "--jobserver-farm", "24", *where]) == 2
    assert "--jobserver-farm needs --bst-patch jobserver" in capsys.readouterr().err
    for bad in ("0", "-1", "many", "65537"):
        with pytest.raises(SystemExit):
            tracer.main(["run", "--jobserver", "4", "--bst-patch", "jobserver", "--jobserver-farm", bad, *where])


# The report


def test_the_report_names_what_went_whole_and_what_lent_nothing(tmp_path):
    ledger = tmp_path / "ledger"
    rows = [
        {"event": "farm_here", "element": "sub.bst", "root": "a.bst"},
        {"event": "farm_here", "element": "sub.bst", "root": "a.bst/sub"},
        {"event": "farm_here", "element": "plain.bst", "root": "plain.bst"},
        {"event": "farm_whole", "element": "arm.bst", "why": "aarch64 is not a compatible ISA"},
        {"event": "lent", "loan": 1, "out": 1, "element": "a.bst"},
        {"event": "lent", "loan": 2, "out": 2, "element": "a.bst"},
        {"event": "returned", "loan": 1, "out": 1, "waited_s": 0.5},
        {"event": "farm_fault", "element": "a.bst"},
        {"event": "forgiven", "loan": 2, "out": 0, "waited_s": 1.25},
        {"event": "owed", "loan": 3, "out": 0},
        {"event": "final", "loans": 0, "extra": 1, "gone": 1},
    ]
    ledger.write_text("\n".join(map(json.dumps, rows)) + "\n")
    farm = summarize_farm(str(ledger))
    counts = {
        key: farm[key]
        for key in ("lent", "returned", "forgiven", "owed", "faults", "most_out", "waited_s", "extra_left", "gone_left")
    }
    assert list(counts.values()) == [2, 1, 1, 1, 1, 2, 1.75, 1, 1]
    assert farm["whole"] == [{"element": "arm.bst", "why": "aarch64 is not a compatible ISA"}]
    assert farm["lent_nothing"] == ["plain.bst"]
    line = farm_line({"farm": farm})
    assert (
        "arm.bst (aarch64" in line
        and "lent nothing: plain.bst" in line
        and "1 failed by the farm" in line
        and "1 owed" in line
    )


def test_a_ledger_of_a_build_without_a_farm_adds_no_key(tmp_path):
    ledger = tmp_path / "ledger"
    ledger.write_text(json.dumps({"event": "final", "vault": 3}) + "\n")
    assert summarize_farm(str(ledger)) is None and farm_line({"mode": "dynamic"}) is None and farm_line(None) is None
    assert summarize_farm(None) is None

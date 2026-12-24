"""UX-3182: under `--jobserver-farm`, bst builds each element here and its nested compiles go to the farm.

`install(consent, vault, ledger)` wraps four methods. `Context.initialize_remotes`, after which bst's farm is settled: with
both an execution-service and an action-cache-service one byte goes to bga's lender, and nothing below acts otherwise.
`Element.__sandbox`: `allow_remote=False` for an element the local sandbox can build; one it cannot goes whole, as in stock
bst. `SandboxBuildBoxRun._execute_action`: before an element with a `remote-apis-socket` runs, each tree a compile will
name as its root is walked against the farm, and casd uploads what the farm lacks as it answers (stock bst sends it
only for a whole element). `Element.__set_build_result`: a failure of such an element is raised there as `SandboxError`,
just before bst would cache it: a sandbox's own word is not enough to tell the farm's fault from the element's.

bst's own interpreter loads this file by path (`bst_patch.py`), stdlib only, Python 3.10, with the flag alone: a moved
source here refuses no build without a farm. The module body is imports and definitions.
"""

import contextlib
import functools
import importlib
import json
import os
import re
import sys
import time

#: label -> buildstream submodule:qualname, what the four hooks replace or read, beside `bst_patch.OBJECTS`.
OBJECTS = {
    "Element.__sandbox": "element:Element._Element__sandbox",
    "Element.__set_build_result": "element:Element._Element__set_build_result",
    "Element._assemble": "element:Element._assemble",
    "Context.initialize_remotes": "_context:Context.initialize_remotes",
    "RemoteExecutionSpec": "_remotespec:RemoteExecutionSpec",
    "RERemote": "sandbox._reremote:RERemote",
    "Platform.create_sandbox": "_platform.platform:Platform.create_sandbox",
    "SandboxBuildBoxRun.__init__": "sandbox._sandboxbuildboxrun:SandboxBuildBoxRun.__init__",
    "SandboxBuildBoxRun.check_sandbox_config": "sandbox._sandboxbuildboxrun:SandboxBuildBoxRun.check_sandbox_config",
    "SandboxBuildBoxRun._execute_action": "sandbox._sandboxbuildboxrun:SandboxBuildBoxRun._execute_action",
    "SandboxREAPI._run": "sandbox._sandboxreapi:SandboxREAPI._run",
    "CASCache.missing_blobs_for_directory": "_cas.cascache:CASCache.missing_blobs_for_directory",
    "CASCache.missing_blobs": "_cas.cascache:CASCache.missing_blobs",
    "CASCache.required_blobs_for_directory": "_cas.cascache:CASCache.required_blobs_for_directory",
}
#: label -> sha256 of inspect.getsource, as `bst_patch.DIGESTS`.
DIGESTS = {
    "Element.__sandbox": ("0de802eb7e582ee562f43d0ef4e69b3f0be744ada54b28e52e9b03e19242b318",),
    "Element.__set_build_result": ("b8faa3b6db09c3f2bf809cc5ac721dc1dd6f4274e2e2587fbc8cce96f6fcdd97",),
    "Element._assemble": ("659db29901365f828ea1887660b534a633fe2d4f5b9efbfa6e40b942611017dd",),
    "Context.initialize_remotes": ("885e124d11519a689536052ce14a0a2b1567a568ac6148c452c92af64d876a12",),
    "RemoteExecutionSpec": ("b46bc9d54dd210e7612ec265aa1cb211fd4692cacffd7b6ac5cf303e5575a9e5",),
    "RERemote": ("17da7af6a22282d1d19ac7d8b2a6ceb443f6408ce01f8135c04f036ae89dd082",),
    "Platform.create_sandbox": ("c49b619d498c9d6c5ff11e9d4e351054eb8af3b19bd5e7987a5d7cd06d9d8ad6",),
    "SandboxBuildBoxRun.__init__": ("8baba7963d14c39f0e8076a7042e12c1dca9a7144ce53285d31d136588cb1c49",),
    "SandboxBuildBoxRun.check_sandbox_config": ("e3597791e8f97e224177e1b4f524b7a7036107f48538ea65893cb299a5bb30e7",),
    "SandboxBuildBoxRun._execute_action": (
        "d58667dd777b4db110128b293d21e090b0b75aa6995e68a9922bda52fd8dbc0a",  # 2.8.0 and 2.8.1
        "e65470476b86d8e6a92f2b86fa30ecd900748215986c0f90208e387de6a4f223",
    ),
    "SandboxREAPI._run": ("cb5a2ef38b8cb6fb69d1fd67ed57ac24fabf265d4bed3e99f0da774880653c2a",),
    "CASCache.missing_blobs_for_directory": ("5481b057242c0f1dd36ce7e14785fafd3f89d58149d5bf6fe5c207e68912d742",),
    "CASCache.missing_blobs": ("0cb341466087e5c600848c8d0041d5de742445e0def8b9b4be88e0d902f3db2c",),
    "CASCache.required_blobs_for_directory": ("8dd1c9212ca1ee4daa9fc554b6514aabd224015e64e3408b56e9e942e57ca253",),
}
SOCKET = "lend.sock"
LISTEN_S = 5.0  # the lender opens its socket on its next tick, 0.25 s
_TREE = re.compile(r"RECC_(COMPILE_|LINK_)?REMOTE_PLATFORM_")
_DIGEST = re.compile(r"([0-9a-f]{64})/(\d+)")


def say(text):
    with contextlib.suppress(Exception):
        sys.stderr.write(f"bga: bst-farm: {text}\n")
        sys.stderr.flush()


def _append_row(path, row):
    r"""`\n{row}\n` in one write, as `bst_scheduler._append_row`; a row refused costs the row."""
    if not path:
        return
    data = b"\n" + json.dumps(row, separators=(",", ":")).encode("utf-8") + b"\n"
    with contextlib.suppress(OSError):
        fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_NOFOLLOW | os.O_NONBLOCK | os.O_CLOEXEC)
        try:
            os.write(fd, data)
        finally:
            os.close(fd)


def _size(path):
    try:
        return os.stat(path).st_size
    except (OSError, TypeError):
        return 0


def faulted(path, since, element):
    """Whether a client of `element` said, past `since` in the ledger, that the farm failed its compile. For words only."""
    try:
        with open(path, "rb") as handle:
            handle.seek(since)
            for line in handle:
                if b'"farm_fault"' in line:
                    with contextlib.suppress(ValueError):
                        row = json.loads(line)
                        if row.get("event") == "farm_fault" and row.get("element") == element:
                            return True
    except (OSError, TypeError):
        pass
    return False


def element_of(build_root):
    """The element's name as the bwrap shim reads it from the build root, which is what a client's row names."""
    parts = [part for part in build_root.split("/") if part]
    return "/".join(parts[2:]) if len(parts) >= 3 and parts[0] == "buildstream" else parts[-1] if parts else ""


def trees(variables):
    """The digests, once each, that the environment's `(name, value)` pairs name as a compile's root."""
    found = (_DIGEST.fullmatch(value) for name, value in variables if _TREE.match(name))
    return sorted({(match[1], int(match[2])) for match in found if match})


class Farm:
    """What the hooks share: whether bst has a farm, the lender's FIFO and socket, and the ledger."""

    def __init__(self, consent, vault, ledger):
        self.consent, self.socket, self.ledger = consent, os.path.join(os.path.dirname(vault), SOCKET), ledger
        self.asked = False
        self.said: set = set()
        self.ran: dict = {}  # element -> (the ledger's size before its first command that may use the farm, the directories)

    @staticmethod
    def of(context):
        """Without the action cache recc sends nothing to the farm, and without the farm there is none."""
        specs = context.remote_execution_specs
        return bool(specs and specs.exec_spec and specs.action_spec)

    def settle(self, context):
        """Once, as bst's remotes are known: the lender's byte, then its socket, which the sandboxes are given."""
        if self.asked:
            return
        self.asked = True
        if not self.of(context):
            say("--jobserver-farm does nothing: bst has no execution-service with an action-cache-service")
            return
        try:
            fd = os.open(self.consent, os.O_WRONLY | os.O_NONBLOCK | os.O_CLOEXEC)
            try:
                os.write(fd, b"F")
            finally:
                os.close(fd)
        except OSError as error:
            say(f"no token is lent while a farm compiles ({error})")
            return
        end = time.monotonic() + LISTEN_S
        while not os.path.exists(self.socket) and time.monotonic() < end:
            time.sleep(0.02)

    def whole(self, element, why):
        _append_row(self.ledger, {"event": "farm_whole", "why": why, "element": element, "t": time.time()})

    def here(self, element, root):
        """`element` runs a command here; `root` is what its clients call it in their own rows. Once a pair."""
        if (element, root) not in self.said:
            self.said.add((element, root))
            _append_row(self.ledger, {"event": "farm_here", "element": element, "root": root, "t": time.time()})

    def failed(self, since, directories):
        """Why nothing is kept of a failed element."""
        for directory in directories:
            if faulted(self.ledger, since, element_of(directory)):
                return f"a compile sent to the farm failed under build root /{directory.strip('/')}"
        return "not kept in the cache, because this build's compiles go to a farm"


def _refused(context, config, runner, unavailable):
    """Why the local sandbox cannot build `config`, or None."""
    platform = context.platform
    if platform._use_dummy_sandbox:
        return platform._use_dummy_sandbox_reason or "no local sandbox"
    try:
        runner.check_sandbox_config(config)
    except unavailable as error:
        return str(error)
    return None


def send_trees(cas, remote, digests, farm_error):
    """Each tree walked against the farm: casd uploads what is missing there as it is asked."""
    for digest in digests:
        tree = f"{digest.hash}/{digest.size_bytes}"
        try:
            missing = list(cas.missing_blobs_for_directory(digest, remote=remote))
        except Exception as error:
            raise farm_error(f"The farm was not given the tree {tree}: {error}") from error
        if missing:
            raise farm_error(f"The farm lacks {len(missing)} blobs of the tree {tree}, and did not take them")


def install(consent, vault, ledger):
    farm = Farm(consent, vault, ledger)
    element = importlib.import_module("buildstream.element").Element
    context_type = importlib.import_module("buildstream._context").Context
    runner = importlib.import_module("buildstream.sandbox._sandboxbuildboxrun").SandboxBuildBoxRun
    errors = importlib.import_module("buildstream._exceptions")
    messages = importlib.import_module("buildstream._protos.build.bazel.remote.execution.v2.remote_execution_pb2")
    stock_remotes, stock_sandbox = context_type.initialize_remotes, element._Element__sandbox
    stock_execute, stock_result = runner._execute_action, element._Element__set_build_result

    @functools.wraps(stock_remotes)
    def initialize_remotes(self, *args, **kwargs):
        stock_remotes(self, *args, **kwargs)
        farm.settle(self)

    @functools.wraps(stock_sandbox)
    def sandbox(self, stdout=None, stderr=None, config=None, allow_remote=True):
        context = self._get_context()
        farm.ran.pop(self._get_full_name(), None)  # a retry's own commands alone
        if allow_remote and farm.of(context):
            why = _refused(context, config, runner, errors.SandboxUnavailableError)
            allow_remote = why is not None
            if why and self.BST_RUN_COMMANDS:
                farm.whole(self._get_full_name(), why)
        return stock_sandbox(self, stdout=stdout, stderr=stderr, config=config, allow_remote=allow_remote)

    @functools.wraps(stock_execute)
    def execute(self, action, flags):
        context = self._get_context()
        if not (farm.of(context) and self.re_remote):
            return stock_execute(self, action, flags)
        cas = context.get_cascache()
        with open(cas.objpath(action.command_digest), "rb") as handle:
            command = messages.Command.FromString(handle.read())
        farm.here(self._get_element_name(), element_of(command.working_directory))
        if not self._get_config().remote_apis_socket_path:
            return stock_execute(self, action, flags)
        named = trees((variable.name, variable.value) for variable in command.environment_variables)
        digests = [messages.Digest(hash=hashed, size_bytes=size) for hashed, size in named]
        send_trees(cas, self.re_remote, digests, errors.SandboxError)
        farm.ran.setdefault(self._get_element_name(), (_size(ledger), []))[1].append(command.working_directory)
        return stock_execute(self, action, flags)

    @functools.wraps(stock_result)
    def set_build_result(self, success, description, detail=None):
        ran = None if success else farm.ran.get(self._get_full_name())
        if ran is not None:
            raise errors.SandboxError(f"{description}; {farm.failed(*ran)}", detail=detail)
        return stock_result(self, success, description, detail)

    context_type.initialize_remotes = initialize_remotes
    element._Element__sandbox = sandbox
    element._Element__set_build_result = set_build_result
    runner._execute_action = execute

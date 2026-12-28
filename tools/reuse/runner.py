"""UX-3620: the `buildbox-run` that `bga reuse` puts first on PATH, under the interpreter of the bst that called it.

    runner.py CONFIG BUILDBOX_RUN_ARGS...

An Action names a sandbox command's input tree, command and environment by content, so two builds of an element whose
dependencies came out identical ask for the same one, whatever their cache keys. This asks casd's action cache for it and
runs the stock runner otherwise. What bst gets is a complete result of this exact action that exited 0, or the stock
runner's own: every fault here ends in the stock runner. Standard library, plus the grpc and protos bst itself imports.
"""

import contextlib
import ctypes
import hashlib
import json
import os
import re
import shutil
import signal
import subprocess
import sys
import time
import uuid
from typing import NoReturn

NAME = "buildbox-run"
MARK = "bga-reuse.json"  # beside each wrapper of ours, and its configuration
SALT = "bga-reuse/2"
EVERY = "*"  # `--rerun all`; an element may be called all.bst
FETCH_S, PAUSE_S, LOCAL_S = 300, 60, 30
UNASKED = ("network", "remoteApisSocketPath")
#: `bga capture --jobserver` and `--wrapper-dir` mount programs of the host that no Action names.
CHANGED = ("BST_TRACE_JOBSERVER", "BST_TRACE_JOBSERVER_AUTH", "BST_TRACE_WRAPPER_DIR", "BST_TRACE_WRAPPER_DIR_OVERRIDE")
#: What a traced command can see of its tracing, beside that it is traced; the rest of `BST_TRACE_*` is paths and records.
TRACED = ("BST_TRACE_NO_INJECT", "BST_TRACE_SPINE", "BST_TRACE_SPINE_POLICY", "BST_TRACE_OPENS")
LOG = re.compile(r"/([^/]+)/([^/]+)/[0-9a-f]+-build\.[0-9-]+\.log")
PR_SET_PDEATHSIG = 1
MESSAGE_BYTES = 3 << 20  # under gRPC's 4 MiB
STAYS = "the earlier result stays; "
DOWN = ("UNAVAILABLE", "DEADLINE_EXCEEDED")


class NoAnswer(Exception):
    """Nothing usable is stored for this action."""


def option(argv, name):
    return next((word.split("=", 1)[1] for word in argv if word.startswith(f"--{name}=")), "")


def stock_runner():
    """What bst would have found: the first `buildbox-run` on PATH that is not ours, or the one in its own wheel."""
    folders = [f for f in os.environ.get("PATH", "").split(os.pathsep) if not os.path.exists(os.path.join(f, MARK))]
    with contextlib.suppress(Exception):
        from buildstream import _site

        folders.append(os.path.join(_site.subprojects, "buildbox"))
    return shutil.which(NAME, path=os.pathsep.join(folders))


def build_log():
    """`(project, element)` of the one build log that is both stdout and stderr, as BuildStream names its folders; or None."""
    try:
        out, err = os.fstat(1), os.fstat(2)
        found = LOG.search(os.readlink("/proc/self/fd/2"))
    except OSError:
        return None
    return found.groups() if found and (out.st_dev, out.st_ino) == (err.st_dev, err.st_ino) else None


def folder_name(element):
    """The log folder of an element, as BuildStream makes it: `a/b.bst` is `a-b`; a junction's prefix is not in it."""
    return element.rsplit(":", 1)[-1].rsplit(".bst", 1)[0].replace("/", "-")


class Pause:
    """After a fault of the cache this build asks nothing for a while. The clock is the machine's, not the wall's."""

    def __init__(self, folder):
        self.path = os.path.join(folder, "paused")

    def holds(self):
        with contextlib.suppress(OSError, ValueError), open(self.path, encoding="ascii") as handle:
            return 0 <= time.monotonic() - float(handle.read()) < PAUSE_S
        return False

    def start(self):
        with contextlib.suppress(OSError):
            part = f"{self.path}.{os.getpid()}"
            with open(part, "w", encoding="ascii") as handle:
                handle.write(str(time.monotonic()))
            os.replace(part, self.path)


class Cache:
    """One action's result in the action cache behind casd at `remote`."""

    def __init__(self, remote, instance, data, salt, wait):
        # gRPC's own fork handler aborts the stock runner's process now and then: "epoll_wait error: Bad file descriptor".
        before = os.environ.get("GRPC_ENABLE_FORK_SUPPORT")
        os.environ["GRPC_ENABLE_FORK_SUPPORT"] = "0"
        import grpc
        from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2 as reapi
        from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2_grpc as services
        from buildstream._protos.build.buildgrid import local_cas_pb2, local_cas_pb2_grpc

        self.reapi, self.trees, self.wait, self.instance = reapi, local_cas_pb2, wait, instance
        self.error, self.absent = grpc.RpcError, (grpc.StatusCode.NOT_FOUND, grpc.StatusCode.UNKNOWN)
        self.action = reapi.Action.FromString(data)
        self.channel = channel = grpc.insecure_channel(remote)  # it reads the variable once, here at the latest
        os.environ.pop("GRPC_ENABLE_FORK_SUPPORT")
        if before is not None:
            os.environ["GRPC_ENABLE_FORK_SUPPORT"] = before
        self.actions = services.ActionCacheStub(channel)
        self.blobs = services.ContentAddressableStorageStub(channel)
        self.local = local_cas_pb2_grpc.LocalContentAddressableStorageStub(channel)
        named = reapi.Action.FromString(data)
        named.salt = salt.encode()
        data = named.SerializeToString(deterministic=True)
        self.digest = reapi.Digest(hash=hashlib.sha256(data).hexdigest(), size_bytes=len(data))

    def unasked(self):
        """Whether the action says that its result is not its inputs' alone."""
        return self.action.do_not_cache or any(p.name in UNASKED for p in self.action.platform.properties)

    def _paths(self):
        """The output directories the Command names, which casd holds since bst has just put it there."""
        request = self.reapi.BatchReadBlobsRequest(digests=[self.action.command_digest])
        (answer,) = self.blobs.BatchReadBlobs(request, timeout=LOCAL_S).responses
        if answer.status.code:
            raise NoAnswer("its command cannot be read")
        return sorted(self.reapi.Command.FromString(answer.data).output_paths)

    def whole(self, result):
        """Whether `result` is a success with each output directory the Command names, and nothing else."""
        folders = result.output_directories
        return (
            result.exit_code == 0
            and not result.output_files
            and all(d.root_directory_digest.hash for d in folders)
            and sorted(d.path for d in folders) == self._paths()
        )

    def _get(self, instance, wait):
        request = self.reapi.GetActionResultRequest(instance_name=instance, action_digest=self.digest)
        try:
            return self.actions.GetActionResult(request, timeout=wait)
        except self.error as error:
            if error.code() in self.absent:
                raise NoAnswer("no earlier result") from None
            raise

    def get(self):
        result = self._get(self.instance, self.wait)
        if not self.whole(result):
            raise NoAnswer("stored without a whole success")
        if self.instance:
            for folder in result.output_directories:
                request = self.trees.FetchTreeRequest(
                    instance_name=self.instance, root_digest=folder.root_directory_digest, fetch_file_blobs=True
                )
                try:
                    self.local.FetchTree(request, timeout=FETCH_S)
                except self.error as error:
                    if error.code() in self.absent:
                        raise NoAnswer("its outputs are gone") from None
                    raise
            # casd remembers that it fetched a tree, not that somebody deleted it since; its own store looks.
            if self._get("", LOCAL_S) != result:
                raise NoAnswer("its outputs are not all here")
        return result

    def _upload(self, data):
        digest = self.reapi.Digest(hash=hashlib.sha256(data).hexdigest(), size_bytes=len(data))
        if len(data) <= MESSAGE_BYTES:
            blob = self.reapi.BatchUpdateBlobsRequest.Request(digest=digest, data=data)
            request = self.reapi.BatchUpdateBlobsRequest(instance_name=self.instance, requests=[blob])
            (answer,) = self.blobs.BatchUpdateBlobs(request, timeout=self.wait).responses
            if answer.status.code:
                raise NoAnswer("the tree of its output was refused")
            return digest
        from buildstream._protos.google.bytestream import bytestream_pb2, bytestream_pb2_grpc

        name = f"{self.instance}/uploads/{uuid.uuid4()}/blobs/{digest.hash}/{digest.size_bytes}".lstrip("/")
        starts = range(0, len(data), MESSAGE_BYTES)
        parts = (
            bytestream_pb2.WriteRequest(
                resource_name=name,
                write_offset=at,
                data=data[at : at + MESSAGE_BYTES],
                finish_write=at + MESSAGE_BYTES >= len(data),
            )
            for at in starts
        )
        bytestream_pb2_grpc.ByteStreamStub(self.channel).Write(parts, timeout=FETCH_S)
        return digest

    def _with_trees(self, result):
        """`result` with each output directory also as one Tree: bst asks for the directories alone, and a server that checks
        its entries, bazel-remote for one, refuses a result without."""
        for folder in result.output_directories:
            root = folder.root_directory_digest
            request = self.reapi.GetTreeRequest(instance_name=self.instance, root_digest=root)
            found = {}
            for page in self.blobs.GetTree(request, timeout=FETCH_S):
                for directory in page.directories:
                    found[hashlib.sha256(directory.SerializeToString(deterministic=True)).hexdigest()] = directory
            if root.hash not in found:
                raise NoAnswer("the tree of its output cannot be read")
            tree = self.reapi.Tree(root=found.pop(root.hash), children=[found[name] for name in sorted(found)])
            folder.tree_digest.CopyFrom(self._upload(tree.SerializeToString(deterministic=True)))
        return result

    def put(self, result):
        if self.instance:
            result = self._with_trees(result)
        request = self.reapi.UpdateActionResultRequest(
            instance_name=self.instance, action_digest=self.digest, action_result=result
        )
        self.actions.UpdateActionResult(request, timeout=self.wait)


class Told:
    """What is said of one command: a line in the element's build log, one in the run's record. Neither may cost the build."""

    def __init__(self, config, log):
        self.folder, self.log, self.began, self.digest = config["folder"], log, time.monotonic(), ""

    def say(self, did, why=""):
        seconds, name = time.monotonic() - self.began, self.digest[:12] or "a command"
        with contextlib.suppress(OSError, ValueError):
            os.write(2, f"bga-reuse: {did} {name} in {seconds:.2f}s{f' ({why})' if why else ''}\n".encode())
        row = {
            "project": self.log[0],
            "element": self.log[1],
            "did": did,
            "action": self.digest,
            "seconds": round(seconds, 3),
        }
        with contextlib.suppress(OSError):
            record = os.open(os.path.join(self.folder, "record.jsonl"), os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o600)
            try:
                os.write(record, (json.dumps({**row, **({"why": why} if why else {})}) + "\n").encode())
            finally:
                os.close(record)


def become(stock, argv) -> NoReturn:
    for number in (signal.SIGPIPE, signal.SIGXFSZ):  # Python ignores both, and what is ignored stays so in the sandbox
        signal.signal(number, signal.SIG_DFL)
    os.execv(stock, [stock, *argv])


def run_stock(stock, argv):
    """The stock runner as our child: TERM and INT go on to it, and it does not outlive us. Its exit code, or -signal."""
    prctl, parent = ctypes.CDLL(None).prctl, os.getpid()

    def tied():
        prctl(PR_SET_PDEATHSIG, signal.SIGTERM, 0, 0, 0)
        if os.getppid() != parent:
            os._exit(1)

    held = {signal.SIGTERM, signal.SIGINT}
    signal.pthread_sigmask(signal.SIG_BLOCK, held)  # none is lost between the start and the forwarding

    def begin():
        tied()
        signal.pthread_sigmask(signal.SIG_UNBLOCK, held)

    child = subprocess.Popen([stock, *argv], preexec_fn=begin)
    for number in held:
        signal.signal(number, lambda n, _: child.send_signal(n))
    signal.pthread_sigmask(signal.SIG_UNBLOCK, held)
    code = child.wait()
    for number in held:
        signal.signal(number, signal.SIG_DFL)
    return code


def leave(code):
    """End as the child did, by the same signal where one ended it."""
    if code < 0:
        with contextlib.suppress(OSError):  # KILL has no handler to put back
            signal.signal(-code, signal.SIG_DFL)
        os.kill(os.getpid(), -code)
    sys.exit(code)


def without_server(argv):
    return [word for word in argv if not word.startswith("--instance=")]


def salted(stock, epoch):
    """What gives the output beside the Action: the runner itself, the umask that the sandbox takes over, and how it is traced."""
    umask = os.umask(0o022)
    os.umask(umask)
    with open(stock, "rb") as handle:
        runner = hashlib.sha256(handle.read()).hexdigest()
    traced = [os.environ.get(name, "") for name in TRACED] if os.environ.get("BST_TRACE_BIND_SRC") else None
    return json.dumps([SALT, epoch, traced, f"{umask:03o}", runner])


def opened(stock, argv, config):
    """The cache as this call asks it. Raises where BuildStream's modules or the action cannot be read."""
    with open(option(argv, "action"), "rb") as handle:
        data = handle.read()
    salt = salted(stock, config["epoch"])
    return Cache(option(argv, "remote"), option(argv, "instance"), data, salt, config["wait"])


def named(error):
    code = getattr(error, "code", None)
    return str(code()).rpartition(".")[2] if callable(code) else type(error).__name__


def lookup(cache, pause, result_file):
    """`(why not answered, whether the cache is paused)`; `("", False)` once the answer is in `result_file`."""
    try:
        answer = cache.get().SerializeToString()
        with open(result_file, "wb") as handle:
            handle.write(answer)
        return "", False
    except NoAnswer as error:
        return str(error), False
    except Exception as error:
        pause.start()
        return f"the cache failed: {named(error)}", True


def emptied(cache):
    """Whether a failure took the earlier result's place, so that no build takes it."""
    try:
        cache.put(cache.reapi.ActionResult(exit_code=1))
        return True
    except Exception:
        return False


def store(cache, pause, result_file, rerun, told):
    """Store what the stock runner made, no file where it failed. Where a rerun stored nothing whole, a failure takes the old result's place."""
    try:
        result = None
        if result_file:
            with open(result_file, "rb") as handle:
                result = cache.reapi.ActionResult.FromString(handle.read())
        if result and cache.whole(result):
            cache.put(result)
        elif rerun:
            cache.put(cache.reapi.ActionResult(exit_code=1))
    except Exception as error:
        why = named(error)
        if why in DOWN:  # a server that refused this one result still answers the next lookup
            pause.start()
        details = getattr(error, "details", None)
        stays = STAYS if rerun and not emptied(cache) else ""
        told.say("not-stored", " ".join(f"{stays}{why}: {(callable(details) and details()) or error}".split())[:200])


def answer_or_run(stock, argv, config, log):
    told, result_file = Told(config, log), option(argv, "action-result")
    if any(os.environ.get(name) for name in CHANGED):
        told.say("ran", "the cache is not asked under a job server or a wrapper folder")
        become(stock, argv)
    try:
        cache = opened(stock, argv, config)
        unasked = cache.unasked()
    except Exception as error:  # another BuildStream's protos, say: heard, or every build would silently ask nothing
        told.say("ran", f"the cache cannot be asked: {type(error).__name__}: {error}")
        become(stock, argv)
    if unasked:
        become(stock, argv)
    pause, told.digest = Pause(config["folder"]), cache.digest.hash
    rerun = EVERY in config["rerun"] or log[1] in config["rerun"]
    paused = pause.holds()
    if rerun:
        why = "asked to run again"
    elif paused:
        why = "the cache is paused after a fault"
    else:
        why, paused = lookup(cache, pause, result_file)
        if not why:
            told.say("answered")
            return 0
    if not config["store"] or (paused and not rerun):
        told.say("ran", why)
        argv = without_server(argv) if paused else argv
        become(stock, argv)
    code = run_stock(stock, without_server(argv) if paused else argv)
    told.say("ran", why)
    if code == 0 or rerun:
        store(cache, pause, result_file if code == 0 else None, rerun, told)
    return code


def main(argv):
    config_path, argv = argv[0], argv[1:]
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    stock = stock_runner()
    if stock is None:
        sys.exit(f"bga-reuse: no {NAME} but bga's own on PATH or in BuildStream's package")
    log, config = build_log(), None
    if (
        log
        and all(option(argv, name) for name in ("action", "action-result", "remote"))
        and not option(argv, "bind-mount")
    ):
        with contextlib.suppress(OSError, ValueError), open(config_path, encoding="utf-8") as handle:
            config = json.load(handle)
    if config is None:
        become(stock, argv)
    leave(answer_or_run(stock, argv, config, log))


if __name__ == "__main__":
    main(sys.argv[1:])

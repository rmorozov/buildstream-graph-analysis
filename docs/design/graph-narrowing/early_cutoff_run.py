#!/usr/bin/env python3
"""Early cutoff for an unpatched BuildStream: a `buildbox-run` on PATH that asks an action cache first.

An action names its input tree and its command by content. Two builds of an element whose dependencies came out
identical therefore ask for the same action, whatever their cache keys, and the second gets the first one's output.
BuildStream finds this file because it looks on PATH before it takes the `buildbox-run` in its own wheel.
Install it as `buildbox-run`, run by BuildStream's own interpreter (its protos and grpc). A prototype, read in
docs/design/early-cutoff.md; `cutoff_pair.py --cutoff` puts it in front of a build.
"""

import hashlib
import json
import os
import signal
import subprocess
import sys
import time

import buildstream
import grpc
from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2 as reapi
from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2_grpc as services

STOCK = os.path.join(os.path.dirname(buildstream.__file__), "subprojects", "buildbox", "buildbox-run")
FORWARDED = (signal.SIGTERM, signal.SIGINT)


def option(argv, name, default=None):
    return next((word.split("=", 1)[1] for word in argv if word.startswith(f"--{name}=")), default)


def say(text):
    print(f"early-cutoff: {text}", file=sys.stderr, flush=True)


def megabytes(channel, instance, result):
    """`{output path: MB}` of the distinct files each output directory holds: what a stored result keeps alive."""
    cas, sizes = services.ContentAddressableStorageStub(channel), {}
    for output in result.output_directories:
        if output.root_directory_digest.hash:
            request = reapi.GetTreeRequest(instance_name=instance, root_digest=output.root_directory_digest)
            files = {
                node.digest.hash: node.digest.size_bytes
                for page in cas.GetTree(request, timeout=120)
                for directory in page.directories
                for node in directory.files
            }
            sizes[output.path] = round(sum(files.values()) / 1e6, 1)
    return sizes


def main(argv):
    remote, action_file, result_file = (option(argv, name) for name in ("remote", "action", "action-result"))
    # A bind mount is host content the action does not name.
    if not (remote and action_file and result_file) or option(argv, "bind-mount"):
        os.execv(STOCK, [STOCK, *argv])
    began = time.monotonic()
    with open(action_file, "rb") as handle:
        data = handle.read()
    cache = channel = instance = digest = None
    try:
        digest = reapi.Digest(hash=hashlib.sha256(data).hexdigest(), size_bytes=len(data))
        channel, instance = grpc.insecure_channel(remote), option(argv, "instance", "")
        cache = services.ActionCacheStub(channel)
        found = cache.GetActionResult(
            reapi.GetActionResultRequest(instance_name=instance, action_digest=digest), timeout=60
        )
        with open(result_file, "wb") as handle:
            handle.write(found.SerializeToString())
        say(f"hit {digest.hash[:8]} in {time.monotonic() - began:.2f}s")
        return 0
    except grpc.RpcError as error:
        if error.code() != grpc.StatusCode.NOT_FOUND:
            say(f"lookup failed, running: {error.code().name} {error.details()}")
            cache = None
    began = time.monotonic()
    child = subprocess.Popen([STOCK, *argv])
    for number in FORWARDED:
        signal.signal(number, lambda n, _: child.send_signal(n))
    code = child.wait()
    if code < 0:
        signal.signal(-code, signal.SIG_DFL)
        os.kill(os.getpid(), -code)
    say(f"ran {digest.hash[:8]} in {time.monotonic() - began:.2f}s")
    if code == 0 and cache:
        with open(result_file, "rb") as handle:
            result = reapi.ActionResult.FromString(handle.read())
        if result.exit_code == 0:
            try:
                cache.UpdateActionResult(
                    reapi.UpdateActionResultRequest(instance_name=instance, action_digest=digest, action_result=result),
                    timeout=60,
                )
                if os.environ.get("EARLY_CUTOFF_SIZES"):
                    say(f"holds {json.dumps(megabytes(channel, instance, result))} MB")
            except grpc.RpcError as error:
                say(f"not stored: {error.code().name} {error.details()}")
    return code


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

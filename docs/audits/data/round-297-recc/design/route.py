#!/usr/bin/env python3
"""BuildStream 2.8.2: elements built here, nested actions to the farm, the tree a compile names uploaded first."""

import os, re, sys, time
from buildstream import element
from buildstream.sandbox._sandboxbuildboxrun import SandboxBuildBoxRun as R
from buildstream._protos.build.bazel.remote.execution.v2 import remote_execution_pb2 as pb
from buildstream._frontend import cli

real = element.Element._Element__sandbox
element.Element._Element__sandbox = lambda self, stdout=None, stderr=None, config=None, allow_remote=True: real(
    self, stdout=stdout, stderr=stderr, config=config, allow_remote=False
)
run = R._execute_action


def execute(self, action, flags):
    ctx = self._get_context()
    cas = ctx.get_cascache()
    print(
        'SANDBOX',
        self._get_element_name(),
        're_remote',
        bool(self.re_remote),
        file=open('%s/route.log' % __import__('os').environ['OUT'], 'a'),
    )
    if self.re_remote and self._get_config().remote_apis_socket_path:
        cmd = pb.Command.FromString(open(cas.objpath(action.command_digest), "rb").read())
        for v in cmd.environment_variables:
            m = v.name.startswith("RECC_REMOTE_PLATFORM_") and re.fullmatch(r"([0-9a-f]{64})/(\d+)", v.value)
            if m:
                t = time.time()
                d = pb.Digest(hash=m[1], size_bytes=int(m[2]))
                missing = list(cas.missing_blobs_for_directory(d, remote=self.re_remote))
                cas.send_blobs(self.re_remote, missing)
                print(
                    f"ROUTE {self._get_element_name()} {v.name}: {len(missing)} blobs, {sum(x.size_bytes for x in missing) / 1e6:.0f} MB, {time.time() - t:.1f} s",
                    file=open(
                        os.environ["W"] + "/route.log",
                        "a",
                    ),
                )
    return run(self, action, flags)


R._execute_action = execute
if __name__ == "__main__":
    sys.exit(cli())

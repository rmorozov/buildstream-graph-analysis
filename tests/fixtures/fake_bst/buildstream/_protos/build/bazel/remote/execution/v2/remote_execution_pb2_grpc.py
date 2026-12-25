import json
from types import SimpleNamespace

import grpc

from .remote_execution_pb2 import ActionResult, Directory


class ActionCacheStub:
    def __init__(self, channel):
        self.channel = channel

    def GetActionResult(self, request, timeout):
        store = self.channel.call("get", request.instance_name)
        store.setdefault("waits", []).append(timeout)
        self.channel.save(store)
        found = store["results"].get(request.action_digest.hash)
        if not found or (request.instance_name == "" and store["gone"]):
            raise grpc.RpcError("NOT_FOUND")
        if request.instance_name == "" and store.get("here"):
            found = json.dumps(store["here"])
        return ActionResult.FromString(found)

    def UpdateActionResult(self, request, timeout):
        store = self.channel.call("put", request.instance_name)
        blobs = store.get("blobs", {})
        # bazel-remote's own check: an output directory is a Tree it holds.
        if request.instance_name and not all(
            getattr(folder.tree_digest, "hash", None) in blobs for folder in request.action_result.output_directories
        ):
            raise grpc.RpcError("UNKNOWN")
        store["results"][request.action_digest.hash] = request.action_result.SerializeToString().decode()
        self.channel.save(store)


class ContentAddressableStorageStub:
    def __init__(self, channel):
        self.channel = channel

    def BatchReadBlobs(self, request, timeout):
        store = self.channel.call("read", "")
        data = json.dumps({"output_paths": store["output_paths"]})
        return SimpleNamespace(responses=[SimpleNamespace(status=SimpleNamespace(code=0), data=data)])

    def GetTree(self, request, timeout):
        store = self.channel.call("tree", request.instance_name)
        yield SimpleNamespace(directories=[Directory(**fields) for fields in store["tree"]])

    def BatchUpdateBlobs(self, request, timeout):
        store = self.channel.call("upload", request.instance_name)
        for blob in request.requests:
            store.setdefault("blobs", {})[blob.digest.hash] = blob.data.decode()
        self.channel.save(store)
        return SimpleNamespace(responses=[SimpleNamespace(status=SimpleNamespace(code=0)) for _ in request.requests])

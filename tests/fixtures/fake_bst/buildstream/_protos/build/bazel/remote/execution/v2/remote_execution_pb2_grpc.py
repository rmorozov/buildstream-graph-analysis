import json
from types import SimpleNamespace

import grpc

from .remote_execution_pb2 import ActionResult


class ActionCacheStub:
    def __init__(self, channel):
        self.channel = channel

    def GetActionResult(self, request, timeout):
        store = self.channel.call("get", request.instance_name)
        found = store["results"].get(request.action_digest.hash)
        if not found or (request.instance_name == "" and store["gone"]):
            raise grpc.RpcError("NOT_FOUND")
        return ActionResult.FromString(found)

    def UpdateActionResult(self, request, timeout):
        store = self.channel.call("put", request.instance_name)
        store["results"][request.action_digest.hash] = request.action_result.SerializeToString().decode()
        self.channel.save(store)


class ContentAddressableStorageStub:
    def __init__(self, channel):
        self.channel = channel

    def BatchReadBlobs(self, request, timeout):
        store = self.channel.call("read", "")
        data = json.dumps({"output_paths": store["output_paths"]})
        return SimpleNamespace(responses=[SimpleNamespace(status=SimpleNamespace(code=0), data=data)])

"""UX-3620: as much of grpc and of BuildStream's protos as tools/reuse/runner.py uses, over one JSON file named by the `remote`."""

import enum
import json


class StatusCode(enum.Enum):
    NOT_FOUND, UNKNOWN, UNAVAILABLE, DEADLINE_EXCEEDED = range(4)


class RpcError(Exception):
    def code(self):
        return StatusCode[self.args[0]]


class Channel:
    def __init__(self, path):
        self.path = path

    def call(self, name, instance):
        """The store, after noting the call; the fault it asks for on this call is raised."""
        with open(self.path) as handle:
            store = json.load(handle)
        store["calls"].append([name, instance])
        self.save(store)
        if fault := store["faults"].get(name):
            raise RpcError(fault)
        return store

    def save(self, store):
        with open(self.path, "w") as handle:
            json.dump(store, handle)


insecure_channel = Channel

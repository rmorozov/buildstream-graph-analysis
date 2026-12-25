import json
from types import SimpleNamespace


def _read(data):
    return vars(json.loads(data, object_hook=lambda d: SimpleNamespace(**d)))


class Message(SimpleNamespace):
    defaults = {}

    def __init__(self, **fields):
        super().__init__(**{**_read(json.dumps(self.defaults)), **fields})

    @classmethod
    def FromString(cls, data):
        return cls(**_read(data))

    def SerializeToString(self, deterministic=False):
        return json.dumps(
            vars(self), default=lambda o: o.decode() if isinstance(o, bytes) else vars(o), sort_keys=True
        ).encode()


class Digest(Message):
    pass


class Action(Message):
    defaults = {"input_root_digest": "", "command_digest": "", "do_not_cache": False, "platform": {"properties": []}}


class Command(Message):
    pass


class ActionResult(Message):
    defaults = {"exit_code": 0, "output_files": [], "output_directories": []}


class Request(Message):
    pass


GetActionResultRequest = UpdateActionResultRequest = BatchReadBlobsRequest = Request

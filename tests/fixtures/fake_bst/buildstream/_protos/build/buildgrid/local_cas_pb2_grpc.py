class LocalContentAddressableStorageStub:
    def __init__(self, channel):
        self.channel = channel

    def FetchTree(self, request, timeout):
        self.channel.call("fetch", request.instance_name)

"""BuildStream 2.8.2 with every element built here, while the nested REAPI socket still reaches the execution service."""

import sys

from buildstream import element
from buildstream._frontend import cli

real = element.Element._Element__sandbox


def sandbox(self, stdout=None, stderr=None, config=None, allow_remote=True):
    return real(self, stdout=stdout, stderr=stderr, config=config, allow_remote=False)


element.Element._Element__sandbox = sandbox
sys.exit(cli())

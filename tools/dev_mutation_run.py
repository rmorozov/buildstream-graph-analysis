#!/usr/bin/env python3
"""`UX-3381`: `mutmut` over a part of one module.

    python tools/dev_mutation_run.py MODULE A-B run --max-children N

`mutmut` writes a function once for each of its mutants, so a large module's file grows past what an import can read.
Only what starts on lines A to B is mutated, by `mutmut`'s own filter for the lines a test covers.
"""

import os
import sys


def only_lines(module, first, last):
    import mutmut.__main__ as cli  # installed for the weekly run alone, as the two below are
    from mutmut.configuration import get_mutants_dir
    from mutmut.state import state

    def store():
        state()._covered_lines = {str((get_mutants_dir() / module).resolve()): set(range(first, last + 1))}

    if not hasattr(cli, "store_lines_covered_by_tests"):
        raise SystemExit("mutmut has no store_lines_covered_by_tests: the part of a module cannot be chosen")
    cli.store_lines_covered_by_tests = store


def main():
    module, lines, *rest = sys.argv[1:]
    sys.path[0] = os.getcwd()  # as `python -m mutmut` has it, or a guard could import from this file's directory
    only_lines(module, *(int(end) for end in lines.split("-")))
    from mutmut.__main__ import cli

    sys.argv[1:] = rest
    cli()


if __name__ == "__main__":
    main()

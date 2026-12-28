"""A modelled capture's JSON: wrapped on write, refused unwrapped on read (UX-2273).

`write` accepts only a path whose name carries `.modelled.` and wraps the document as
`{"schema": "bga-modelled-capture/1", "modelled": <stamp>, "capture": <document>}`; `unwrap` returns the
pair or raises `NotModelled`, so a measured key is never one `json.load` away from a modelled file.
"""

import json
import os

SCHEMA = "bga-modelled-capture/1"
MARK = ".modelled."


class NotModelled(ValueError):
    """The file is not a wrapped modelled capture."""


def named(path: str) -> bool:
    """Whether `path`'s name carries the modelled mark."""
    return MARK in os.path.basename(path)


def banner(stamp: dict) -> str:
    """The text report's first line."""
    return f"MODELLED at {stamp.get('cores')} virtual cores: no number below is a measurement of a host (UX-2270)"


def document(path: str, capture, stamp: dict) -> dict:
    """What `path` holds: `capture` under its stamp."""
    if not named(path):
        raise ValueError(f"{path}: a modelled file's name carries {MARK!r}")
    return {"schema": SCHEMA, "modelled": stamp, "capture": capture}


def write(path: str, capture, stamp: dict) -> None:
    whole = document(path, capture, stamp)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(whole, handle, indent=2)


def unwrap(path: str) -> tuple:
    """`(stamp, capture)` of a wrapped file, else `NotModelled`."""
    try:
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
    except (OSError, ValueError) as error:
        raise NotModelled(f"{path}: not readable JSON ({error})") from error
    if not isinstance(document, dict) or document.get("schema") != SCHEMA or "capture" not in document:
        raise NotModelled(f"{path}: not a {SCHEMA} document")
    if not isinstance(document.get("modelled"), dict):
        raise NotModelled(f"{path}: no modelled stamp")
    return document["modelled"], document["capture"]

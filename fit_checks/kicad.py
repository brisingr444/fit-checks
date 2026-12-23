"""Read selected placement facts from modern KiCad boards without executing project code."""

from __future__ import annotations

import re
from decimal import Decimal

from .evidence import Invalid, digest, require
from .geometry import FRAME, refs

NUMBER = re.compile(r"[+-]?[0-9]+(?:\.[0-9]+)?")


class Keyword(str):
    """A bare atom in a board file (not a quoted KiCad string)."""


def parse_board(data: bytes):
    try:
        import sexpdata
    except ImportError as exc:
        raise Invalid("KiCad input requires the optional extra: pip install '.[kicad]'") from exc

    class BoardParser(sexpdata.Parser):
        # Preserve the written precision rather than going through binary float.
        def atom(self, token):
            if NUMBER.fullmatch(token):
                return Decimal(token)
            return Keyword(token)

    try:
        roots = BoardParser(data.decode("utf-8-sig")).parse()
    except Exception as exc:
        # Malformed strings and lists raise several unrelated parser exceptions.
        # Do not print potentially private board text from their messages.
        raise Invalid(f"invalid board syntax ({type(exc).__name__})") from None
    require(len(roots) == 1 and tagged(roots[0], "kicad_pcb"), "expected one KiCad board")
    board = roots[0]
    version = one(board, "version")
    require(
        len(version) == 2 and version[1] in (20241030, 20241229, 20260206),
        "unsupported KiCad file revision",
    )
    return board, int(version[1])


def tagged(item, tag):
    return isinstance(item, list) and bool(item) and type(item[0]) is Keyword and item[0] == tag


def children(item, tag):
    return [value for value in item[1:] if tagged(value, tag)]


def one(item, tag):
    found = children(item, tag)
    require(len(found) == 1, f"expected exactly one {tag}")
    return found[0]


def placement(item):
    at = one(item, "at")
    require(len(at) in (3, 4) and all(type(v) is Decimal for v in at[1:]), "unsupported placement")
    return at[1:3], at[3] if len(at) == 4 else 0


def hole(item, xy):
    pad = one(item, "pad")
    require(
        len(pad) >= 4
        and all(type(v) is Keyword for v in pad[2:4])
        and pad[2:4] == ["np_thru_hole", "circle"],
        "mount must be a round non-plated through hole",
    )
    center, _ = placement(pad)
    require(center == [0, 0], "cannot use footprint origin for an offset hole")
    drill = one(pad, "drill")
    require(len(drill) == 2 and type(drill[1]) is Decimal, "unsupported drill or drill offset")
    return {"xy": xy, "drill": drill[1]}


def port(item, xy, rotation):
    layer = one(item, "layer")
    require(len(layer) == 2 and layer[1] in ("F.Cu", "B.Cu"), "unsupported mounting layer")
    require(type(item[1]) is str, "expected a footprint library identifier")
    return {
        "xy": xy,
        "footprint": item[1],
        "side": "front" if layer[1] == "F.Cu" else "back",
        "rotation_deg": rotation,
    }


def footprints(tree):
    for item in children(tree, "footprint"):
        labels = [p for p in children(item, "property") if len(p) > 1 and p[1] == "Reference"]
        require(
            len(labels) == 1 and len(labels[0]) >= 3 and type(labels[0][2]) is str,
            "ambiguous footprint reference",
        )
        yield labels[0][2], item


def measure(data: bytes, panel: dict) -> dict:
    mounts = refs(panel.get("mounts"), "mounts")
    ports = refs(panel.get("ports"), "ports")
    wanted = mounts | ports
    tree, version = parse_board(data)
    result = {
        "schema": "fit-checks/board-v1",
        "units": "mm",
        "frame": FRAME,
        "revision": f"pcb-{version}-{digest(data)[:12]}",
        "mounts": {},
        "ports": {},
    }
    seen = set()
    for ref, item in footprints(tree):
        if ref not in wanted:
            continue
        require(ref not in seen, f"multiple footprints for {ref}")
        seen.add(ref)
        try:
            xy, rotation = placement(item)
            if ref in mounts:
                result["mounts"][ref] = hole(item, xy)
            else:
                result["ports"][ref] = port(item, xy, rotation)
        except Invalid as exc:
            raise Invalid(f"{ref}: {exc}") from exc
    return result

"""Compare selected mechanical interfaces without a hand-written panel file."""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

from .evidence import Invalid, Report, require
from .geometry import SCALE, describe, nm, token, vector
from .kicad import children, footprints, one, parse_board, placement, port

INTERFACE = re.compile(r"(J|P|SW|H|MH|HOLE|USB|CON|CN|BTN)\d+[A-Za-z]?", re.I)
FAMILY = re.compile(r"connector|mountinghole|mounting_hole|button_switch", re.I)


def point(item, label):
    return vector(one(item, label)[1:], 2, label)


def edge(item):
    """Ignore file IDs, stroke widths, ordering and reversible line/arc direction."""
    kind = str(item[0]).split("_", 1)[-1]
    if kind in ("line", "arc", "rect"):
        a, b = point(item, "start"), point(item, "end")
        if kind == "rect":
            return (
                kind,
                tuple(min(x, y) for x, y in zip(a, b)),
                tuple(max(x, y) for x, y in zip(a, b)),
            )
        endpoints = sorted([a, b])
        if kind == "arc":
            return kind, endpoints[0], point(item, "mid"), endpoints[1]
        return kind, *endpoints
    if kind == "circle":
        x, y = point(item, "center")
        a, b = point(item, "end")
        return kind, (x, y), (a - x) ** 2 + (b - y) ** 2
    if kind in ("poly", "curve"):
        pts = one(item, "pts")
        require(
            len(pts) >= 4 and len(children(pts, "xy")) == len(pts) - 1, "unsupported edge points"
        )
        vertices = tuple(vector(pair[1:], 2, "vertex") for pair in pts[1:])
        return kind, min(vertices, vertices[::-1])
    raise Invalid("unsupported drawing on Edge.Cuts")


def edges(obj):
    for child in obj[1:]:
        if not isinstance(child, list) or not child:
            continue
        layers = children(child, "layer")
        if any(len(layer) > 1 and layer[1] == "Edge.Cuts" for layer in layers):
            require(len(layers) == 1, "ambiguous Edge.Cuts layer")
            yield edge(child)


def holes(fp):
    """Include local drill location, angle and explicit offsets, not copper or net names."""
    for pad in children(fp, "pad"):
        require(len(pad) > 3, "invalid footprint pad")
        if not children(pad, "drill"):
            require(pad[2] not in ("thru_hole", "np_thru_hole"), "missing drill data")
            continue
        drill = one(pad, "drill")
        oval = len(drill) > 1 and drill[1] == "oval"
        start, length = (2, 2) if oval else (1, 1)
        dims = vector(drill[start : start + length], length, "drill", positive=True)
        rest = drill[start + length :]
        require(
            not rest or (len(rest) == 1 and children(drill, "offset")), "unsupported drill options"
        )
        offset = point(drill, "offset") if rest else (0, 0)
        xy, angle = placement(pad)
        orientation = nm(angle, "drill angle") % (360 * SCALE) if oval or any(offset) else 0
        yield (str(pad[2]), *vector(xy, 2, "pad position"), orientation, offset, dims)


@dataclass(frozen=True)
class Interface:
    library: str
    side: str
    angle: int
    x: int
    y: int
    drills: tuple
    cuts: tuple

    def position(self):
        return f"({describe(self.x / SCALE)}, {describe(self.y / SCALE)}) mm"


@dataclass
class Board:
    version: int
    thickness: int
    outline: Counter
    features: dict[str, Interface]


def interface(fp, cuts):
    xy, angle = placement(fp)
    data = port(fp, xy, angle)
    library = data["footprint"]
    require(0 < len(library) <= 512 and library.isprintable(), "invalid footprint library name")
    return Interface(
        library,
        data["side"],
        nm(angle, "angle") % (360 * SCALE),
        *vector(xy, 2, "position"),
        tuple(sorted(holes(fp))),
        cuts,
    )


def read(data: bytes, extra: set[str]) -> Board:
    tree, version = parse_board(data)
    thickness = one(one(tree, "general"), "thickness")
    require(len(thickness) == 2, "missing PCB thickness")
    board = Board(version, nm(thickness[1], "thickness", positive=True), Counter(edges(tree)), {})
    seen = Counter()
    for ref, fp in footprints(tree):
        cuts = tuple(sorted(edges(fp)))
        seen[ref] += 1
        npth = any(len(pad) > 2 and pad[2] == "np_thru_hole" for pad in children(fp, "pad"))
        require(len(fp) > 1 and type(fp[1]) is str, "missing footprint identifier")
        if not (ref in extra or INTERFACE.fullmatch(ref) or FAMILY.search(fp[1]) or npth or cuts):
            continue
        token(ref, "interface reference")
        try:
            board.features[ref] = interface(fp, cuts)
        except Invalid as exc:
            raise Invalid(f"{ref}: {exc}") from exc
    for ref in board.features:
        require(seen[ref] == 1, f"ambiguous interface {ref}")
    return board


def inventory(report: Report, board: Board, extra: set[str]):
    count = board.outline.total()
    report.add(
        "inventory",
        True if count else None,
        f"{describe(board.thickness / SCALE)} mm thick; {count} board edge primitives; "
        f"{len(board.features)} selected interfaces (inventory only, not a fit test)",
        thickness_mm=board.thickness / SCALE,
        edge_primitives=count,
    )
    for ref in sorted(extra - board.features.keys()):
        report.add(ref, None, "requested reference not found")
    for ref, item in sorted(board.features.items()):
        report.add(
            ref,
            True,
            f"{item.position()} {item.side} {describe(item.angle / SCALE)}° "
            f"{item.library}; {len(item.drills)} drills; {len(item.cuts)} local cuts",
            x_mm=item.x / SCALE,
            y_mm=item.y / SCALE,
            side=item.side,
            rotation_deg=item.angle / SCALE,
            footprint=item.library,
            drill_count=len(item.drills),
            edge_primitives=len(item.cuts),
        )


def library_map(items):
    approved = {}
    for pair in items:
        old, _, new = pair.partition("=")
        require(
            all(
                s and s == s.strip() and s.isprintable() and ":" not in s and "=" not in s
                for s in (old, new)
            )
            and old not in approved,
            "expected a unique FROM=TO library mapping",
        )
        approved[old] = new
    return approved


def compare(report: Report, before: Board, after: Board, extra: set[str], *, aliases=None):
    """Require exact layout equality. This is a change detector, not a fit approval."""
    report.add(
        "thickness",
        before.thickness == after.thickness,
        f"{describe(before.thickness / SCALE)} → {describe(after.thickness / SCALE)} mm",
        before_mm=before.thickness / SCALE,
        after_mm=after.thickness / SCALE,
    )
    removed = before.outline - after.outline
    added = after.outline - before.outline
    if not before.outline and not after.outline:
        report.add("outline", None, "neither board has a board-level Edge.Cuts outline")
    else:
        report.add(
            "outline",
            not (removed or added),
            f"{before.outline.total()} primitives; {removed.total()} removed, {added.total()} added",
            removed=removed.total(),
            added=added.total(),
        )

    aliases = aliases or {}
    keys = extra | before.features.keys() | after.features.keys()
    for ref in sorted(keys):
        base = before.features.get(ref)
        cand = after.features.get(ref)
        if base is None or cand is None:
            if base is None and cand is None:
                report.add(ref, None, "requested reference absent from both boards")
            elif base is None:
                report.add(ref, False, f"added interface at {cand.position()}")
            else:
                report.add(ref, False, f"lost interface at {base.position()}")
            continue
        dx, dy = cand.x - base.x, cand.y - base.y
        changes = []
        if dx or dy:
            changes.append(
                f"{base.position()} → {cand.position()} (Δx {describe(dx / SCALE)}, Δy {describe(dy / SCALE)} mm)"
            )
        if base.angle != cand.angle:
            changes.append(f"{describe(base.angle / SCALE)}° → {describe(cand.angle / SCALE)}°")
        if base.side != cand.side:
            changes.append(f"{base.side} → {cand.side}")
        remap = ""
        if base.library != cand.library:
            source, _, part = base.library.partition(":")
            dest, _, new_part = cand.library.partition(":")
            if part and part == new_part and aliases.get(source) == dest:
                remap = f"approved library remap {source} → {dest}"
            else:
                changes.append(f"{base.library} → {cand.library}")
        if base.drills != cand.drills:
            changes.append("drill geometry changed")
        if base.cuts != cand.cuts:
            changes.append("footprint Edge.Cuts changed")
        report.add(
            ref,
            not changes,
            "; ".join(changes + ([remap] if remap else [])) or "unchanged",
            library_remap=remap or None,
            dx_mm=dx / SCALE,
            dy_mm=dy / SCALE,
            drill_change=base.drills != cand.drills,
            cut_change=base.cuts != cand.cuts,
        )

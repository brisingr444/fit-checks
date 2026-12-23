"""Capture reviewed KiCad references without pretending to know the enclosure."""

import json

from .evidence import Invalid, Report, digest, read_file, require
from .geometry import FRAME, SCALE, nm, token, vector
from .kicad import measure


def template(data, mounts, ports, origin):
    """Use a named centered mounting hole as a fixed datum for the first draft."""
    requested = set(mounts) | set(ports)
    require(len(requested) == len(mounts) + len(ports), "duplicate reference")
    require(origin in mounts, "datum must be a selected mounting hole")
    require(bool(ports), "select at least one panel connector")
    for ref in requested:
        token(ref, "feature reference")
    target = {"mounts": dict.fromkeys(mounts), "ports": dict.fromkeys(ports)}
    board = measure(data, target)
    missing = requested - board["ports"].keys() - board["mounts"].keys()
    require(not missing, f"required reference missing: {sorted(missing)}")
    datum = vector(board["mounts"][origin]["xy"], 2, "datum")
    panel = {
        "schema": "fit-checks/panel-v1",
        "units": "mm",
        "frame": FRAME,
        "revision": "draft-" + digest(data)[:12],
        "datum_xy": [v / SCALE for v in datum],
        "board_top_z": None,
        "mount_tolerance": None,
        "mounts": {},
        "ports": {},
    }
    for ref, feature in sorted(board["mounts"].items()):
        pos = vector(feature["xy"], 2, ref)
        offsets = [(v - d) / SCALE for v, d in zip(pos, datum)]
        require(all(abs(x) <= 1_000_000 for x in offsets), "mount offset out of range")
        panel["mounts"][ref] = {
            "xy": offsets,
            "drill": nm(feature["drill"], "drill", positive=True) / SCALE,
        }
    for ref, feature in sorted(board["ports"].items()):
        require(feature["side"] == "front", f"{ref}: only front connectors are supported")
        angle = nm(feature["rotation_deg"], "rotation_deg") / SCALE
        panel["ports"][ref] = {
            "footprint": token(feature["footprint"], "footprint"),
            "rotation_deg": angle,
            "opening_xz": None,
            "plug": None,
        }
    return panel


def draft(args):
    report = Report("draft-v1")
    try:
        data = read_file(args.board, 16 * 1024 * 1024)
        report.bind("board", data, args.board_sha256)
        panel = template(data, [args.datum, *args.mount], args.port, args.datum)
        out = (json.dumps(panel, indent=2, allow_nan=False) + "\n").encode()
        with args.out.open("xb") as dest:
            dest.write(out)
        report.bind("template", out)
        report.add(
            "draft",
            True,
            f"incomplete template: mounts={len(panel['mounts'])}, ports={len(panel['ports'])}; "
            "provide independent panel dimensions before testing fit",
        )
    except (Invalid, OSError) as exc:
        report.add("input", None, str(exc))
    return report

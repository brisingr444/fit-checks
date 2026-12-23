"""Produce a bounded mechanical edit, never a substitute for measured results."""

from __future__ import annotations

import json
from copy import deepcopy

from .evidence import Invalid, Report, document, require
from .geometry import FRAME, SCALE, evaluate, rectangle, token


def propose(original: Report, panel: dict, board: dict, revision: str):
    """Expand only failing edges. Recheck the serialized bytes before returning them."""
    changes = {}
    for item in original.checks:
        delta = item.get("expand_nm", 0)
        if not delta:
            continue
        ref, face = item["id"].rsplit(".", 1)
        idx = ("left", "bottom", "right", "top").index(face)
        if ref not in changes:
            spec = panel["ports"][ref]
            require("opening_limit_xz" in spec, f"{ref}: missing approved opening limits")
            changes[ref] = list(rectangle(spec["opening_xz"], ref))
        changes[ref][idx] += -delta if idx < 2 else delta
    require(bool(changes), "no eligible edge shortfall")
    proposal = {
        "schema": "fit-checks/openings-v1",
        "units": "mm",
        "frame": FRAME,
        "revision": token(revision, "proposal revision"),
        "openings": {ref: [v / SCALE for v in box] for ref, box in changes.items()},
    }
    encoded = (json.dumps(proposal, indent=2, sort_keys=True) + "\n").encode("utf-8")
    verified = Report("panel-v1", deepcopy(original.inputs))
    verified.bind("openings", encoded)
    evaluate(verified, panel, board, document(encoded))
    return encoded, verified


def suggest(report, panel, board, path, revision):
    evaluate(report, panel, board)
    if report.verdict == "PASS":
        report.add("proposal", None, "no change needed; no proposal written")
        return report
    blocked = [c["id"] for c in report.checks if c["status"] != "PASS" and not c.get("expand_nm")]
    if blocked:
        report.add("proposal", None, f"cannot fix {blocked[0]} by expanding an opening")
        return report
    data, verified = propose(report, panel, board, revision)
    if verified.verdict != "PASS":
        verified.add("proposal", None, "proposed expansion is not feasible; no file written")
        return verified
    try:
        with path.open("xb") as dest:
            dest.write(data)
    except FileExistsError as exc:
        raise Invalid("output exists; refusing to overwrite") from exc
    verified.add("proposal", True, "wrote verified opening dimensions; not a CAD edit")
    return verified

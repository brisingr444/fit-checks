"""Rectangular, straight insertion in a fixed assembly frame. Internal length: nm."""

from __future__ import annotations

import math
from itertools import combinations
import re
from decimal import Decimal

from .evidence import Invalid, Report, require

SCALE = 1_000_000
FRAME = "right-in-up"
TOKEN = re.compile(r"[A-Za-z0-9][A-Za-z0-9_@:+./-]{0,127}")


def fields(obj, where, *names):
    require(isinstance(obj, dict), f"{where}: expected an object")
    missing = set(names) - obj.keys()
    extra = obj.keys() - set(names)
    if missing:
        raise Invalid(f"{where}: missing {sorted(missing)[0]!r}")
    if extra:
        raise Invalid(f"{where}: unexpected {sorted(extra)[0]!r}")


def token(value, where):
    require(isinstance(value, str) and bool(TOKEN.fullmatch(value)), f"invalid {where}")
    return value


def nm(value, where, *, positive=False, nonnegative=False):
    require(type(value) in (int, Decimal), f"{where}: expected a number")
    decimal = Decimal(value)
    require(decimal.is_finite() and decimal.copy_abs() <= 1_000_000, f"{where}: out of range")
    require(decimal.as_tuple().exponent >= -6, f"{where}: more than 6 decimal places")
    result = int(decimal * SCALE)
    if positive:
        require(result > 0, f"{where}: must be positive")
    if nonnegative:
        require(result >= 0, f"{where}: must be nonnegative")
    return result


def vector(value, size, where, **kwargs):
    require(isinstance(value, list) and len(value) == size, f"{where}: expected {size} numbers")
    return tuple(nm(v, where, **kwargs) for v in value)


def header(obj, kind):
    require(obj.get("schema") == f"fit-checks/{kind}-v1", f"expected {kind}-v1")
    require(obj.get("units") == "mm", f"{kind}: expected mm")
    require(obj.get("frame") == FRAME, f"{kind}: expected frame {FRAME}")
    return token(obj.get("revision"), f"{kind} revision")


def refs(obj, where):
    require(isinstance(obj, dict) and len(obj) <= 256, f"invalid {where} map")
    return {token(ref, f"{where} reference") for ref in obj}


def describe(value):
    return f"{value:.7f}".rstrip("0").rstrip(".")


def margin(report, key, measured, required, *, scale=SCALE):
    # Measured clearance is signed. A negative value is physical overlap in this model.
    residual = measured - required
    # For X/Z edges give the smallest whole-nm outward edit, rounded up.
    edit = {"expand_nm": max(0, (-residual + 1) // 2)} if scale == 2 * SCALE else {}
    report.add(
        key,
        residual >= 0,
        f"{describe(measured / scale)} mm, need ≥ {describe(required / scale)} mm "
        f"(margin {describe(residual / scale)} mm)",
        observed_mm=measured / scale,
        minimum_mm=required / scale,
        margin_mm=residual / scale,
        **edit,
    )


def mount_check(report, ref, target, actual, datum, tolerance):
    fields(target, ref, "xy", "drill")
    fields(actual, ref, "xy", "drill")
    tx, ty = vector(target["xy"], 2, "standoff xy")
    x, y = vector(actual["xy"], 2, "hole xy")
    required = nm(target["drill"], "nominal drill", positive=True)
    drill = nm(actual["drill"], "measured drill", positive=True)
    dx, dy = x - datum[0] - tx, y - datum[1] - ty
    squared = dx * dx + dy * dy
    # Round up, never let a radial miss disappear into nearest-nm rounding.
    radial = math.isqrt(squared)
    if radial * radial < squared:
        radial += 1
    report.add(
        f"{ref}.center",
        radial <= tolerance,
        f"error {describe(radial / SCALE)} mm, limit {describe(tolerance / SCALE)} mm",
        dx_mm=dx / SCALE,
        dy_mm=dy / SCALE,
        observed_mm=radial / SCALE,
        maximum_mm=tolerance / SCALE,
        margin_mm=(tolerance - radial) / SCALE,
    )
    report.add(
        f"{ref}.drill",
        drill == required,
        f"{describe(drill / SCALE)} mm, nominal {describe(required / SCALE)} mm",
        observed_mm=drill / SCALE,
        expected_mm=required / SCALE,
    )


def rectangle(values, name):
    left, bottom, right, top = vector(values, 4, name)
    require(left < right and bottom < top, f"{name} must have positive width and height")
    return left, bottom, right, top


def port_check(report, ref, spec, actual, datum, top_z, edits):
    require(isinstance(spec, dict), f"{ref}: expected port specification")
    optional = ("opening_limit_xz",) if "opening_limit_xz" in spec else ()
    fields(spec, ref, "footprint", "rotation_deg", "opening_xz", "plug", *optional)
    fields(actual, ref, "footprint", "rotation_deg", "xy", "side")
    x, y = vector(actual["xy"], 2, "port xy")
    library = token(spec["footprint"], "footprint")
    observed = token(actual["footprint"], "footprint")
    required = nm(spec["rotation_deg"], "rotation_deg") % (360 * SCALE)
    angle = nm(actual["rotation_deg"], "rotation_deg") % (360 * SCALE)
    side = actual["side"]
    require(side in ("front", "back"), f"{ref}: expected front or back")
    matches = (observed, angle, side) == (library, required, "front")
    report.add(
        f"{ref}.pose",
        matches,
        f"{observed} {side} {describe(angle / SCALE)}°, expected {library} front "
        f"{describe(required / SCALE)}°",
        x_mm=(x - datum[0]) / SCALE,
        y_mm=(y - datum[1]) / SCALE,
    )
    if not matches:
        report.add(f"{ref}.fit", None, "mating transform invalid for this footprint pose")
        return

    original = rectangle(spec["opening_xz"], "opening_xz")
    current = original
    if ref in edits:
        require(bool(optional), f"{ref}: no approved opening limit")
        current = rectangle(edits[ref], f"{ref} proposed opening")
        report.add(
            f"{ref}.changed",
            current != original,
            "opening changed" if current != original else "proposal is unchanged",
        )
    left, bottom, right, top = current
    if optional:
        lmin, bmin, rmax, tmax = rectangle(spec["opening_limit_xz"], "opening_limit_xz")
        spare = min(left - lmin, bottom - bmin, rmax - right, tmax - top)
        margin(report, f"{ref}.wall_reserve", spare, 0)

    plug = spec["plug"]
    require(plug is not None, f"{ref}: no verified mating transform or plug envelope")
    fields(plug, "plug", "offset_xyz", "envelope_wh", "tolerance_xyz", "clearance", "face_y")
    ox, oy, oz = vector(plug["offset_xyz"], 3, "offset_xyz")
    w, h = vector(plug["envelope_wh"], 2, "envelope_wh", positive=True)
    ux, uy, uz = vector(plug["tolerance_xyz"], 3, "tolerance_xyz", nonnegative=True)
    gap = nm(plug["clearance"], "clearance", nonnegative=True)
    lo, hi = vector(plug["face_y"], 2, "face_y")
    require(lo <= hi, "reversed face depth interval")
    cx, cy, cz = x - datum[0] + ox, y - datum[1] + oy, top_z + oz

    # Twice-nm arithmetic preserves half-widths for odd-nm envelopes.
    for face, available, span in (
        ("left", cx - left - ux, w),
        ("right", right - cx - ux, w),
        ("bottom", cz - bottom - uz, h),
        ("top", top - cz - uz, h),
    ):
        margin(report, f"{ref}.{face}", 2 * available - span, 2 * gap, scale=2 * SCALE)
    margin(report, f"{ref}.near", cy - uy - lo, 0)
    margin(report, f"{ref}.far", hi - cy - uy, 0)


def evaluate(report: Report, panel: dict, board: dict, proposal: dict | None = None) -> None:
    """Check only explicitly contracted features. Do not infer a registration."""
    common = ("schema", "revision", "units", "frame", "mounts", "ports")
    optional = ("minimum_web",) if "minimum_web" in panel else ()
    fields(panel, "panel", *common, "datum_xy", "board_top_z", "mount_tolerance", *optional)
    fields(board, "board", *common)
    report.inputs["panel"]["revision"] = header(panel, "panel")
    report.inputs["board"]["revision"] = header(board, "board")
    datum = vector(panel["datum_xy"], 2, "datum_xy")
    top = nm(panel["board_top_z"], "board_top_z")
    tolerance = nm(panel["mount_tolerance"], "mount_tolerance", nonnegative=True)
    for kind, obj in (("panel", panel), ("board", board)):
        mounts = refs(obj["mounts"], f"{kind} mounts")
        ports = refs(obj["ports"], f"{kind} ports")
        require(not (mounts & ports), f"{kind}: reference is both a mount and a port")
    require(panel["mounts"] or panel["ports"], "empty specification")

    edits = {}
    if proposal is not None:
        fields(proposal, "proposal", "schema", "revision", "units", "frame", "openings")
        report.inputs["openings"]["revision"] = header(proposal, "openings")
        edits = proposal["openings"]
        names = refs(edits, "opening edits")
        require(
            bool(names) and names <= panel["ports"].keys(), "expected edits to contracted ports"
        )

    if "minimum_web" in panel:
        check_webs(report, panel, edits)

    for group in ("mounts", "ports"):
        for ref, spec in sorted(panel[group].items()):
            try:
                require(ref in board[group], f"{ref}: measurement absent")
                observed = board[group][ref]
                if group == "mounts":
                    mount_check(report, ref, spec, observed, datum, tolerance)
                else:
                    port_check(report, ref, spec, observed, datum, top, edits)
            except Invalid as exc:
                report.add(f"{ref}.fit", None, str(exc))


def check_webs(report, panel, edits):
    """Check the narrowest ligament between any two through-openings."""
    minimum = nm(panel["minimum_web"], "minimum_web", positive=True)
    require(len(panel["ports"]) >= 2, "minimum_web requires two or more ports")
    windows = {}
    for ref, spec in panel["ports"].items():
        require(isinstance(spec, dict), f"invalid port {ref}")
        windows[ref] = rectangle(edits.get(ref, spec.get("opening_xz")), ref)
    closest = None
    for a, b in combinations(sorted(windows), 2):
        l1, b1, r1, t1 = windows[a]
        l2, b2, r2, t2 = windows[b]
        dx = max(l1 - r2, l2 - r1, 0)
        dz = max(b1 - t2, b2 - t1, 0)
        candidate = (dx * dx + dz * dz, a, b)
        if closest is None or candidate < closest:
            closest = candidate
    squared, a, b = closest
    # Clearance rounds down, unlike the radial error, which rounds up.
    margin(report, f"web.{a}.{b}", math.isqrt(squared), minimum)

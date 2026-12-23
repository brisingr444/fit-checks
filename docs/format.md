# Coordinate and input contract · v1

Start with [panel.json](../examples/bench/panel.json) and
[board.json](../examples/bench/board.json). JSON must be UTF-8, at most 4 MiB
per file. No duplicates, expressions, NaN, infinity or numeric strings. Supply
distances in mm, angles in degrees, with up to six decimal places and absolute
values ≤ 1,000,000. Both documents require a revision token. References,
library identifiers and revisions are case-sensitive ASCII tokens beginning
with a letter or digit followed by letters, digits or `_@:+./-` (128 total).
Up to 256 entries per map. Avoid tabs or trailing spaces inside identifiers.

## Registration

Look from the outside of the front panel: X increases right, Y increases into
the case (the board extends away from you), Z increases up. This is
`right-in-up`. Both files use this same axis orientation. The panel defines
**datum_xy**, the board coordinates corresponding to the assembly XY origin.
Subtract it from each board XY. The panel's **board_top_z** locates the top
board surface in the assembly. Do not flip or rotate one input relative to the
other. No alignment is inferred. A common translation of the exported XY
coordinates and datum changes nothing; a shifted board alone is a real change.

## Mounts

For every contracted reference the panel gives the target standoff XY
and nominal drill diameter. The board gives the measured hole center XY
and drill diameter. A diameter must be positive and match exactly; this is
a design nominal, **not** a fabrication tolerance. Radial position error
must be at most the panel's nonnegative **mount_tolerance**. The reported
error rounds up to the nearest nanometre, so a miss cannot round to a pass.

## Ports

The candidate gives the footprint library ID, origin XY, front/back side and
rotation. Only front-facing (board top, F.Cu) footprints are supported; the
library ID and angle must match the panel. Angle comparison is modulo 360°.
A library ID is not a verification of the underlying footprint geometry.
Review footprint revisions independently.

The panel supplies an **opening_xz** rectangle `[left, bottom, right, top]`
in assembly coordinates. Use the smallest clear rectangle across the entire
wall thickness. The **plug** is either null (fit UNKNOWN) or:

| Field | Interpretation |
| --- | --- |
| offset_xyz | Signed offset from the mounted footprint origin at board top to the mating face center. Already expressed in assembly axes at the specified rotation; not rotated again. |
| envelope_wh | Positive maximum width and height of the swept rectangle centered on that point. Include overmold and the entire insertion travel across the wall. |
| tolerance_xyz | Nonnegative worst-case relative displacement on each axis. Include installation errors; mount tolerance is **not** added automatically. |
| clearance | Minimum residual gap on each X/Z edge after tolerances, nonnegative. |
| face_y | Inclusive `[min, max]` allowed depth of the mating face; its entire tolerance interval must be inside. |

Example: right clearance = right edge − mating center X − width/2 − X
tolerance. Margin = clearance − minimum. All four edges and both depth
bounds must pass. A negative margin indicates the shortfall, not necessarily
physical overlap. Arithmetic uses integer nanometres and half-nanometres.

A missing required measurement gives UNKNOWN. A changed footprint, side,
rotation or drill is a known FAIL. Unlisted references are out of scope.
Mount-only and port-only contracts are allowed; an empty contract is not.
Review the required list before freezing it. Use new revisions for changed
measurements, panel geometry or assumptions.

## Changing the panel, not the board

A port may opt in to mechanical edits by defining **opening_limit_xz**:
the largest permitted cutout rectangle, after reserving material around
features and edges. Derive it from a separate review of the panel; the
checker does not infer strength, distances to adjacent openings or wall
thickness. For example, see [the proposed opening](../examples/bench/revised-opening.json).
The optional `--openings` document names only the openings being changed.
Everything else, including board, datum, plug, mounting pattern and limits,
stays fixed. Unknown ports, missing permission, or extra fields block
acceptance. Each submitted opening must differ from the baseline. A negative
wall reserve means the hole exceeds the approved region, even if the plug fits.
Use `--openings-sha256` to bind that measurement file as well. A changed JSON
measurement is not proof of an edited CAD model; verify the exported revision.

## Compute an edit instead of guessing the opening size

```sh
python -m fit_checks suggest examples/bench/panel.json examples/bench/shifted.json \
  --revision proposed-01 --out opening-01.json
python -m fit_checks check examples/bench/panel.json examples/bench/shifted.json \
  --openings opening-01.json
```

The guarded change is X right 26.00 → **26.15 mm**, not a full recenter.
Each edge with a deficit moves outward by its shortfall, rounded up to the
next whole nanometre. The other edges remain unchanged. This is the minimum
axis-aligned expansion, not an optimization over translation, part choice
or wall geometry. The measurement model assumes a rectangular opening with
no corner radius, draft or chamfer. Add practical reserve to your reviewed
clearance and tolerance specification before using the tool.

For a panel with two or more ports, set **minimum_web** on the top-level
panel to a positive distance in mm. The reported web is the smallest
straight-line distance between any two rectangles, including diagonal
corner gaps. Overlapping or touching openings have zero web. Measurement
is rounded down to whole nanometres. This constraint is opt-in: omitting
it means **no inter-port material check**. It does not measure wall strength.

The proposal must stay within each edited port's **opening_limit_xz** and the
minimum web, if specified. A changed pose, depth or hole problem can't be
fixed by expanding the cutout. In these cases the command stops. It also
does not emit a proposal for an already passing panel or an unknown model.

On success the checker re-evaluates the serialized proposal against the full
contract before writing a **new** file. Its PASS applies to the proposed
dimensions, not the original panel. An existing file is never replaced.
Only consume the named output on exit 0; check its digest against the
openings entry in the report. Export the actual CAD dimensions independently
and recheck them; the tool does not modify the enclosure model.

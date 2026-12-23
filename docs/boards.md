# Which mechanical interfaces changed?

Use a known-good KiCad file as the baseline. No CAD runtime, network or panel
measurements are required. Install the optional reader first:

```sh
python -m pip install '.[kicad]'
fit-checks scan baseline.kicad_pcb
fit-checks diff baseline.kicad_pcb candidate.kicad_pcb --ref D3 --ref U4
```

**Scan** lists selected features with board-file coordinates, sides, rotations,
drill counts, footprint IDs and local cut counts. A successful scan means
the inventory completed, **not** that anything fits. Use it to decide if an
LED, relay, sensor or other part needs explicit protection with `--ref`.

**Diff** compares the union of detected features in both files plus every
explicitly named reference. A moved interface reports signed deltas in mm.
Run with `--json` to integrate it into a review job. Append `--base-sha256`
and `--board-sha256` to verify both file identities. See [trusted review](review.md).
No files are modified. Exit 0 = unchanged for these checks; 1 = changed;
2 = insufficient evidence or usage error.

## Scope

- Supported file stamps: 20241030, 20241229 and 20260206. Inputs up to 16 MiB
  each. This is a selected-field reader, not general KiCad validation.
- Automatically includes references J, P, SW, H, MH, HOLE, USB, CON, CN or
  BTN followed by digits and an optional letter. Also includes connectors,
  mounting holes and button switches identified by common footprint naming,
  and any footprint with a non-plated hole or its own Edge.Cuts geometry.
  A different naming convention may need **explicit refs**.
- Compares board thickness, board Edge.Cuts and selected features' library ID,
  side, XY, normalized rotation, local drills (including offset and oval
  geometry), and local Edge.Cuts. Dimensions are compared at 1 nm precision
  in the file's frame. A whole-board move is intentionally a change.
- Ignores UUIDs, stroke style, routing and net names. An ordering change
  between primitives, a reversed line or reversed arc does not change the
  result. Changing a polygon start point or splitting a segment may flag a
  change even when the finished shape is equivalent. Program text on
  Edge.Cuts or unsupported drawings block the comparison.
- Unlike the **check** command, this does not measure the clearance of a plug.
  It does not check copper pads, 3D assets, topology, electrical correctness,
  or the validity of a closed outline. An unchanged footprint ID is not
  proof of an unchanged shell. Do not substitute this for native checks.

## A practical example: a library migration

The KiCad multichannel mixer demo has an unrouted and a routed version.
The files examined here changed the library prefix on six connectors.
Strict comparison reports all six. If you've independently reviewed that
specific migration, approve only those namespaces:

```sh
fit-checks diff multichannel_mixer-unrouted.kicad_pcb multichannel_mixer.kicad_pcb \
  --library-map Connector_Audio=multichannel_mixer \
  --library-map 'Miscellaneous THD=multichannel_mixer'
```

The output retains those remaps. This cannot approve a different part name,
a moved port or a changed drill. Keep the allowed mapping under review,
not in candidate-controlled arguments. An alias isn't a wildcard.

By contrast, the stock ECC83 push-pull demo's two revisions change the
outline and eight interfaces, including a 1.905 mm X displacement on P5.
That is expected revision evidence, not a defect report against the design.

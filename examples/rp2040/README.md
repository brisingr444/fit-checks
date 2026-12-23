# Reading the RP2040 controller

A real board and an **illustrative** reference panel. The panel uses the board's
nominal datums as a regression baseline, not measurements of a physical enclosure.
Nothing here certifies that a plug fits.

1. From the repository root, install the optional reader in your environment:
   `python -m pip install '.[kicad]'`.
2. Save a local copy of the [pinned board](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/traceforge/rp2040-usb-controller/rp2040-usb-controller.kicad_pcb)
   as `rp2040.kicad_pcb`. See the [source and attribution](https://github.com/brisingr444/engineering-project-examples/blob/d2f82a7a033c4e99301dda42bdb4328188193049/traceforge/rp2040-usb-controller/ATTRIBUTION.md).
   Original project, footprint and model terms remain separate. This repo
   does not redistribute the board, models or libraries.
3. Run:

```sh
python -m fit_checks check examples/rp2040/panel.json rp2040.kicad_pcb \
  --board-sha256 2b04aee0b424cdcf24dd2333600549021ec0e0bba6aa1b1a1d752a02046e0662
```

**Expected: UNKNOWN, exit 2.** Four hole centers, four diameters and the
connector pose match. J1 is at X=26 mm, Y=9.1 mm relative to the chosen datum;
the panel's opening and board height are placeholders. An origin is not a
mating face. The board does not provide a verified mating transform, insertion
envelope, tolerances or allowable depth for your plug, so the plug is null.
Do not replace null with guesses. Review those inputs and derive a separate
panel from the actual mechanical design before checking a real installation.

## Reader boundary

The reader extracts only the requested references from modern .kicad_pcb
S-expressions (format stamps 20241030, 20241229 and 20260206, maximum 16 MiB). It
checks top-side connector footprint IDs and orientations, and supports
centered single round non-plated mounts only. A footprint may be excluded
from position exports; the four holes on this board are. Reading the source
avoids assuming their absence. No DRC, library lookup, schematic resolution,
board outline reconstruction, CAD launch, or 3D rendering occurs.

The optional parser is [sexpdata 1.0.2](https://pypi.org/project/sexpdata/1.0.2/)
(BSD-2-Clause, not vendored). The adapter keeps numeric atoms as decimals,
rejects ambiguous references and ignores unrelated geometry. Parsing selected
facts is not a full KiCad format validator. Use reviewed inputs and normal
resource isolation when processing untrusted submissions.

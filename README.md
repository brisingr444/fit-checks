# Fit Checks

**Will the plug still fit after this board revision?** Check a measured board against
a *fixed* panel. Find a hole that moved, the wrong connector orientation, or a
plug that passes through the centerline but clips the edge. Offline, no model,
CAD application, network, or account required for the JSON workflow.

## Choose the check

| Question | Command |
| --- | --- |
| Which connector and mounting references matter? | `scan` |
| Did a revision change the outline, drills or connector placement? | `diff` |
| How do I start from an existing board? | [`draft`](docs/boards.md#start-a-panel-from-a-reference-board) |
| Does the specified plug clear the wall? | `check` |
| What is the smallest permitted opening expansion? | `suggest` |

## Already have a KiCad project?

Use Python 3.10 or newer. From a checkout, in your own environment:


```sh
python -m pip install '.[kicad]'
fit-checks scan before.kicad_pcb
fit-checks diff before.kicad_pcb after.kicad_pcb
```

No JSON preparation is needed. See [board comparisons](docs/boards.md) for automatically protected parts,
cutout and drill changes, and how to include additional references. You can also [build a single offline command](docs/boards.md#a-portable-build-for-an-offline-review-station).

## Try it in a minute

From this checkout with Python 3.10 or newer, no installation:

```sh
python -m fit_checks check examples/bench/panel.json examples/bench/board.json
python -m fit_checks check examples/bench/panel.json examples/bench/shifted.json
```

The second command **should exit 1**. The synthetic socket moved 0.9 mm to the
right. A 10 mm plug in a 12 mm opening has just 0.10 mm left on that side.
The panel requires 0.25 mm:

```text
FAIL     J1.right: 0.1 mm, need ≥ 0.25 mm (margin -0.15 mm)
```

Try changing the socket X coordinate to 120.75 in a copy. The margin should
be exactly zero: it meets the requirement, with no reserve. Do not adjust
the requirement just to get a pass.

| Exit | Verdict | Meaning |
| --- | --- | --- |
| 0 | PASS | All specified checks passed. Only the features listed in the panel were checked. |
| 1 | FAIL | At least one known failure. Other checks can still be unknown. |
| 2 | UNKNOWN | No verified pass: missing, inconsistent, unsupported or unreadable input. Also the CLI usage error code. |

Use `--json` for machine-readable evidence. Reports include input digests,
revisions, rule and tool versions, actual measurements and individual margins.
You can install with `python -m pip install .` in your own environment for the
`fit-checks` command. See [the input guide](docs/format.md) to adapt the examples.

## Change the opening, not the board

Keep the shifted board and the same reviewed limits. Move just the right edge
of the opening by 0.4 mm:

```sh
python -m fit_checks check examples/bench/panel.json examples/bench/shifted.json \
  --openings examples/bench/revised-opening.json
```

Now the edge clears by 0.50 mm (0.25 mm to spare). Widening the opening
indefinitely isn't a fix: the checker also tests the permitted cutout boundary.

Prefer the smallest repair? Calculate it from the failing dimensions:

```sh
python -m fit_checks suggest examples/bench/panel.json examples/bench/shifted.json \
  --revision trial-1 --out trial-1.json
```

This produces a reviewable 0.15 mm expansion, then checks it before writing.
It will not propose a change outside the allowed cutout. For multi-port panels
you can [protect the material between openings](docs/format.md#compute-an-edit-instead-of-guessing-the-opening-size).

## Read a KiCad board

With the optional `kicad` extra, pass a supported `.kicad_pcb` file instead
of a measurement JSON. [Try the real RP2040 board](examples/rp2040/README.md):
nine known measurements pass but the plug fit correctly remains **UNKNOWN**.

## Check a change without moving the goalposts

Keep the reviewed panel, expected candidate digest and checker **outside**
the proposed edit. Run the trusted checker on inert input files. For example,
the pinned synthetic case is:

```sh
python -m fit_checks check examples/bench/panel.json examples/bench/board.json \
  --panel-sha256 0eefc0678b3ca04057e783fd2be4b09e7b205ee283f759a7831deb51406ae807 \
  --board-sha256 709b165c770b86879a4d93acde6aa72689c98ae39c5479288d3158c99c9b5bab \
  --json
```

In CI, supply both digests from a trusted revision or independent review step.
Computing the expected digest from a candidate just before running it only
demonstrates the option; it **does not** authenticate it. Without a pin, the
report explicitly labels the hash as observed. Don't treat a previous report
as proof of a new revision.

## Scope

This is a dimensional check, not 3D interference analysis. It assumes straight
insertion through a rectangular through-opening, a reviewed mating transform,
and a known plug envelope including its widest section at the panel. No
automated enclosure extraction, cable routing, deflection, electrical checks,
manufacturing approval or safety certification. A pass for a subset of parts
does not validate the entire assembly. All included dimensions are illustrative.

Run the tests with `python -m unittest discover`.

## Explore the reporting pattern

The [optional record checks](examples/records.md) show how the same small
reporting interface can reject a misleading RTL, power-flow or simulation
result. They run from source only. No external files are needed for the
synthetic board example or the core test suite.

## Contributing

This development preview is AI-assisted. The board fixture in
`examples/bench` is fictional. The linked public reference projects from
TraceForge, SiliconForge, Workcell Foundry and PowerSystem have separate
authorship, license and simulation disclosures. The panel workflow is intended
for mechanical reviews such as those in SynthCrew; the checker is independent
of those applications and is not proof of integration or external adoption.

[Bring a counterexample](CONTRIBUTING.md) · [Review automation](docs/review.md)
· [MIT license](LICENSE)

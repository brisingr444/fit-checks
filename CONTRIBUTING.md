# Contributing a useful failure case

Start with the smallest design where a review could make the wrong decision.
A contributor does not need a commercial CAD seat or AI account.

1. State the protected interface, the proposed change and what should stay fixed.
   Give the coordinate convention and units. Describe **how** the expected
   answer was obtained independently of the checker.
2. Use a synthetic or redistributable input with a pass, a near miss, and a
   missing-dimension control. For example: shifting the plug 0.75 mm should
   leave zero reserve; another micrometre should fail. Never publish a
   customer's board, project paths, provider transcripts or credentials.
3. Keep the contract outside the edited candidate. Include the smallest
   arrays that reproduce the issue. If the case requires a new field, explain
   why its absence cannot safely default to zero.
4. Run `python -m unittest discover`. The core is standard-library only.
   For native-board changes, use `python -m pip install '.[kicad]'` in a
   disposable environment, rerun discovery, and check that the reader tests
   run instead of skipping. No network is needed to run the suite.
5. Explain any assistance, sources, origin and rights. Contributions to the
   checker and newly authored synthetic fixtures must be suitable for the
   [MIT license](LICENSE). Do not add vendor models, licensed toolchains,
   third-party runtime binaries or entire downstream repositories.

## Good first investigations

- Can you reduce a real connector mismatch to two measured cross-sections
  without sharing your design? Provide expected edge margins, not just a screenshot.
- Do you have a minimal, legally shareable board with a slot or eccentric
  hole? Specify the actual geometric center and which uncertainty should block
  measurement. The current reader intentionally does not infer those offsets.
- Compare an exported measurement with a known board datum. Include one
  deliberately mirrored or wrongly scaled version that the reviewer can detect.

## Review checklist

Check changes in the trust boundary, precision, backwards compatibility,
output IDs and error paths. Preserve failures alongside unknowns. An optional
dependency must not become necessary to run JSON checks. Verify the exact
change, including a negative control, rather than relying on a green summary.
Use [the review recipe](docs/review.md) for repeatable automation.

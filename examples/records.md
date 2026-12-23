# Testing a claim without trusting a success message

These optional examples reuse the [report format](../fit_checks/evidence.py),
not the board geometry engine. They run from a source checkout and are not
shipped as CAD commands. They intentionally bind a small public case, not
arbitrary customer data. All input files stay local. There are no model calls.

Save the linked files unmodified into a scratch directory (below:
`.local`, ignored by Git), keeping the given filenames. The commands check
the exact published bytes before interpreting them; a mismatch returns
UNKNOWN, including after automatic newline conversion. Every command also
accepts `--json`. See [the checker](review.py) for the expected digests.

## SiliconForge · do all packets make it through?

- Save [simulation.txt](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/siliconforge/axi-stream-packet-switch/example-output/simulation.txt).
- Run `python -m examples.review rtl .local`.

Expect 194 in / 194 out before reset, two buffered packets flushed, then
4 in / 4 out. Counts must add up across all four lanes, not match each lane
individually: this is a switch. Conserved totals alone do not prove order,
data integrity or correct backpressure.

**Optional: run the real HDL bench and two deliberately broken copies.**
Save [axis_packet_switch.sv](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/siliconforge/axi-stream-packet-switch/rtl/axis_packet_switch.sv)
and [tb_axis_packet_switch.sv](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/siliconforge/axi-stream-packet-switch/tb/tb_axis_packet_switch.sv).
With trusted Icarus Verilog and vvp on PATH (tested on 12.0), run:

```sh
python -m examples.rtl_controls .local
```

This separate command compiles and runs pinned HDL in temporary storage;
it is not an HDL sandbox. The reference must pass first. A version that
advances on valid without ready must fail the stall assertion. A version
that releases its grant before the end of a frame must fail the grant-gap
assertion. Compilation errors and unrelated crashes do **not** count as
successful detections. The original sources and bench are never modified.
See [the original attribution](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/siliconforge/axi-stream-packet-switch/ATTRIBUTION.md).

## PowerSystem · are the results attached to the right case?

- Save [depot-results.csv](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/powersystem/industrial-distribution-grid/depot-results.csv).
- Run `python -m examples.review grid .local`.

The two snapshots must share the project but have distinct receipts.
Check scenario IDs, convergence, the 5 MVA branch rating, recorded violations,
and both B17 voltage and B16–B17 loading against the reference values
within 0.000001 in their respective units. Expected loading increases from
12.239405% to 73.490364%. These are [teaching snapshots](https://raw.githubusercontent.com/brisingr444/engineering-project-examples/d2f82a7a033c4e99301dda42bdb4328188193049/powersystem/industrial-distribution-grid/study-notes.md),
not a new solver run or an operational recommendation.

## Workcell Foundry · does an empty gripper count as success?

- Save [nominal-independent-grade.json](https://raw.githubusercontent.com/brisingr444/workcell-gantry-palletizer/916452464fa8e7a63190165816f9a301831e39a1/evidence/nominal-independent-grade.json)
  and [missing-part-independent-grade.json](https://raw.githubusercontent.com/brisingr444/workcell-gantry-palletizer/916452464fa8e7a63190165816f9a301831e39a1/evidence/missing-part-independent-grade.json).
- Run `python -m examples.review gantry .local`.

In the [recorded simulation](https://github.com/brisingr444/workcell-gantry-palletizer/tree/916452464fa8e7a63190165816f9a301831e39a1)
all six parts should be within 5 mm in the nominal run. In the missing-stock
run the correct result is **a fault**, six empty slots and an observed hold,
not a successful transfer. This checks the two independent grade summaries
for consistency. It does not regrade raw trajectories, simulate a robot,
execute a Workcell agent or validate physical safety.

## Adapting these examples

To support another project, start with its own reviewed reference and
known-bad counterpart. Do not simply update a digest until a failure goes
away. Verify upstream rights and provenance, expected units, scenario
identity and tool versions. [The tests](../tests/test_records.py) demonstrate
negative controls including swapped labels, false occupancy and packet loss.
External files are linked, not relicensed here.

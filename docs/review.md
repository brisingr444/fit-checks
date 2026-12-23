# Review a change in automation

## Decide what is trusted

Use an approved version of the checker installed outside the candidate tree,
a fixed panel and a candidate digest from the revision under review. Keep
verification commands and expected outcomes on the trusted side. A patch
must not be able to edit its own constraints, replace the checker, or supply
a report instead of the data. Run in a limited, disposable job with no
credentials or network needed. Only pass reviewed, regular input files.

Example shell step after the job has staged the two inputs. Run from the
trusted work directory, **not** a checkout controlled by a submitter:

```sh
set -eu
: "${PANEL_SHA256:?set approved panel digest}"
: "${BOARD_SHA256:?set selected board digest}"
python -I -m fit_checks check panel.json candidate.kicad_pcb \
    --panel-sha256 "$PANEL_SHA256" --board-sha256 "$BOARD_SHA256" \
    --json > review.json
```

Use the KiCad extra for this command or replace the board with measured JSON.
Save the report even if the step exits nonzero. Never pipe the invocation
through a formatter that masks its exit status. For a proposed cutout,
add both `--openings changes.json` and `--openings-sha256` with the approved
proposal digest. Hash the original bytes, not a reserialized document.

## Interpreting a report

- Expect `schema=fit-checks/report-v1`, `rule=panel-v1`, the trusted tool
  version and an input for each expected artifact. The version alone is
  not proof of which executable ran; record the installed build separately.
- Inputs describe a SHA-256 digest and binding: **observed** (no expectation),
  **pinned** (matches expectation), **mismatch** (blocked). A revision name is
  informative; the digest binds the bytes. Don't accept a mismatch or a
  missing pin when pins are required. Hashes alone do not authenticate authors.
- Each check has an ID, status and detail. Numeric rules add observed values,
  limits and margins in mm. Positive margins have reserve, zero meets the
  inclusive threshold and negative margins fail. Hole position errors round
  outwards by less than 1 nm. A pose mismatch suppresses derived clearances.
- A gate should require exit 0 **and** a fresh PASS for the intended scope.
  FAIL takes precedence over UNKNOWN. Look at individual checks: a damaged
  hole and an unmeasured plug can occur together. A malformed invocation may
  yield an error rather than JSON; it never grants approval.
- A passing check alone does not prove an edit was completed. For a repair,
  demonstrate the previous failure and compare the same rule on the changed
  candidate. Inspect resulting native files independently. A different
  problem, such as an initially correct design, needs a different acceptance
  test. Never treat a synthetic pass as product qualification.

### Suggested first trial

Take one historical interface regression with known measurements. Ask a
reviewer to calculate one margin without the tool and to diagnose the failing
edge from the report. Record setup time, whether it reproduced the mistake,
whether an unchanged good revision stayed green, and what the reviewer
actually decided. If it adds no useful information, record that too. No
telemetry or data upload is required.

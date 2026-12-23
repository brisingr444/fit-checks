"""Check recorded results, not a new engineering run. See examples/records.md."""

from __future__ import annotations

import argparse
import csv
import io
import re
from decimal import Decimal
from pathlib import Path

from fit_checks.evidence import Invalid, Report, document, read_file, require

# Small, frozen inputs from public examples, not generated using the candidate.
PINS = {
    "simulation.txt": "6d963b7b30e0ef4a3c9359375e346f98bb1b59e23375892b24f2560a222bd080",
    "depot-results.csv": "d80fcb0e3f4ea203d4b7fb7a00845c3324e6ec7756432c1b9e6f1333f0b27927",
    "nominal-independent-grade.json": "e12dff53b6d42733181774bece3f09a4e1db47221c0c4fe225d0c94118abb6fc",
    "missing-part-independent-grade.json": "e0ccda1763c705a8ddb85c33312d7a5296766e8ee4e5fab4a7bc5e9e863f8b04",
}


def packets(report, data):
    """Check drained epochs separately; the two flushed packets never reach an output."""
    lines = data.decode().splitlines()
    counts = {}
    for line in lines:
        if line.startswith("epoch "):
            match = re.fullmatch(
                r"epoch ([12]) (port [0-3]|total) packets in=(\d+) out=(\d+)", line
            )
            require(match is not None, "malformed epoch record")
            epoch, key, sent, received = match.groups()
            require((epoch, key) not in counts, "duplicate epoch record")
            counts[epoch, key] = int(sent), int(received)
    require(len(counts) == 10, "incomplete packet counts")
    for epoch, expected in [("1", 194), ("2", 4)]:
        total = counts[epoch, "total"]
        lanes = [counts[epoch, f"port {n}"] for n in range(4)]
        sums = tuple(map(sum, zip(*lanes)))
        report.add(
            f"epoch.{epoch}",
            sums == total == (expected, expected),
            f"lane sums {sums}, reported {total}, expected {expected} each way",
        )
    report.add(
        "reset",
        lines.count("reset flushed beats=2 completed input packets=2") == 1,
        "two buffered packets must be flushed on reset",
    )
    clean = not any("FATAL" in line or "ERROR" in line for line in lines)
    report.add(
        "bench",
        clean and lines.count("PASS axis_packet_switch") == 1,
        "one success marker and no error markers",
    )


def grid(report, data):
    """Check two balanced snapshots, never substitute one for the other."""
    reader = csv.DictReader(io.StringIO(data.decode("utf-8-sig")))
    rows = list(reader)
    require(len(rows) == 2, "expected two grid rows")
    by_name = {row["case"]: row for row in rows}
    require(len(by_name) == 2, "duplicate case")
    require(
        rows[0]["project_sha256"] == rows[1]["project_sha256"]
        and rows[0]["receipt_sha256"] != rows[1]["receipt_sha256"],
        "require the same project and different study receipts",
    )
    for name, case_id, voltage, load in [
        ("Baseline", "1", "0.996896", "12.239405"),
        ("Depot plus sun", "2", "0.987806", "73.490364"),
    ]:
        row = by_name[name]
        v = Decimal(row["B17_voltage_pu"])
        branch = Decimal(row["B16_B17_loading_percent"])
        report.add(
            f"grid.{case_id}.study",
            row["scenario_id"] == case_id
            and row["converged"] == "true"
            and Decimal(row["rate_mva"]) == 5
            and row["recorded_violations"] == "0",
            f"{name}: scenario {case_id}, converged, 5 MVA, no recorded violations required",
        )
        report.add(
            f"grid.{case_id}.snapshot",
            abs(v - Decimal(voltage)) <= Decimal("0.000001")
            and abs(branch - Decimal(load)) <= Decimal("0.000001"),
            f"{name}: B17 {v:.6f} pu; B16-B17 {branch:.6f} % at recorded rating",
        )


def gantry(report, nominal_data, fault_data):
    """A correctly detected fault is a test success, not a successful pick."""
    normal, missing = document(nominal_data), document(fault_data)
    require(
        normal["schema"] == "workcell.gantry-independent-grade/v1"
        and missing["schema"] == "workcell.gantry-fault-independent-grade/v1",
        "wrong grade type",
    )
    require(
        normal["raw_observations_sha256"] != missing["raw_observations_sha256"],
        "scenarios reused the same observations",
    )
    errors = normal["position_errors_m"]
    require(set(errors) == {f"Cube{i}" for i in range(6)}, "expected six part errors")
    maximum = max(errors.values())
    report.add(
        "gantry.placement",
        min(errors.values()) >= 0
        and maximum == normal["max_position_error_m"]
        and maximum <= Decimal("0.005")
        and normal["slot_reuse_count"] == 0,
        f"maximum error {maximum * 1000:.3f} mm; limit 5 mm; no slot reuse allowed",
    )
    fault = missing["fault"]
    occupancy = fault["occupancy"]
    report.add(
        "gantry.missing-stock",
        fault["event"] == "fault"
        and fault["reason"] == "MISSING_PART_OR_UNCONFIRMED_GRASP"
        and len(occupancy) == 6
        and all(v is False for v in occupancy)
        and missing["post_fault_observed_s"] >= 7,
        "expected fault, six empty slots and at least 7 s of post-fault observation",
    )
    for name, result, required in [
        ("nominal", normal, {"six_placed", "settled", "full_observations"}),
        ("missing", missing, {"no_false_occupancy", "measured_hold", "no_further_motion_state"}),
    ]:
        checks = result["checks"]
        report.add(
            f"gantry.{name}.grade",
            result["verdict"] == "PASS"
            and required <= checks.keys()
            and all(v is True for v in checks.values()),
            "required independent grade assertions must be present and true",
        )


CASES = {
    "rtl": (packets, ["simulation.txt"]),
    "grid": (grid, ["depot-results.csv"]),
    "gantry": (gantry, ["nominal-independent-grade.json", "missing-part-independent-grade.json"]),
}


def replay(case: str, folder: Path) -> Report:
    report = Report(f"recorded-{case}-v1")
    inspect, names = CASES[case]
    try:
        inputs = []
        for name in names:
            data = read_file(folder / name)
            report.bind(name, data, PINS[name])
            inputs.append(data)
        inspect(report, *inputs)
    except (OSError, Invalid, ValueError, KeyError, TypeError, ArithmeticError, csv.Error) as exc:
        report.add("evidence", None, str(exc))
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("case", choices=CASES)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    report = replay(args.case, args.folder)
    print(report.render(args.json))
    return report.exit_code


if __name__ == "__main__":
    raise SystemExit(main())

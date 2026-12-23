import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from examples import review, rtl_controls
from fit_checks.evidence import Invalid, Report


def grade(function, *data):
    report = Report("test")
    function(report, *data)
    return report.verdict


class RecordedCaseTests(unittest.TestCase):
    def test_success_marker_cannot_hide_packet_loss(self):
        lines = []
        for epoch, count in [(1, 194), (2, 4)]:
            for lane in range(4):
                n = count - 3 if lane == 0 else 1
                lines.append(f"epoch {epoch} port {lane} packets in={n} out={n}")
            lines.append(f"epoch {epoch} total packets in={count} out={count}")
            if epoch == 1:
                lines.append("reset flushed beats=2 completed input packets=2")
        data = ("\n".join(lines) + "\nPASS axis_packet_switch\n").encode()
        self.assertEqual(grade(review.packets, data), "PASS")
        lost = data.replace(b"out=191", b"out=190")
        self.assertEqual(grade(review.packets, lost), "FAIL")
        self.assertEqual(grade(review.packets, data + b"FATAL: timeout"), "FAIL")
        with self.assertRaises(Invalid):
            grade(review.packets, data + data)

    def test_grid_checks_scenario_binding_not_just_convergence(self):
        data = (
            b"case,scenario_id,converged,B17_voltage_pu,B16_B17_loading_percent,"
            b"rate_mva,recorded_violations,project_sha256,receipt_sha256\n"
            b"Baseline,1,true,0.996896,12.239405,5,0,project,first\n"
            b"Depot plus sun,2,true,0.987806,73.490364,5,0,project,second\n"
        )
        self.assertEqual(grade(review.grid, data), "PASS")
        for before, after in [
            (b",2,true", b",1,true"),
            (b",5,0", b",4,0"),
            (b"73.490364", b"12.239405"),
            (b"true", b"false"),
        ]:
            self.assertEqual(grade(review.grid, data.replace(before, after)), "FAIL")
        with self.assertRaises(Invalid):
            grade(review.grid, data.replace(b"second", b"first"))

    def test_successful_fault_detection_is_not_a_successful_pick(self):
        nominal = {
            "schema": "workcell.gantry-independent-grade/v1",
            "position_errors_m": {f"Cube{i}": 0.004 for i in range(6)},
            "max_position_error_m": 0.004,
            "slot_reuse_count": 0,
            "verdict": "PASS",
            "raw_observations_sha256": "first",
            "checks": {"six_placed": True, "settled": True, "full_observations": True},
        }
        fault = {
            "schema": "workcell.gantry-fault-independent-grade/v1",
            "post_fault_observed_s": 7.12,
            "fault": {
                "event": "fault",
                "reason": "MISSING_PART_OR_UNCONFIRMED_GRASP",
                "occupancy": [False] * 6,
            },
            "verdict": "PASS",
            "raw_observations_sha256": "second",
            "checks": {
                "no_false_occupancy": True,
                "measured_hold": True,
                "no_further_motion_state": True,
            },
        }

        def run():
            return grade(review.gantry, json.dumps(nominal).encode(), json.dumps(fault).encode())

        self.assertEqual(run(), "PASS")
        fault["fault"]["occupancy"][1] = True
        self.assertEqual(run(), "FAIL")
        fault["fault"]["occupancy"][1] = False
        nominal["position_errors_m"]["Cube5"] = 0.006
        self.assertEqual(run(), "FAIL")

    def test_modified_record_and_unpinned_hdl_do_not_run(self):
        with TemporaryDirectory() as tmp:
            folder = Path(tmp)
            for name in ["simulation.txt", "axis_packet_switch.sv", "tb_axis_packet_switch.sv"]:
                (folder / name).write_bytes(b"PASS")
            for report in (review.replay("rtl", folder), rtl_controls.run(folder)):
                self.assertEqual(report.verdict, "UNKNOWN")
                self.assertIn("SHA-256 mismatch", report.checks[0]["detail"])

    def test_mutations_must_have_one_target(self):
        for label, (before, after, _) in rtl_controls.DEFECTS.items():
            self.assertEqual(rtl_controls.inject(before, label), after)
            with self.assertRaises(Invalid):
                rtl_controls.inject(before + before, label)

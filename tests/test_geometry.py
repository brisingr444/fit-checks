import json
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path

from fit_checks.evidence import Invalid, Report, document
from fit_checks.geometry import evaluate

EXAMPLE = Path(__file__).resolve().parents[1] / "examples" / "bench"


def run_case(panel, board):
    report = Report("panel-v1", {"board": {}, "panel": {}})
    try:
        evaluate(report, panel, board)
    except Invalid as exc:
        report.add("input", None, str(exc))
    return report


def checks(report):
    return {c["id"]: c for c in report.checks}


class FitTests(unittest.TestCase):
    def setUp(self):
        self.panel = document((EXAMPLE / "panel.json").read_bytes())
        self.board = document((EXAMPLE / "board.json").read_bytes())
        self.plug = self.panel["ports"]["J1"]["plug"]
        self.port = self.board["ports"]["J1"]

    def check(self):
        return run_case(self.panel, self.board)

    def test_nominal(self):
        report = self.check()
        self.assertEqual(report.verdict, "PASS")
        self.assertEqual(len(report.checks), 11)
        self.assertEqual(checks(report)["J1.left"]["observed_mm"], 1)
        self.assertEqual(checks(report)["J1.top"]["margin_mm"], 0.65)
        json.dumps(report.as_dict(), allow_nan=False)

    def test_radial_not_axis_aligned(self):
        self.board["mounts"]["H2"]["xy"] = [Decimal("135.08"), Decimal("75.08")]
        report = self.check()
        self.assertEqual(report.verdict, "FAIL")
        self.assertEqual(checks(report)["H2.center"]["observed_mm"], 0.113138)
        self.assertEqual(checks(report)["J1.pose"]["status"], "PASS")

    def test_tolerance_boundary_and_one_nanometre_miss(self):
        hole = self.board["mounts"]["H1"]
        hole["xy"] = [Decimal("105.06"), Decimal("75.08")]
        self.assertEqual(self.check().verdict, "PASS")
        hole["xy"][1] += Decimal("0.000001")
        self.assertEqual(self.check().verdict, "FAIL")

    def test_mount_drill(self):
        self.board["mounts"]["H1"]["drill"] = 2
        self.assertEqual(checks(self.check())["H1.drill"]["status"], "FAIL")

    def test_registration_is_not_a_best_fit(self):
        original = self.check()
        self.panel["datum_xy"] = [0, 0]
        self.assertEqual(self.check().verdict, "FAIL")
        for group in ("mounts", "ports"):
            for feature in self.board[group].values():
                x, y = feature["xy"]
                feature["xy"] = [x - 100, y - 70]
        self.assertEqual(self.check().checks, original.checks)

    def test_all_face_boundaries(self):
        for axis, low, high, offset, delta in [
            (0, "left", "right", "0", "0.75"),
            (1, "near", "far", "-5", "0.1"),
            (2, "bottom", "top", "3", "0.65"),
        ]:
            for sign, face in ((-1, low), (1, high)):
                with self.subTest(face=face):
                    vector = self.plug["offset_xyz"]
                    vector[axis] = Decimal(offset) + sign * Decimal(delta)
                    report = self.check()
                    self.assertEqual(report.verdict, "PASS")
                    self.assertEqual(checks(report)[f"J1.{face}"]["margin_mm"], 0)
                    vector[axis] += sign * Decimal("0.000001")
                    miss = self.check()
                    self.assertEqual(miss.verdict, "FAIL")
                    self.assertEqual(checks(miss)[f"J1.{face}"]["margin_mm"], -0.000001)
                    vector[axis] = Decimal(offset)

    def test_odd_width_does_not_round_to_a_pass(self):
        self.plug["envelope_wh"][0] = Decimal("11.500001")
        self.assertEqual(checks(self.check())["J1.left"]["margin_mm"], -0.0000005)

    def test_second_port_and_missing_requirement(self):
        self.panel["ports"]["J2"] = deepcopy(self.panel["ports"]["J1"])
        self.assertEqual(self.check().verdict, "UNKNOWN")
        self.board["ports"]["J2"] = deepcopy(self.port)
        self.board["ports"]["J2"]["xy"][0] += 2
        report = self.check()
        self.assertEqual(report.verdict, "FAIL")
        self.assertEqual(checks(report)["J2.right"]["observed_mm"], -1)

    def test_wrong_pose_blocks_offset(self):
        self.port["rotation_deg"] = -180
        self.assertEqual(self.check().verdict, "PASS")
        for name, value in (("side", "back"), ("footprint", "wrong"), ("rotation_deg", 0)):
            old = self.port[name]
            self.port[name] = value
            report = self.check()
            self.assertEqual(report.verdict, "FAIL")
            self.assertNotIn("J1.left", checks(report))
            self.port[name] = old

    def test_known_failure_not_masked_by_missing_port(self):
        self.board["ports"].clear()
        self.assertEqual(self.check().verdict, "UNKNOWN")
        self.board["mounts"]["H1"]["drill"] = 3
        self.assertEqual(self.check().verdict, "FAIL")

    def test_invalid_evidence_is_never_green(self):
        for target, name, value in [
            (self.panel, "units", "in"),
            (self.board, "revision", ""),
            (self.board, "frame", "ambiguous"),
            (self.panel, "mount_tolerance", -1),
            (self.port, "xy", [True, 75]),
            (self.port, "xy", ["120", 75]),
            (self.port, "xy", [Decimal("1e99999999"), 75]),
            (self.plug, "clearance", None),
            (self.plug, "envelope_wh", [0, 6]),
            (self.plug, "face_y", [1, -1]),
            (self.plug, "tolerance_xyz", [0, 0, -1]),
            (self.plug, "offset_xyz", [0, 1]),
            (self.panel["ports"]["J1"], "plug", None),
        ]:
            with self.subTest(name=name, value=value):
                old = target[name]
                target[name] = value
                self.assertEqual(self.check().verdict, "UNKNOWN")
                target[name] = old

    def test_empty_contract(self):
        self.panel.update(mounts={}, ports={})
        self.assertEqual(self.check().verdict, "UNKNOWN")

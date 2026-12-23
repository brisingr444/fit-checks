import hashlib
import json
import subprocess
import sys
import unittest
from copy import deepcopy
from decimal import Decimal
from pathlib import Path
from tempfile import TemporaryDirectory

from fit_checks.evidence import Report, document
from fit_checks.proposal import suggest
from .test_geometry import EXAMPLE, checks, run_case


class Proposals(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "edit.json"
        self.panel = document((EXAMPLE / "panel.json").read_bytes())
        self.board = document((EXAMPLE / "shifted.json").read_bytes())
        self.jack = self.panel["ports"]["J1"]

    def run_suggestion(self):
        report = Report("panel-v1", {"panel": {}, "board": {}})
        return suggest(report, self.panel, self.board, self.path, "new-panel")

    def test_minimal_feasible_repair_does_not_mutate_inputs(self):
        before = deepcopy((self.panel, self.board))
        report = self.run_suggestion()
        self.assertEqual(report.verdict, "PASS")
        self.assertEqual(
            document(self.path.read_bytes())["openings"]["J1"], [14, 2, Decimal("26.15"), 10]
        )
        self.assertEqual(checks(report)["J1.right"]["margin_mm"], 0)
        self.assertEqual((self.panel, self.board), before)

    def test_half_nanometre_bound_rounds_out_not_in(self):
        self.board["ports"]["J1"]["xy"][0] = 120
        self.jack["plug"]["envelope_wh"][0] = Decimal("11.500001")
        report = self.run_suggestion()
        self.assertEqual(report.verdict, "PASS")
        proposed = document(self.path.read_bytes())
        self.assertEqual(
            proposed["openings"]["J1"], [Decimal("13.999999"), 2, Decimal("26.000001"), 10]
        )
        self.assertEqual(checks(report)["J1.left"]["margin_mm"], 0.0000005)

    def test_fixed_constraint_blocks_all_output(self):
        self.jack["opening_limit_xz"][2] = Decimal("26.14")
        report = self.run_suggestion()
        self.assertEqual(checks(report)["J1.wall_reserve"]["margin_mm"], -0.01)
        self.assertFalse(self.path.exists())

    def test_do_not_address_depth_by_making_hole_bigger(self):
        self.board["ports"]["J1"]["xy"][1] += 1
        report = self.run_suggestion()
        self.assertEqual(report.verdict, "FAIL")
        self.assertIn("J1.far", checks(report)["proposal"]["detail"])
        self.assertFalse(self.path.exists())

    def test_unknown_and_unchanged_never_produce_an_edit(self):
        self.board["ports"]["J1"]["xy"][0] = 120
        self.assertNotEqual(self.run_suggestion().verdict, "PASS")
        self.jack["plug"] = None
        self.assertEqual(self.run_suggestion().verdict, "UNKNOWN")
        self.assertFalse(self.path.exists())

    def two_ports(self):
        second = deepcopy(self.jack)
        second["opening_xz"] = [27, 2, 39, 10]
        second["opening_limit_xz"] = [26, 1, 40, 11]
        self.panel["ports"]["J2"] = second
        self.panel["minimum_web"] = Decimal("0.9")
        self.board["ports"]["J2"] = {**self.board["ports"]["J1"], "xy": [133, 75]}

    def test_two_valid_ports_must_also_leave_enough_material(self):
        self.two_ports()
        before = run_case(self.panel, self.board)
        self.assertEqual(checks(before)["web.J1.J2"]["margin_mm"], 0.1)
        report = self.run_suggestion()
        self.assertEqual(report.verdict, "FAIL")
        self.assertEqual(checks(report)["web.J1.J2"]["margin_mm"], -0.05)
        self.assertFalse(self.path.exists())

    def test_web_includes_diagonal_and_overlap(self):
        self.two_ports()
        second = self.panel["ports"]["J2"]
        second["opening_xz"] = [29, 14, 41, 22]

        def clearance():
            return checks(run_case(self.panel, self.board))["web.J1.J2"]["observed_mm"]

        self.assertEqual(clearance(), 5)
        second["opening_xz"] = [20, 2, 31, 10]
        self.assertEqual(clearance(), 0)

    def test_recheck_written_proposal_and_refuse_overwrite(self):
        common = [EXAMPLE / "panel.json", EXAMPLE / "shifted.json"]

        def run(*args):
            return subprocess.run(
                [sys.executable, "-m", "fit_checks", *args, "--json"],
                capture_output=True,
                timeout=8,
            )

        args = ["suggest", *common, "--out", self.path, "--revision", "R2"]
        first = run(*args)
        self.assertEqual(first.returncode, 0, first.stderr)
        data = self.path.read_bytes()
        pin = hashlib.sha256(data).hexdigest()
        self.assertEqual(json.loads(first.stdout)["inputs"]["openings"]["sha256"], pin)
        verified = run("check", *common, "--openings", self.path, "--openings-sha256", pin)
        self.assertEqual(verified.returncode, 0, verified.stderr)
        self.assertNotEqual(run(*args).returncode, 0)
        self.assertEqual(data, self.path.read_bytes())

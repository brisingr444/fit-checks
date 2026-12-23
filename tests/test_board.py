import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fit_checks.board import compare, inventory, library_map, read
from fit_checks.evidence import Invalid, Report
from .test_kicad import HAS_READER, HOLE, PORT

LINE = '(gr_line (start 0 0) (end 10 0) (layer "Edge.Cuts") (uuid "one"))'
ARC = '(gr_arc (start 10 0) (mid 15 5) (end 10 10) (layer "Edge.Cuts"))'
R = '(footprint "Lab:Res" (layer "F.Cu") (at 3 4) (property "Reference" "R1"))'
BOARD = f"""(kicad_pcb (version 20241229) (general (thickness 1.6))
    {HOLE} {PORT} {R} {LINE} {ARC})"""


def diff(candidate, *, base=BOARD, extra=(), aliases=()):
    refs = set(extra)
    report = Report("diff")
    compare(
        report,
        read(base.encode(), refs),
        read(candidate.encode(), refs),
        refs,
        aliases=library_map(aliases),
    )
    return report


@unittest.skipUnless(HAS_READER, "requires the kicad extra")
class Changes(unittest.TestCase):
    def test_translation_and_signed_delta(self):
        report = diff(BOARD.replace("120 75", "119.100001 76"))
        item = next(i for i in report.checks if i["id"] == "J1")
        self.assertEqual((item["dx_mm"], item["dy_mm"]), (-0.899999, 1))
        self.assertEqual(report.verdict, "FAIL")

    def test_revision_noise(self):
        other = (
            BOARD.replace("20241229", "20260206")
            .replace("-180", "180")
            .replace("one", "other")
            .replace("(start 0 0) (end 10 0)", "(start 10 0) (end 0 0)")
            .replace(ARC, '(gr_arc (start 10 10) (mid 15 5) (end 10 0) (layer "Edge.Cuts"))')
        )
        self.assertEqual(diff(other).verdict, "PASS")

    def test_scope(self):
        moved = BOARD.replace("(at 3 4)", "(at 3 5)")
        self.assertEqual(diff(moved).verdict, "PASS")
        self.assertEqual(diff(moved, extra=["R1"]).verdict, "FAIL")
        self.assertEqual(diff(moved, extra=["R2"]).verdict, "UNKNOWN")

    def test_shape_and_interface_regressions(self):
        for old, new in [
            (LINE, LINE + LINE),
            ("mid 15 5", "mid 15.1 5"),
            ("1.6", "1.61"),
            ("2.7", "2.8"),
            ("(at 0 0)", "(at 1 0)"),
            ("-180", "90"),
            (PORT, ""),
            (PORT, PORT.replace("J1", "J2")),
            ("F.Cu", "B.Cu"),
            ("(drill 2.7)", "(drill oval 2.7 2.9)"),
            (HOLE, HOLE.replace("H1", "AX3")),
        ]:
            with self.subTest(new=new):
                self.assertEqual(diff(BOARD.replace(old, new)).verdict, "FAIL")

    def test_footprint_cutout_selects_unusual_reference(self):
        cut = R[:-1] + LINE.replace("gr_line", "fp_line") + ")"
        old = BOARD.replace(R, cut)
        new = old.replace(cut, cut.replace("end 10", "end 11"))
        report = diff(new, base=old)
        self.assertEqual(report.verdict, "FAIL")
        self.assertTrue(next(c for c in report.checks if c["id"] == "R1")["cut_change"])

    def test_circles_and_rectangles(self):
        shapes = '(gr_circle (center 3 3) (end 2 3) (layer "Edge.Cuts")) (gr_rect (start 0 0) (end 5 5) (layer "Edge.Cuts"))'
        base = BOARD.replace(LINE, shapes)
        self.assertEqual(diff(base.replace("end 2 3", "end 3 2"), base=base).verdict, "PASS")
        self.assertEqual(diff(base.replace("end 5 5", "end 6 5"), base=base).verdict, "FAIL")

    def test_map_does_not_mask_a_move_or_substitution(self):
        other = BOARD.replace("Lab:Socket", "Team:Socket")
        self.assertEqual(diff(other).verdict, "FAIL")
        self.assertEqual(diff(other, aliases=["Lab=Team"]).verdict, "PASS")
        self.assertEqual(diff(other.replace("120", "121"), aliases=["Lab=Team"]).verdict, "FAIL")
        self.assertEqual(
            diff(other.replace("Socket", "Plug"), aliases=["Lab=Team"]).verdict, "FAIL"
        )
        with self.assertRaises(Invalid):
            library_map(["Foo=Bar", "Foo=Baz"])

    def test_ambiguous_and_unmeasurable(self):
        for other in [BOARD.replace(PORT, PORT + PORT), BOARD.replace("gr_arc", "gr_unsupported")]:
            with self.assertRaises(Invalid):
                diff(other)
        empty = BOARD.replace(LINE, "").replace(ARC, "")
        self.assertEqual(diff(empty, base=empty).verdict, "UNKNOWN")

    def test_inventory(self):
        report = Report("scan")
        inventory(report, read(BOARD.encode(), set()), set())
        self.assertEqual([c["id"] for c in report.checks], ["inventory", "H1", "J1"])
        self.assertEqual(report.checks[1]["drill_count"], 1)

    def test_cli(self):
        with TemporaryDirectory() as directory:
            p = Path(directory) / "before.kicad_pcb"
            p.write_text(BOARD)
            for args, code in [
                (("scan", p), 0),
                (("diff", p, p), 0),
                (("diff", p, p, "--base-sha256", "wrong"), 2),
            ]:
                run = subprocess.run(
                    [sys.executable, "-m", "fit_checks", *args, "--json"],
                    capture_output=True,
                    timeout=8,
                )
                self.assertEqual(run.returncode, code, run.stderr)
                self.assertEqual(json.loads(run.stdout)["rule"], f"kicad-{args[0]}-v1")

"""Use small S-expression fragments so no third-party board files are required."""

import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fit_checks.evidence import Invalid, document
from fit_checks.kicad import measure

from .test_cli import PANEL, command
from .test_geometry import run_case

HAS_READER = importlib.util.find_spec("sexpdata") is not None

HOLE = """(footprint "Lab:Mount"
    (at 105 75) (layer "F.Cu") (attr exclude_from_pos_files)
    (property "Reference" "H1")
    (pad "" np_thru_hole circle (at 0 0) (drill 2.7)))"""
PORT = """(footprint "Lab:Socket" (at 120 75 -180) (layer "F.Cu")
    (property "Reference" "J1"))"""
DATA = f"""(kicad_pcb (version 20260206)
    {HOLE}
    {HOLE.replace("H1", "H2").replace("105", "135")}
    {PORT})"""


class ReaderInterface(unittest.TestCase):
    def test_cli(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "candidate.kicad_pcb"
            path.write_text(DATA, encoding="utf-8")
            result = command(PANEL, path, "--json")
            output = json.loads(result.stdout)
            if HAS_READER:
                self.assertEqual(result.returncode, 0, output)
                self.assertEqual(output["inputs"]["board"]["adapter"], "kicad-placement-v1")
            else:
                self.assertEqual(result.returncode, 2)
                self.assertIn("optional extra", result.stdout)


@unittest.skipUnless(HAS_READER, "requires the kicad extra")
class NativeBoard(unittest.TestCase):
    def setUp(self):
        self.panel = document(PANEL.read_bytes())

    def read(self, text):
        return measure(text.encode(), self.panel)

    def test_excluded_holes_and_quoted_labels(self):
        board = self.read(DATA)
        self.assertEqual(set(board["mounts"]), {"H1", "H2"})
        self.assertEqual(board["ports"]["J1"]["xy"], [120, 75])
        self.assertEqual(run_case(self.panel, board).verdict, "PASS")

    def test_round_hole_moves_in_v9(self):
        board = self.read(DATA.replace("20260206", "20241229").replace("105 ", "105.100001 "))
        self.assertEqual(run_case(self.panel, board).verdict, "FAIL")

    def test_back_or_replaced_connector(self):
        for change in [PORT.replace("F.Cu", "B.Cu"), PORT.replace("Socket", "Other")]:
            board = self.read(DATA.replace(PORT, change))
            self.assertEqual(run_case(self.panel, board).verdict, "FAIL")

    def test_missing_connector(self):
        board = self.read(DATA.replace(PORT, ""))
        self.assertEqual(run_case(self.panel, board).verdict, "UNKNOWN")

    def test_ambiguous_geometry_and_unsupported_syntax(self):
        for old, new in [
            ("(version 20260206)", "(version 1)"),
            ("kicad_pcb", '"kicad_pcb"'),
            ("H2", "H1"),
            ("(at 0 0)", "(at 0.1 0)"),
            ("(drill 2.7)", "(drill oval 2 3)"),
            ("(drill 2.7)", "(drill 2.7 (offset 0.2 0))"),
            ("(at 120 75 -180)", "(at 120 75 -180) (at 2 2)"),
            ("(at 120 75 -180)", '(at "120" 75 -180)'),
            ("np_thru_hole", "thru_hole"),
            ("(property", "(propx"),
        ]:
            with self.subTest(change=new), self.assertRaises(Invalid):
                self.read(DATA.replace(old, new))
        for invalid in [DATA + DATA, DATA[:-1], '("', "()", "(", ""]:
            with self.assertRaises(Invalid):
                self.read(invalid)

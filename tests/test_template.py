import importlib.util
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from fit_checks.evidence import Invalid, document
from fit_checks.template import template
from .test_geometry import run_case
from .test_kicad import DATA, HAS_READER
from fit_checks.kicad import measure


@unittest.skipUnless(HAS_READER, "requires kicad extra")
class Draft(unittest.TestCase):
    def test_datum_uses_first_named_mount(self):
        panel = template(DATA.encode(), ["H1", "H2"], ["J1"], "H2")
        self.assertEqual(panel["datum_xy"], [135, 75])
        self.assertEqual(panel["mounts"]["H1"]["xy"], [-30, 0])
        self.assertEqual(panel["ports"]["J1"]["rotation_deg"], -180)
        self.assertIsNone(panel["ports"]["J1"]["plug"])
        panel = document(json.dumps(panel).encode())
        self.assertEqual(run_case(panel, measure(DATA.encode(), panel)).verdict, "UNKNOWN")

    def test_unverified_draft_inputs(self):
        for args in [
            (["H2", "H2"], ["J1"], "H2"),
            (["H2"], ["J1"], "H1"),
            (["H1"], ["J2"], "H1"),
            (["J1"], ["H1"], "J1"),
        ]:
            with self.assertRaises(Invalid):
                template(DATA.encode(), *args)

    def test_cli_refuses_overwrite(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            f = root / "bench.kicad_pcb"
            f.write_text(DATA)
            out = root / "draft.json"
            args = [
                sys.executable,
                "-m",
                "fit_checks",
                "draft",
                f,
                "--datum",
                "H1",
                "--mount",
                "H2",
                "--port",
                "J1",
                "--out",
                out,
                "--json",
            ]
            for code in (0, 2):
                p = subprocess.run(args, capture_output=True, timeout=10)
                self.assertEqual(p.returncode, code, p.stderr)
                self.assertEqual(json.loads(p.stdout)["rule"], "draft-v1")
                self.assertIsNone(document(out.read_bytes())["mount_tolerance"])


class OfflineBuild(unittest.TestCase):
    def test_invalid_parser_wheel_never_packaged(self):
        tool = Path(__file__).resolve().parents[1] / "tools" / "portable.py"
        spec = importlib.util.spec_from_file_location("portable", tool)
        builder = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(builder)
        with TemporaryDirectory() as tmp:
            w = Path(tmp) / "wrong.whl"
            w.write_bytes(b"not the parser")
            with self.assertRaisesRegex(ValueError, "pinned"):
                builder.build(w)

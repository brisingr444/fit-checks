import hashlib
import json
import subprocess
import sys
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from .test_geometry import EXAMPLE

PANEL = EXAMPLE / "panel.json"
BOARD = EXAMPLE / "board.json"


def command(*args):
    return subprocess.run(
        [sys.executable, "-m", "fit_checks", "check", *args],
        capture_output=True,
        text=True,
        encoding="utf-8",
        timeout=10,
    )


class CliTests(unittest.TestCase):
    def test_text(self):
        result = command(PANEL, BOARD)
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("PASS  panel-v1", result.stdout)
        self.assertIn("synthetic-panel-1", result.stdout)

    def test_narrow_gap_on_repeat(self):
        args = (PANEL, EXAMPLE / "shifted.json", "--json")
        result = command(*args)
        self.assertEqual(result.returncode, 1, result.stderr)
        self.assertEqual(command(*args).stdout, result.stdout)
        output = json.loads(result.stdout)
        self.assertEqual(output["schema"], "fit-checks/report-v1")
        self.assertEqual(output["verdict"], "FAIL")
        bad = [c for c in output["checks"] if c["status"] != "PASS"]
        self.assertEqual(len(bad), 1)
        self.assertEqual(bad[0]["id"], "J1.right")
        self.assertEqual(bad[0]["observed_mm"], 0.1)
        self.assertEqual(bad[0]["margin_mm"], -0.15)

    def test_input_binding(self):
        approved = hashlib.sha256(PANEL.read_bytes()).hexdigest()
        board = hashlib.sha256(BOARD.read_bytes()).hexdigest()
        flags = ("--panel-sha256", approved, "--board-sha256", board, "--json")
        good = command(PANEL, BOARD, *flags)
        self.assertEqual(good.returncode, 0)
        self.assertTrue(json.loads(good.stdout)["inputs"]["panel"]["pinned"])
        stale = command(PANEL, EXAMPLE / "shifted.json", *flags)
        self.assertEqual(stale.returncode, 2)
        self.assertIn("board: SHA-256 mismatch", stale.stdout)
        self.assertFalse(json.loads(stale.stdout)["inputs"]["board"]["pinned"])
        mismatch = command(PANEL, BOARD, "--panel-sha256", "0" * 64)
        self.assertIn("[mismatch]", mismatch.stdout)
        self.assertNotIn("[pinned]", mismatch.stdout)
        with TemporaryDirectory() as tmp:
            relaxed = Path(tmp) / "changed.json"
            relaxed.write_bytes(PANEL.read_bytes().replace(b"0.25", b"0.01"))
            result = command(relaxed, BOARD, *flags)
            self.assertEqual(result.returncode, 2)
            self.assertIn("panel: SHA-256 mismatch", result.stdout)

    def test_malformed_inputs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "data.json"
            for data in (None, b'{"a":1,"a":2}', b'{"n":NaN}', b"[]", b"\xff", b"[" * 1600):
                if data:
                    path.write_bytes(data)
                result = command(PANEL, path, "--json")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(json.loads(result.stdout)["verdict"], "UNKNOWN")

    def test_panel_change_isolated_from_board_and_limits(self):
        args = [PANEL, EXAMPLE / "shifted.json", "--json", "--openings"]
        revised = EXAMPLE / "revised-opening.json"
        changed = command(*args, revised)
        output = json.loads(changed.stdout)
        self.assertEqual(changed.returncode, 0, output)
        right = next(c for c in output["checks"] if c["id"] == "J1.right")
        self.assertEqual(right["margin_mm"], 0.25)
        self.assertEqual(output["inputs"]["openings"]["revision"], "right-edge-plus-0.4")
        self.assertEqual(command(*args, revised, "--openings-sha256", "0" * 64).returncode, 2)
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "proposal.json"
            for updates, status, reason in [
                ({"openings": {"J1": [14, 2, 28, 10]}}, 1, "wall_reserve"),
                ({"openings": {"J1": [14, 2, 26, 10]}}, 1, "unchanged"),
                ({"openings": {"J2": [14, 2, 26, 10]}}, 2, "contracted ports"),
                ({"mount_tolerance": 10}, 2, "unexpected"),
                ({"openings": {}}, 2, "contracted ports"),
                ({"openings": {"J1": [14, 2, 14, 10]}}, 2, "positive width"),
            ]:
                with self.subTest(updates=updates):
                    proposal = json.loads(revised.read_text())
                    proposal.update(updates)
                    path.write_text(json.dumps(proposal))
                    result = command(*args, path)
                    self.assertEqual(result.returncode, status, result.stdout)
                    self.assertIn(reason, result.stdout)

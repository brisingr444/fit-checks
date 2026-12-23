"""Command-line entry point. Human and machine interfaces share the same verdict."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .evidence import Invalid, Report, document, read_file
from .geometry import evaluate


def check(args) -> Report:
    report = Report("panel-v1")
    try:
        panel_data = read_file(args.panel)
        report.bind("panel", panel_data, args.panel_sha256)
        panel = document(panel_data)
        board_data = read_file(args.board)
        report.bind("board", board_data, args.board_sha256)
        board = document(board_data)
        evaluate(report, panel, board)
    except (Invalid, OSError) as exc:
        report.add("input", None, str(exc))
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="fit-checks", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)
    cmd = commands.add_parser("check", help="compare a board to a fixed panel")
    cmd.set_defaults(run=check)
    cmd.add_argument("panel", type=Path, help="reviewed panel JSON")
    cmd.add_argument("board", type=Path, help="candidate board JSON")
    cmd.add_argument("--panel-sha256", help="trusted digest of the frozen panel")
    cmd.add_argument("--board-sha256", help="expected candidate digest")
    cmd.add_argument("--json", action="store_true", help="emit a versioned JSON report")
    args = parser.parse_args(argv)
    report = args.run(args)
    output = report.render(args.json)
    sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    return report.exit_code

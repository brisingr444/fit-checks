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
        native = args.board.suffix.lower() == ".kicad_pcb"
        board_data = read_file(args.board, 16 * 1024 * 1024) if native else read_file(args.board)
        report.bind("board", board_data, args.board_sha256)
        if native:
            from .kicad import measure

            board = measure(board_data, panel)
            report.inputs["board"]["adapter"] = "kicad-placement-v1"
        else:
            board = document(board_data)
        proposal = None
        if args.openings is not None:
            data = read_file(args.openings)
            report.bind("openings", data, args.openings_sha256)
            proposal = document(data)
        elif args.openings_sha256 is not None:
            raise Invalid("--openings-sha256 requires --openings")
        evaluate(report, panel, board, proposal)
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
    cmd.add_argument("board", type=Path, help="candidate board JSON or .kicad_pcb")
    cmd.add_argument("--panel-sha256", help="trusted digest of the frozen panel")
    cmd.add_argument("--board-sha256", help="expected candidate digest")
    cmd.add_argument("--openings", type=Path, help="review a proposed panel cutout change")
    cmd.add_argument("--openings-sha256", help="expected opening proposal digest")
    cmd.add_argument("--json", action="store_true", help="emit a versioned JSON report")
    args = parser.parse_args(argv)
    report = args.run(args)
    output = report.render(args.json)
    sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    return report.exit_code

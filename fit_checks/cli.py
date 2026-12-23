"""Command-line entry point. Human and machine interfaces share the same verdict."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

from . import __version__
from .evidence import Invalid, Report, document, read_file
from .geometry import evaluate, token
from .template import draft
from .proposal import suggest
from .board import compare, inventory, library_map, read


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
        if args.action == "suggest":
            return suggest(report, panel, board, args.out, args.revision)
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


def board_review(args) -> Report:
    report = Report(f"kicad-{args.action}-v1")
    try:
        extra = {token(ref, "additional reference") for ref in args.ref}

        def load(name):
            data = read_file(getattr(args, name), 16 * 1024 * 1024)
            report.bind(name, data, getattr(args, name + "_sha256"))
            result = read(data, extra)
            report.inputs[name]["format"] = result.version
            return result

        if args.action == "scan":
            inventory(report, load("board"), extra)
        else:
            compare(
                report, load("base"), load("board"), extra, aliases=library_map(args.library_map)
            )
    except (Invalid, OSError) as exc:
        report.add("input", None, str(exc))
    return report


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="fit-checks", description=__doc__)
    parser.add_argument("--version", action="version", version=__version__)
    commands = parser.add_subparsers(required=True)
    for command, description in [
        ("check", "compare a board to a fixed panel"),
        ("suggest", "write a minimal feasible cutout revision for review"),
    ]:
        cmd = commands.add_parser(command, help=description)
        cmd.set_defaults(run=check, action=command)
        cmd.add_argument("panel", type=Path, help="reviewed panel JSON")
        cmd.add_argument("board", type=Path, help="candidate board JSON or .kicad_pcb")
        cmd.add_argument("--panel-sha256", help="trusted digest of the frozen panel")
        cmd.add_argument("--board-sha256", help="expected candidate digest")
        if command == "check":
            cmd.add_argument("--openings", type=Path, help="review a proposed panel cutout change")
            cmd.add_argument("--openings-sha256", help="expected opening proposal digest")
        else:
            cmd.add_argument("--revision", required=True, help="new proposal revision")
            cmd.add_argument("--out", type=Path, required=True, help="new file (never overwritten)")
        cmd.add_argument("--json", action="store_true", help="emit a versioned JSON report")
    for command, help_text in [
        ("scan", "list mechanical interfaces on a native KiCad board"),
        ("diff", "detect mechanical changes between native KiCad revisions"),
    ]:
        cmd = commands.add_parser(command, help=help_text)
        cmd.set_defaults(run=board_review, action=command)
        if command == "diff":
            cmd.add_argument("base", type=Path, help="trusted .kicad_pcb")
            cmd.add_argument(
                "--library-map",
                action="append",
                default=[],
                metavar="FROM=TO",
                help="approve a specific library namespace change, not a footprint change",
            )
            cmd.add_argument("--base-sha256", help="expected baseline digest")
        cmd.add_argument("board", type=Path, help="candidate .kicad_pcb")
        cmd.add_argument("--board-sha256", help="expected candidate digest")
        cmd.add_argument(
            "--ref", action="append", default=[], help="also check this reference (repeatable)"
        )
        cmd.add_argument("--json", action="store_true")
    cmd = commands.add_parser(
        "draft", help="extract an incomplete panel template from a reference board"
    )
    cmd.set_defaults(run=draft)
    cmd.add_argument("board", type=Path)
    cmd.add_argument("--board-sha256")
    cmd.add_argument("--datum", required=True, help="mounting hole that defines the XY origin")
    cmd.add_argument(
        "--mount", action="append", default=[], help="additional mounting hole (repeatable)"
    )
    cmd.add_argument(
        "--port", action="append", required=True, help="connector to include (repeatable)"
    )
    cmd.add_argument("--out", required=True, type=Path, help="new JSON file")
    cmd.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    report = args.run(args)
    output = report.render(args.json)
    sys.stdout.buffer.write((output + "\n").encode("utf-8", errors="backslashreplace"))
    return report.exit_code

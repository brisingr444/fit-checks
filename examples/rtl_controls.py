"""Opt-in Icarus controls. Only compile the two reviewed, digest-pinned HDL sources."""

from __future__ import annotations

import argparse
import subprocess
from pathlib import Path
from tempfile import TemporaryDirectory

from fit_checks.evidence import Invalid, Report, read_file, require

from .review import packets

RTL = "060addad791f2a17566638b1759109ec7452b9ff75764d7b3aed3e7e0c69320a"
BENCH = "a601df26e164e4f2f231e473806368684d155a70f2c21e270d774c8debf3bd8b"
DEFECTS = {
    "stall": (
        "wire transfer = valid && m_axis_tready[o];",
        "wire transfer = valid;",
        "output 0 changed while stalled",
    ),
    "split": ("if (transfer && m_axis_tlast[o])", "if (transfer)", "grant lost in valid gap"),
}


def inject(source: str, name: str) -> str:
    old, new, _ = DEFECTS[name]
    require(source.count(old) == 1, "ambiguous mutation site")
    return source.replace(old, new)


def run(folder: Path) -> Report:
    report = Report("rtl-negative-controls-v1")
    try:
        source = read_file(folder / "axis_packet_switch.sv")
        bench = read_file(folder / "tb_axis_packet_switch.sv")
        report.bind("rtl", source, RTL)
        report.bind("testbench", bench, BENCH)
        with TemporaryDirectory() as tmp:
            work = Path(tmp)
            (work / "tb.sv").write_bytes(bench)
            for name in ("reference", *DEFECTS):
                candidate = source.decode()
                if name != "reference":
                    candidate = inject(candidate, name)
                (work / "dut.sv").write_bytes(candidate.encode())
                subprocess.run(
                    [
                        "iverilog",
                        "-g2012",
                        "-s",
                        "tb_axis_packet_switch",
                        "-o",
                        "dut.vvp",
                        "dut.sv",
                        "tb.sv",
                    ],
                    cwd=work,
                    check=True,
                    timeout=15,
                    stdout=subprocess.DEVNULL,
                )
                sim = subprocess.run(
                    ["vvp", "dut.vvp", "+TRACE=trace.vcd"],
                    cwd=work,
                    timeout=15,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.STDOUT,
                )
                if name == "reference":
                    report.add(
                        "reference.exit", sim.returncode == 0, f"simulation exit {sim.returncode}"
                    )
                    if sim.returncode != 0:
                        break
                    packets(report, sim.stdout)
                    if report.verdict != "PASS":
                        break
                else:
                    expected = DEFECTS[name][2]
                    caught = sim.returncode > 0 and any(
                        line.startswith("FATAL:") and expected in line
                        for line in sim.stdout.decode().splitlines()
                    )
                    report.add(f"reject.{name}", caught, f"require fatal: {expected}")
    except (Invalid, OSError, ValueError, subprocess.SubprocessError) as exc:
        report.add("controls", None, str(exc))
    return report


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    result = run(args.folder)
    print(result.render(args.json))
    raise SystemExit(result.exit_code)

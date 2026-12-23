"""Create one reproducible, offline Python zip application from an approved parser wheel."""

from __future__ import annotations

import argparse
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
PARSER_SHA256 = "b39c918f055a85c5c35c1d4f7930aabb176bd29016e5ba5692e7e849914b2a1a"
SOURCES = (
    "__init__",
    "__main__",
    "cli",
    "board",
    "evidence",
    "geometry",
    "kicad",
    "template",
    "proposal",
)


def build(wheel: Path) -> bytes:
    with wheel.open("rb") as source:
        data = source.read(1024 * 1024)
        if source.read(1) or sha256(data).hexdigest() != PARSER_SHA256:
            raise ValueError("expected the pinned sexpdata 1.0.2 wheel")
    contents = {
        "__main__.py": b"from fit_checks.cli import main\nraise SystemExit(main())\n",
        "LICENSE": (ROOT / "LICENSE").read_bytes(),
    }
    for module in SOURCES:
        path = f"fit_checks/{module}.py"
        contents[path] = (ROOT / path).read_bytes()
    with ZipFile(BytesIO(data)) as parser:
        contents["sexpdata.py"] = parser.read("sexpdata.py")
        contents["licenses/sexpdata-1.0.2.txt"] = parser.read("sexpdata-1.0.2.dist-info/LICENSE")

    out = BytesIO()
    # Explicit, sorted allowlist. No workspace paths, timestamps or platform modes.
    with ZipFile(out, "w") as bundle:
        for path, payload in sorted(contents.items()):
            info = ZipInfo(path)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            bundle.writestr(info, payload)
    return out.getvalue()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("wheel", type=Path, help="sexpdata-1.0.2-py3-none-any.whl")
    parser.add_argument("output", type=Path, help="new .pyz file")
    args = parser.parse_args()
    try:
        payload = build(args.wheel)
        with args.output.open("xb") as dest:
            dest.write(payload)
    except (ValueError, OSError) as exc:
        parser.error(str(exc))
    print(sha256(payload).hexdigest(), args.output.name)


if __name__ == "__main__":
    main()

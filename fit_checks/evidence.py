"""Bounded input, provenance and deterministic results. No network or model calls."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass, field
from decimal import Decimal
from pathlib import Path

from . import __version__


class Invalid(ValueError):
    """There isn't enough trustworthy input for this rule."""


def require(ok: bool, message: str) -> None:
    if not ok:
        raise Invalid(message)


def read_file(path: Path, limit: int = 4 * 1024 * 1024) -> bytes:
    require(path.is_file(), "expected a regular file")
    with path.open("rb") as source:
        data = source.read(limit + 1)
    require(len(data) <= limit, f"file exceeds {limit} bytes")
    return data


def digest(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _pairs(items):
    obj = {}
    for key, value in items:
        require(key not in obj, f"duplicate key {key!r}")
        obj[key] = value
    return obj


def _nonfinite(value):
    raise Invalid("non-finite number")


def document(data: bytes) -> dict:
    try:
        obj = json.loads(
            data.decode("utf-8-sig"),
            parse_float=Decimal,
            parse_constant=_nonfinite,
            object_pairs_hook=_pairs,
        )
    except (RecursionError, ArithmeticError, UnicodeError, ValueError) as exc:
        raise Invalid(f"invalid JSON: {exc}") from exc
    require(isinstance(obj, dict), "expected a JSON object")
    return obj


@dataclass
class Report:
    rule: str
    inputs: dict = field(default_factory=dict)
    checks: list[dict] = field(default_factory=list)

    def bind(self, name: str, data: bytes, expected: str | None = None) -> str:
        actual = digest(data)
        binding = (
            "observed" if expected is None else ("pinned" if expected == actual else "mismatch")
        )
        self.inputs[name] = {"sha256": actual, "pinned": binding == "pinned", "binding": binding}
        require(expected is None or expected == actual, f"{name}: SHA-256 mismatch")
        return actual

    def add(self, name: str, passed: bool | None, detail: str, **values) -> None:
        status = "UNKNOWN" if passed is None else ("PASS" if passed else "FAIL")
        self.checks.append({"id": name, "status": status, "detail": detail, **values})

    @property
    def verdict(self) -> str:
        states = {c["status"] for c in self.checks}
        if "FAIL" in states:
            return "FAIL"
        return "PASS" if states == {"PASS"} else "UNKNOWN"

    def as_dict(self) -> dict:
        return {
            "schema": "fit-checks/report-v1",
            "version": __version__,
            "rule": self.rule,
            "verdict": self.verdict,
            "inputs": self.inputs,
            "checks": self.checks,
        }

    def render(self, as_json: bool) -> str:
        if as_json:
            return json.dumps(self.as_dict(), indent=2, allow_nan=False, sort_keys=True)
        lines = [f"{self.verdict}  {self.rule}  ·  fit-checks {__version__}"]
        for name, entry in self.inputs.items():
            state = entry["binding"]
            rev = entry.get("revision", "")
            lines.append(f"  {name} {rev} [{state}] sha256:{entry['sha256']}")
        for c in self.checks:
            lines.append(f"  {c['status']:7}  {c['id']}: {c['detail']}")
        return "\n".join(lines)

    @property
    def exit_code(self) -> int:
        return {"PASS": 0, "FAIL": 1, "UNKNOWN": 2}[self.verdict]

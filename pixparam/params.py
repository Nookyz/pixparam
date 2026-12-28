"""Read, write and compare parameter files."""

from __future__ import annotations

import math
import re
import struct
from dataclasses import dataclass, field
from pathlib import Path

from .errors import ToolError

# MAVLink and AP_Param limit parameter names to 16 characters.
NAME_RE = re.compile(r"[A-Z][A-Z0-9_]{0,15}")

REL_TOL = 1e-6
ABS_TOL = 1e-8

# FORMAT_VERSION=0 triggers a full parameter reset on boot;
# SYSID_SW_MREV is an internal version in old firmware. Never embed or write
# them, even when the exclusion rules are disabled.
FORBIDDEN = frozenset({"FORMAT_VERSION", "SYSID_SW_MREV"})


@dataclass
class ParamFile:
  values: dict[str, float]
  fmt: str
  read_only: set[str] = field(default_factory=set)


def to_f32(value: float) -> float:
  """Convert to float32, the form in which the board sends values."""
  try:
    return struct.unpack("<f", struct.pack("<f", value))[0]
  except OverflowError:
    raise ToolError(f"Value {value} does not fit in float32") from None


def values_equal(a: float, b: float, rel: float = REL_TOL, abs_: float = ABS_TOL) -> bool:
  a, b = to_f32(a), to_f32(b)
  if a == b:
    return True
  # Compare integers (bit masks, IDs) exactly: a relative tolerance would
  # hide a low-bit change in a large number.
  if a.is_integer() and b.is_integer():
    return False
  return math.isclose(a, b, rel_tol=rel, abs_tol=abs_)


def format_value(value: float) -> str:
  """Shortest text that restores the same float32."""
  value = to_f32(value)
  if not math.isfinite(value):
    raise ToolError(f"Invalid parameter value: {value}")
  if value.is_integer() and abs(value) < 1e15:
    return str(int(value))
  for digits in range(1, 10):
    text = f"{value:.{digits}g}"
    if to_f32(float(text)) == value:
      return text
  return repr(value)


def _parse_value(text: str, where: str) -> float:
  try:
    value = float(text)
  except ValueError:
    raise ToolError(f"{where}: not a number: {text!r}") from None
  if not math.isfinite(value):
    raise ToolError(f"{where}: invalid value {text!r}")
  return to_f32(value)


def parse_text(text: str, source: str = "<text>") -> ParamFile:
  """Parse parameters in Mission Planner, MAVProxy/ArduPilot or QGC format.

  An unrecognized line is an error, not something to skip.
  """
  values: dict[str, float] = {}
  read_only: set[str] = set()
  formats: set[str] = set()
  vehicle: tuple[str, str] | None = None

  for number, raw in enumerate(text.splitlines(), 1):
    where = f"{source}, line {number}"
    line = raw.split("#", 1)[0].strip()
    if not line:
      continue

    qgc = line.split("\t")
    if len(qgc) == 5 and qgc[0].strip().isdigit() and qgc[1].strip().isdigit():
      formats.add("QGroundControl")
      this = (qgc[0].strip(), qgc[1].strip())
      if vehicle is not None and this != vehicle:
        raise ToolError(
          f"{where}: the file has parameters of several devices "
          f"({'/'.join(vehicle)} and {'/'.join(this)}); keep only one"
        )
      vehicle = this
      name, value_text = qgc[2].strip(), qgc[3].strip()
    else:
      formats.add("Mission Planner")
      parts = [p for p in re.split(r"[,=\s]+", line) if p]
      if len(parts) == 3 and parts[2] == "@READONLY":
        read_only.add(parts[0])
      elif len(parts) != 2:
        raise ToolError(f"{where}: expected NAME,VALUE, got {raw.strip()!r}")
      name, value_text = parts[0], parts[1]

    if not NAME_RE.fullmatch(name):
      raise ToolError(f"{where}: invalid parameter name {name!r}")
    value = _parse_value(value_text, where)
    if name in values and not values_equal(values[name], value):
      raise ToolError(
        f"{where}: {name} is set twice with different values "
        f"({format_value(values[name])} and {format_value(value)})"
      )
    values[name] = value

  if len(formats) > 1:
    raise ToolError(f"{source}: the file mixes Mission Planner and QGroundControl formats")
  if not values:
    raise ToolError(f"{source}: no parameters found")
  return ParamFile(values, formats.pop(), read_only)


def load_file(path: str | Path) -> ParamFile:
  path = Path(path)
  try:
    text = path.read_bytes().decode("utf-8-sig")
  except OSError as exc:
    raise ToolError(f"Could not read {path}: {exc.strerror}") from None
  except UnicodeDecodeError:
    raise ToolError(f"{path}: not a UTF-8 text file") from None
  return parse_text(text, str(path))


def write_file(
  path: str | Path,
  values: dict[str, float],
  comments: list[str] | None = None,
  force: bool = False,
) -> None:
  """Write a file in Mission Planner format. Existing files are not overwritten."""
  path = Path(path)
  if path.suffix.lower() in (".apj", ".px4"):
    raise ToolError(f"{path}: parameters cannot be written to a firmware file")
  lines = [f"# {c}" for c in comments or []]
  lines += [f"{name},{format_value(values[name])}" for name in sorted(values)]
  try:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w" if force else "x", encoding="utf-8", newline="\n") as f:
      f.write("\n".join(lines) + "\n")
  except FileExistsError:
    raise ToolError(f"{path} already exists; choose another name or use --force") from None
  except OSError as exc:
    raise ToolError(f"Could not write {path}: {exc.strerror}") from None

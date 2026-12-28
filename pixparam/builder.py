"""Build an .apj with new default values."""

from __future__ import annotations

import os
import struct
import tempfile
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType

from . import apj
from .errors import ToolError
from .params import FORBIDDEN, format_value, values_equal


def merge_embedded(text: str, overrides: dict[str, float]) -> str:
  """Apply overrides to embedded text, keeping comments and @READONLY."""
  left = dict(overrides)
  lines = []
  for line in text.split("\n"):
    parts = apj.split_line(line)
    if len(parts) >= 2 and parts[0] in overrides:
      name = parts[0]
      left.pop(name, None)
      suffix = " @READONLY" if len(parts) > 2 and parts[2] == "@READONLY" else ""
      line = f"{name}={format_value(overrides[name])}{suffix}"
    lines.append(line)
  while lines and not lines[-1].strip():
    lines.pop()
  lines += [f"{name}={format_value(left[name])}" for name in sorted(left)]
  return "\n".join(lines) + "\n"


@dataclass
class BuildResult:
  expected: dict[str, float]
  read_only: set[str]
  replaced: dict[str, tuple[float, float]]
  added: dict[str, float]
  used: int
  max_len: int
  crc_updated: bool


def check_output_path(source: Path, output: Path, output_dir: Path, force: bool) -> Path:
  resolved, root = output.resolve(), output_dir.resolve()
  if not resolved.is_relative_to(root) or resolved == root:
    raise ToolError(f"Firmware can only be written to the folder {root}")
  if resolved.suffix.lower() != ".apj":
    raise ToolError(f"{output}: the output name must end with .apj")
  if resolved.exists():
    if resolved.samefile(source):
      raise ToolError("The output is the source firmware itself, which must not be changed")
    if not force:
      raise ToolError(f"{output} already exists; choose another name or use --force")
  return resolved


def build(
  source: Path,
  overrides: dict[str, float],
  output: Path,
  tool: ModuleType,
  output_dir: Path,
  force: bool = False,
  allow_bad_crc: bool = False,
) -> BuildResult:
  fw = apj.load_firmware(source)
  apj.require_unsigned(fw)
  output = check_output_path(source, output, output_dir, force)

  forbidden = FORBIDDEN & overrides.keys()
  if forbidden:
    raise ToolError(f"These parameters must not be embedded: {', '.join(sorted(forbidden))}")
  if fw.descriptor and not fw.descriptor.crc_ok and not allow_bad_crc:
    raise ToolError(
      f"{source}: image CRC mismatch. The file is corrupted or was already modified "
      "by a program that did not update the CRC. Use the original file; if you are sure "
      "you know the reason, add --allow-bad-crc."
    )

  embedded = apj.read_embedded(tool, source)
  if embedded is None:
    raise ToolError(f"{source}: no area for embedded parameters (see inspect for details)")
  before = apj.parse_embedded(embedded.text)
  text = merge_embedded(embedded.text, overrides)
  size = len(text.encode("ascii"))
  if size > embedded.max_len:
    raise ToolError(
      f"Parameters do not fit: {size} bytes needed, the firmware has {embedded.max_len}. "
      "Shorten the diff or transfer some parameters with the apply command."
    )

  output.parent.mkdir(parents=True, exist_ok=True)
  # Work on a copy next to the output: no failure can leave behind
  # a broken output file or a modified original.
  with tempfile.TemporaryDirectory(dir=output.parent, prefix=".build-") as tmp:
    work = Path(tmp) / "work.apj"
    work.write_bytes(source.read_bytes())
    param_file = Path(tmp) / "defaults.parm"
    param_file.write_text(text, encoding="ascii", newline="\n")

    defaults = apj.open_defaults(tool, work)
    with apj.quiet_apj_tool():
      defaults.set_file(str(param_file))
    if fw.descriptor:
      # apj_tool.py does not update the CRC, and bootloaders built with
      # AP_CHECK_FIRMWARE_ENABLED refuse an image with a bad CRC. Compute it like
      # set_app_descriptor in Tools/ardupilotwaf/chibios.py.
      image = bytearray(defaults.firmware)
      at = fw.descriptor.crc_offset
      struct.pack_into("<II", image, at, *apj.descriptor_crcs(bytes(image), at))
      defaults.firmware = bytes(image)
    with apj.quiet_apj_tool():
      defaults.save()

    expected = {**before.values, **overrides}
    _check_result(fw, embedded, work, tool, expected, before.read_only)
    os.replace(work, output)

  return BuildResult(
    expected=expected,
    read_only=before.read_only,
    replaced={
      n: (before.values[n], v)
      for n, v in sorted(overrides.items())
      if n in before.values and not values_equal(before.values[n], v)
    },
    added={n: v for n, v in sorted(overrides.items()) if n not in before.values},
    used=size,
    max_len=embedded.max_len,
    crc_updated=fw.descriptor is not None,
  )


def _check_result(
  fw: apj.Firmware,
  embedded: apj.Embedded,
  path: Path,
  tool: ModuleType,
  expected: dict[str, float],
  read_only: set[str],
) -> None:
  """Reread the finished file and make sure only the intended parts changed."""

  def fail(why: str) -> None:
    raise ToolError(f"Output verification failed ({why}); the file was not saved")

  new = apj.load_firmware(path)
  result = apj.read_embedded(tool, path)
  if result is None:
    fail("parameter area not found")
  parsed = apj.parse_embedded(result.text)
  if parsed.values != expected or parsed.read_only != read_only:
    fail("embedded parameters differ from the expected ones")
  if new.descriptor and not new.descriptor.crc_ok:
    fail("wrong CRC")
  if {**new.meta, "image": None} != {**fw.meta, "image": None}:
    fail(".apj fields changed")

  allowed = [(embedded.offset + 18, embedded.offset + 20 + embedded.max_len)]
  if fw.descriptor:
    allowed.append((fw.descriptor.crc_offset, fw.descriptor.crc_offset + 8))
  old_image, new_image = bytearray(fw.image), bytearray(new.image)
  for start, end in allowed:
    old_image[start:end] = new_image[start:end] = bytes(end - start)
  if old_image != new_image:
    fail("firmware code changed")

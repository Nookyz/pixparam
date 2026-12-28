"""Work with .apj firmware files.

Only ArduPilot's apj_tool.py reads and modifies the embedded parameter area.
This module adds checks around it and the CRC update that apj_tool.py lacks.
"""

from __future__ import annotations

import base64
import contextlib
import importlib.util
import io
import json
import re
import struct
import zlib
from dataclasses import dataclass
from pathlib import Path
from types import ModuleType
from typing import Any

from .errors import ToolError
from .params import NAME_RE, to_f32

DEFAULT_APJ_TOOL = (
  Path(__file__).resolve().parent.parent / "third_party" / "ardupilot" / "apj_tool.py"
)

# libraries/AP_CheckFirmware/AP_CheckFirmware.h
SIG_UNSIGNED = bytes.fromhex("40a2e4f164689106")
SIG_SIGNED = bytes.fromhex("41a3e5f265699207")
# Fields after the signature: crc1, crc2, image_size, git_hash; then version_major.
UNSIGNED_BODY = 16

VERSION_RE = re.compile(
  rb"(?:ArduCopter|ArduPlane|ArduRover|APMrover2|Rover|ArduSub|Blimp|AntennaTracker)"
  rb" V\d+\.\d+[\w.\-]*"
)
# The line buffer in AP_Param::load_param_defaults is 100 bytes including the NUL.
MAX_LINE = 99


@dataclass
class Descriptor:
  crc_offset: int
  crc_ok: bool
  version: str
  board_id: int


@dataclass
class Firmware:
  path: Path
  meta: dict[str, Any]
  image: bytes
  signed: bool
  descriptor: Descriptor | None

  @property
  def versions(self) -> list[str]:
    return sorted({m.decode("ascii") for m in VERSION_RE.findall(self.image)})


@dataclass
class Embedded:
  text: str
  max_len: int
  offset: int

  @property
  def used(self) -> int:
    return len(self.text.encode("ascii"))


@dataclass
class EmbeddedParams:
  values: dict[str, float]
  read_only: set[str]
  ignored: list[str]


def crc32_ardupilot(data: bytes) -> int:
  """ArduPilot's crc32_small(0, ...): no initial or final inversion."""
  return zlib.crc32(data, 0xFFFFFFFF) ^ 0xFFFFFFFF


def descriptor_crcs(image: bytes, crc_offset: int) -> tuple[int, int]:
  return (
    crc32_ardupilot(image[:crc_offset]),
    crc32_ardupilot(image[crc_offset + UNSIGNED_BODY :]),
  )


def _read_descriptor(path: Path, image: bytes, board_id: int) -> Descriptor | None:
  # The bootloader uses the first signature match, so do the same.
  start = image.find(SIG_UNSIGNED)
  if start == -1:
    return None
  body = start + len(SIG_UNSIGNED)
  if body + 28 > len(image):
    raise ToolError(f"{path}: firmware descriptor is truncated")
  crc1, crc2, size, _git, major, minor, desc_board = struct.unpack_from("<IIIIBBH", image, body)
  if size != len(image):
    raise ToolError(f"{path}: descriptor says image size {size}, actual size is {len(image)}")
  if desc_board != board_id:
    raise ToolError(
      f"{path}: board_id in the descriptor ({desc_board}) does not match .apj ({board_id})"
    )
  return Descriptor(
    crc_offset=body,
    crc_ok=(crc1, crc2) == descriptor_crcs(image, body),
    version=f"{major}.{minor}",
    board_id=desc_board,
  )


def load_firmware(path: str | Path) -> Firmware:
  path = Path(path)
  try:
    meta = json.loads(path.read_bytes())
  except OSError as exc:
    raise ToolError(f"Could not read {path}: {exc.strerror}") from None
  except ValueError:
    raise ToolError(f"{path}: not an .apj file (expected JSON)") from None
  if not isinstance(meta, dict):
    raise ToolError(f"{path}: not an .apj file (expected a JSON object)")
  if meta.get("magic") != "APJFWv1":
    raise ToolError(f"{path}: unknown format, magic={meta.get('magic')!r}")
  if type(meta.get("board_id")) is not int:
    raise ToolError(f"{path}: missing field board_id")
  if not isinstance(meta.get("image"), str):
    raise ToolError(f"{path}: missing field image")
  try:
    image = zlib.decompress(base64.b64decode(meta["image"], validate=True))
  except (ValueError, zlib.error) as exc:
    raise ToolError(f"{path}: corrupted image field: {exc}") from None
  if not image:
    raise ToolError(f"{path}: internal flash image is empty, such files are not supported")
  if "image_size" in meta and meta["image_size"] != len(image):
    raise ToolError(
      f"{path}: image_size={meta['image_size']}, but the unpacked image is {len(image)} bytes"
    )

  signed = bool(meta.get("signed_firmware")) or SIG_SIGNED in image
  descriptor = None if signed else _read_descriptor(path, image, meta["board_id"])
  return Firmware(path, meta, image, signed, descriptor)


def require_unsigned(fw: Firmware) -> None:
  if fw.signed:
    raise ToolError(
      f"{fw.path}: firmware is signed or built for secure boot. "
      "Changing parameters would break the signature, and this tool will not bypass it. "
      "You need a build from the key owner."
    )


def load_apj_tool(path: str | Path | None = None) -> ModuleType:
  path = Path(path) if path else DEFAULT_APJ_TOOL
  if not path.is_file():
    raise ToolError(f"apj_tool.py not found: {path}")
  spec = importlib.util.spec_from_file_location("ardupilot_apj_tool", path)
  if spec is None or spec.loader is None:
    raise ToolError(f"{path}: not a Python file")
  module = importlib.util.module_from_spec(spec)
  try:
    spec.loader.exec_module(module)
  except Exception as exc:
    raise ToolError(f"Could not load {path}: {exc}") from None
  if not hasattr(module, "embedded_defaults"):
    raise ToolError(f"{path}: no embedded_defaults class, this is not apj_tool.py from ArduPilot")
  return module


@contextlib.contextmanager
def quiet_apj_tool():
  """Contain apj_tool.py, which prints to stdout and exits via sys.exit."""
  out = io.StringIO()
  try:
    with contextlib.redirect_stdout(out):
      yield
  except SystemExit:
    raise ToolError(f"apj_tool.py: {out.getvalue().strip()}") from None


def open_defaults(tool: ModuleType, path: Path) -> Any | None:
  """Open a file with apj_tool; None if it has no parameter area."""
  with quiet_apj_tool():
    defaults = tool.embedded_defaults(str(path))
    if not defaults.find():
      return None
  if defaults.length > defaults.max_len:
    raise ToolError(
      f"{path}: embedded parameters length {defaults.length} exceeds the area {defaults.max_len}"
    )
  return defaults


def read_embedded(tool: ModuleType, path: Path) -> Embedded | None:
  defaults = open_defaults(tool, path)
  if defaults is None:
    return None
  try:
    text = defaults.contents().decode("ascii")
  except UnicodeDecodeError:
    raise ToolError(f"{path}: embedded parameters are not ASCII, unexpected format") from None
  return Embedded(text, defaults.max_len, defaults.offset)


def split_line(line: str) -> list[str]:
  """Split a line like AP_Param::parse_param_line (separators: ", =\\t")."""
  if line.startswith("#"):
    return []
  return [p for p in re.split(r"[, =\t\r\n]+", line) if p]


def parse_embedded(text: str) -> EmbeddedParams:
  """Parse embedded text by the firmware's own rules: the last line wins."""
  result = EmbeddedParams({}, set(), [])
  for line in text.split("\n"):
    parts = split_line(line)
    if not parts:
      continue
    try:
      if len(parts) < 2 or not NAME_RE.fullmatch(parts[0]) or len(line) > MAX_LINE:
        raise ValueError
      value = to_f32(float(parts[1]))
    except ValueError:
      result.ignored.append(line)
      continue
    result.values[parts[0]] = value
    result.read_only.discard(parts[0])
    if len(parts) > 2 and parts[2] == "@READONLY":
      result.read_only.add(parts[0])
  return result


def apj_tool_url(fw: Firmware) -> str | None:
  git = fw.meta.get("git_identity")
  if not isinstance(git, str) or not re.fullmatch(r"[0-9a-f]{7,40}", git):
    return None
  return f"https://raw.githubusercontent.com/ArduPilot/ardupilot/{git}/Tools/scripts/apj_tool.py"

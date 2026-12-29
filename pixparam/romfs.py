"""Read files that ArduPilot embeds in the firmware image (AP_ROMFS).

The file table is an array of structures with absolute flash addresses. Its layout
depends on the version (Tools/ardupilotwaf/embed.py and libraries/AP_ROMFS):

  since 4.6:  name, compressed size, size, CRC, contents (raw deflate)
  4.1 - 4.5:  name, compressed size, CRC, contents (gzip)
  before 4.1: name, compressed size, contents (gzip)

The CRC is that of the unpacked file. Boards that are short of memory at run time
may keep files uncompressed.
"""

from __future__ import annotations

import re
import struct
import zlib

from .apj import Firmware, crc32_ardupilot
from .errors import ToolError

DEFAULTS_NAME = "defaults.parm"

# The .apj does not store the load address: it is the start of flash plus
# the space reserved for the bootloader, a multiple of the flash page.
FLASH_START = 0x08000000
MAX_BOOTLOADER = 0x100000
FLASH_STEP = 0x4000

RAW_DEFLATE = -15
GZIP = 31
MAX_FILE = 4 * 1024 * 1024


def _inflate(data: bytes, wbits: int) -> bytes | None:
  stream = zlib.decompressobj(wbits)
  try:
    result = stream.decompress(data, MAX_FILE)
  except zlib.error:
    return None
  return result if stream.eof and not stream.unused_data else None


def _read_entry(image: bytes, base: int, entry: int) -> bytes | None:
  """Unpack the file described by a table entry; None if it is not an entry."""

  def contents(address: int, size: int) -> bytes:
    start = address - base
    return image[start : start + size] if 0 <= start <= len(image) - size else b""

  words = struct.unpack_from("<4I", image, entry + 4) if entry + 20 <= len(image) else None
  if words is None:
    return None

  packed_size, size, crc, address = words
  data = contents(address, packed_size)
  if data:
    for result in (_inflate(data, RAW_DEFLATE), data):
      if result is not None and len(result) == size and crc32_ardupilot(result) == crc:
        return result

  packed_size, crc, address = words[:3]
  data = contents(address, packed_size)
  if data:
    # Uncompressed files got a terminating NUL that the CRC does not cover.
    for result in (_inflate(data, GZIP), data, data[:-1]):
      if result and crc32_ardupilot(result) == crc:
        return result

  # No ArduPilot CRC here, but gzip has its own, checked by zlib.
  packed_size, address = words[:2]
  data = contents(address, packed_size)
  return _inflate(data, GZIP) if data else None


def read_file(image: bytes, name: str) -> bytes | None:
  """Return an embedded file, or None if no valid table entry refers to it."""
  # The linker may merge the name with the tail of a longer string,
  # so the preceding byte can be anything.
  for match in re.finditer(re.escape(name.encode("ascii") + b"\0"), image):
    for base in range(FLASH_START, FLASH_START + MAX_BOOTLOADER, FLASH_STEP):
      pointer = struct.pack("<I", base + match.start())
      entry = image.find(pointer)
      while entry != -1:
        if entry % 4 == 0:
          result = _read_entry(image, base, entry)
          if result is not None:
            return result
        entry = image.find(pointer, entry + 1)
  return None


def read_defaults(fw: Firmware) -> str | None:
  """Text of the default parameters file, or None if the firmware has none."""
  data = read_file(fw.image, DEFAULTS_NAME)
  if data is None:
    return None
  try:
    return data.decode("utf-8")
  except UnicodeDecodeError:
    raise ToolError(f"{fw.path}: {DEFAULTS_NAME} in ROMFS is not a text file") from None

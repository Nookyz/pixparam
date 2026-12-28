"""Synthetic firmware with a parameter area and a descriptor."""

import base64
import json
import struct
import zlib

from pixparam.apj import SIG_SIGNED, SIG_UNSIGNED

PARAM_MAGIC = b"PARMDEF\0" + bytes([0x55, 0x37, 0xF4, 0xA0, 0x38, 0x5D, 0x48, 0x5B])
BOARD_ID = 9


def bitwise_crc(data):
  """Implementation of ArduPilot's crc32_small() independent of the project code."""
  crc = 0
  for byte in data:
    crc ^= byte
    for _ in range(8):
      crc = (crc >> 1) ^ (0xEDB88320 if crc & 1 else 0)
  return crc


def make_image(params=b"", max_len=1024, area=True, descriptor=True, signed_layout=False):
  image = b"\x11" * 100 + b"ArduCopter V4.3.8\0"
  if area:
    # False signature without the magic: apj_tool must skip it.
    image += b"PARMDEF\0" + b"\x22" * 32
    image += PARAM_MAGIC + struct.pack("<HH", max_len, len(params))
    image += params.ljust(max_len, b"\0")
  if signed_layout:
    image += SIG_SIGNED + bytes(108)
  if descriptor:
    head = image + SIG_UNSIGNED
    tail = struct.pack("<BBHI4x", 4, 3, BOARD_ID, 0) + b"\x33" * 64
    size = len(head) + 16 + len(tail)
    image = head + struct.pack("<IIII", bitwise_crc(head), bitwise_crc(tail), size, 1) + tail
  return image


def write_apj(path, image_bytes, /, **extra):
  meta = {
    "board_id": BOARD_ID,
    "magic": "APJFWv1",
    "description": "test",
    "image": base64.b64encode(zlib.compress(image_bytes)).decode(),
    "summary": "TestBoard",
    "version": "0.1",
    "image_size": len(image_bytes),
    "git_identity": "60ebf6fb",
  }
  meta.update(extra)
  path.write_text(json.dumps(meta))
  return path


def read_image(path):
  return zlib.decompress(base64.b64decode(json.loads(path.read_text())["image"]))

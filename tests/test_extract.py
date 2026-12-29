import gzip
import struct
import zlib

import pytest
from helpers import bitwise_crc, make_image, write_apj

from pixparam.cli import main
from pixparam.params import load_file
from pixparam.romfs import read_file

DEFAULTS = b"# from a vehicle\nA 1\nB,2.5 @READONLY\nC=3\n"
BASE = 0x08004000


def deflate(data):
  z = zlib.compressobj(9, zlib.DEFLATED, -15)
  return z.compress(data) + z.flush()


def add_romfs(image, data=DEFAULTS, layout="4.6", base=BASE, crc=None, prefix=b"@ROMFS/"):
  """Append a file and its table entry the way embed.py and the linker do."""
  crc = bitwise_crc(data) if crc is None else crc
  packed = {
    "4.6": deflate(data),
    "4.6-plain": data,
    "4.5": gzip.compress(data),
    "4.5-plain": data + b"\0",
    "4.0": gzip.compress(data),
  }[layout]
  image += b"\0" + prefix
  name = base + len(image)
  image += b"defaults.parm\0"
  contents = base + len(image)
  image += packed
  image += bytes(-len(image) % 4)
  if layout.startswith("4.6"):
    entry = struct.pack("<5I", name, len(packed), len(data), crc, contents)
  elif layout.startswith("4.5"):
    entry = struct.pack("<4I", name, len(packed), crc, contents)
  else:
    entry = struct.pack("<3I", name, len(packed), contents)
  return image + entry + bytes(16)


def plain_image(**kwargs):
  return make_image(descriptor=False, **kwargs)


@pytest.fixture
def run(tmp_path):
  def run(image, *extra, **meta):
    path = write_apj(tmp_path / "f.apj", image, **meta)
    before = path.read_bytes()
    code = main(["extract", str(path), "-o", str(tmp_path / "out.param"), *extra])
    assert path.read_bytes() == before
    return code

  run.out = tmp_path / "out.param"
  return run


@pytest.mark.parametrize("layout", ["4.6", "4.6-plain", "4.5", "4.5-plain", "4.0"])
@pytest.mark.parametrize("base", [0x08004000, 0x08020000])
def test_layouts_and_load_addresses(layout, base):
  image = add_romfs(plain_image(area=False), layout=layout, base=base)
  assert read_file(image, "defaults.parm") == DEFAULTS


@pytest.mark.parametrize("layout", ["4.6", "4.6-plain", "4.5", "4.5-plain"])
def test_wrong_crc_is_not_accepted(layout):
  image = add_romfs(plain_image(area=False), layout=layout, crc=1)
  assert read_file(image, "defaults.parm") is None


def test_name_without_table_entry():
  image = plain_image(area=False) + b"\0@ROMFS/defaults.parm\0" + bytes(32)
  assert read_file(image, "defaults.parm") is None


def test_entry_at_end_of_image():
  image = add_romfs(plain_image(area=False))
  for cut in range(1, 40):
    read_file(image[:-cut], "defaults.parm")  # must not crash


def test_extract_romfs(run, capsys):
  assert run(add_romfs(plain_image(area=False))) == 0
  assert load_file(run.out).values == {"A": 1, "B": 2.5, "C": 3}
  assert "@READONLY in the firmware: B" in run.out.read_text()
  assert "ROMFS (defaults.parm): 3 parameters" in capsys.readouterr().out


def test_extract_parmdef(run):
  assert run(plain_image(params=b"A 7\n")) == 0
  assert load_file(run.out).values == {"A": 7}


@pytest.mark.parametrize(
  "source, expected",
  [
    ("all", {"A": 7, "B": 2.5, "C": 3, "D": 4}),
    ("romfs", {"A": 1, "B": 2.5, "C": 3}),
    ("parmdef", {"A": 7, "D": 4}),
  ],
)
def test_both_sources(run, capsys, source, expected):
  assert run(add_romfs(plain_image(params=b"A 7\nD 4\n")), "--source", source) == 0
  assert load_file(run.out).values == expected
  assert ("A: 1 -> 7" in capsys.readouterr().out) == (source == "all")


@pytest.mark.parametrize("image", [plain_image(area=False), plain_image()])
def test_nothing_found(run, capsys, image):
  assert run(image) == 1
  assert "No embedded parameters found" in capsys.readouterr().out
  assert not run.out.exists()


def test_signed_firmware_can_be_read(run):
  assert run(add_romfs(plain_image(area=False)), signed_firmware=True) == 0


def test_existing_file_needs_force(run):
  image = add_romfs(plain_image(area=False))
  run.out.write_text("mine")
  assert run(image) == 2
  assert run.out.read_text() == "mine"
  assert run(image, "--force") == 0


def test_skipped_lines_are_reported(run, capsys):
  assert run(add_romfs(plain_image(area=False), data=b"A 1\nbroken\n")) == 0
  assert "'broken'" in capsys.readouterr().out


def test_inspect_mentions_romfs(tmp_path, capsys):
  path = write_apj(tmp_path / "f.apj", add_romfs(plain_image(area=False)))
  assert main(["inspect", str(path)]) == 0
  assert "ROMFS (defaults.parm): 3 parameters" in capsys.readouterr().out

import os

import pytest
from helpers import make_image, read_image, write_apj

from pixparam.apj import load_apj_tool, load_firmware, parse_embedded, read_embedded
from pixparam.builder import merge_embedded
from pixparam.cli import main


@pytest.fixture
def work(tmp_path, monkeypatch):
  monkeypatch.chdir(tmp_path)
  (tmp_path / "input").mkdir()
  (tmp_path / "diff.param").write_text("B,20\nNEW,0.135\n")
  return tmp_path


def run(*extra, out="output/custom.apj"):
  return main(["build", "input/f.apj", "diff.param", "-o", out, *extra])


@pytest.mark.parametrize("descriptor", [True, False])
def test_build_merges_and_keeps_source(work, capsys, descriptor):
  src = write_apj(
    work / "input/f.apj",
    make_image(b"# oem\nA 1\nB 2 @READONLY\n", descriptor=descriptor),
    build_time=5,
  )
  before = src.read_bytes()
  assert run() == 0
  assert src.read_bytes() == before

  out = work / "output/custom.apj"
  text = read_embedded(load_apj_tool(), out).text
  assert text == "# oem\nA 1\nB=20 @READONLY\nNEW=0.135\n"
  parsed = parse_embedded(text)
  assert parsed.read_only == {"B"} and parsed.values["A"] == 1

  fw = load_firmware(out)
  assert fw.meta["build_time"] == 5 and len(fw.image) == len(read_image(src))
  if descriptor:
    assert fw.descriptor.crc_ok
  assert os.listdir(work / "output") == ["custom.apj"]  # no temporary files left
  assert "Next steps are manual" in capsys.readouterr().out


def test_plain_apj_tool_would_break_crc(work):
  """Why build recomputes the CRC: apj_tool.py itself does not."""
  path = write_apj(work / "input/f.apj", make_image(b"A=1\n"))
  tool = load_apj_tool()
  defaults = tool.embedded_defaults(str(path))
  assert defaults.find()
  defaults.set_one("A=2")
  defaults.save()
  assert not load_firmware(path).descriptor.crc_ok
  assert run() == 2
  assert run("--allow-bad-crc") == 0
  assert load_firmware("output/custom.apj").descriptor.crc_ok


def test_merge_replaces_every_duplicate():
  assert parse_embedded(merge_embedded("A 1\nA 2\n", {"A": 3})).values == {"A": 3}


def test_too_big(work, capsys):
  write_apj(work / "input/f.apj", make_image(b"A=1\n", max_len=8))
  assert run() == 2
  assert "do not fit" in capsys.readouterr().err
  assert not (work / "output").exists()


def test_exact_fit(work):
  size = len(b"A=1\nB=20\nNEW=0.135\n")
  write_apj(work / "input/f.apj", make_image(b"A=1\n", max_len=size))
  assert run() == 0


def test_no_area(work):
  write_apj(work / "input/f.apj", make_image(area=False))
  assert run() == 2


@pytest.mark.parametrize("extra", [{"signed_firmware": True}, {}])
def test_signed_refused(work, capsys, extra):
  write_apj(work / "input/f.apj", make_image(signed_layout=not extra), **extra)
  assert run() == 2
  assert "is signed" in capsys.readouterr().err
  assert not (work / "output").exists()


@pytest.mark.parametrize(
  "out", ["custom.apj", "input/f.apj", "output/../input/f.apj", "output/x.bin", "output"]
)
def test_only_output_folder(work, out):
  src = write_apj(work / "input/f.apj", make_image())
  before = src.read_bytes()
  assert run("--force", out=out) == 2
  assert src.read_bytes() == before


def test_links_to_source_refused(work):
  src = write_apj(work / "input/f.apj", make_image())
  before = src.read_bytes()
  (work / "output").mkdir()
  os.link(src, work / "output/custom.apj")
  assert run("--force") == 2
  assert src.read_bytes() == before


def test_existing_output_needs_force(work):
  write_apj(work / "input/f.apj", make_image())
  assert run() == 0
  assert run() == 2
  assert run("--force") == 0


def test_forbidden_param(work):
  write_apj(work / "input/f.apj", make_image())
  (work / "diff.param").write_text("FORMAT_VERSION,0\n")
  assert run() == 2


def test_calibration_in_diff_is_reported(work, capsys):
  write_apj(work / "input/f.apj", make_image())
  (work / "diff.param").write_text("INS_ACCOFFS_X,0.1\n")
  assert run() == 0
  assert "WARNING" in capsys.readouterr().out


@pytest.mark.parametrize(
  "actual, extra, code",
  [
    ("A,1\nB,0.5\n", [], 0),
    ("A,1\nB,0.5\nC,3\n", [], 0),
    ("A,1\nB,0.5\nC,3\n", ["--strict"], 1),
    ("A,1\nB,0.6\n", [], 1),
    ("A,1\n", [], 1),
    ("garbage\n", [], 2),
  ],
)
def test_verify_exit_codes(work, actual, extra, code):
  (work / "e").write_text("A,1\nB,0.5\n")
  (work / "a").write_text(actual, encoding="utf-8")
  assert main(["verify", "e", "a", *extra]) == code

import pytest
from helpers import make_image, write_apj

from pixparam.apj import load_firmware, parse_embedded
from pixparam.cli import main
from pixparam.errors import ToolError


def test_inspect(tmp_path, capsys):
  path = write_apj(tmp_path / "f.apj", make_image(b"# oem\nA=1\nB 2 @READONLY\nbroken\n"))
  before = path.read_bytes()
  assert main(["inspect", str(path)]) == 0
  out = capsys.readouterr().out
  assert "ArduCopter V4.3.8" in out and "A = 1" in out and "B = 2  @READONLY" in out
  assert "'broken'" in out and "Image CRC:       OK" in out
  assert "/60ebf6fb/Tools/scripts/apj_tool.py" in out
  assert path.read_bytes() == before


def test_no_param_area(tmp_path, capsys):
  path = write_apj(tmp_path / "f.apj", make_image(area=False))
  assert main(["inspect", str(path)]) == 0
  assert "FORCE_APJ_DEFAULT_PARAMETERS" in capsys.readouterr().out


@pytest.mark.parametrize(
  "image, extra",
  [(make_image(), {"signed_firmware": True}), (make_image(signed_layout=True), {})],
)
def test_signed_stops(tmp_path, capsys, image, extra):
  path = write_apj(tmp_path / "f.apj", image, **extra)
  assert main(["inspect", str(path)]) == 2
  assert "is signed" in capsys.readouterr().err


@pytest.mark.parametrize(
  "extra",
  [
    {"magic": "X"},
    {"board_id": None},
    {"board_id": 10},  # does not match the descriptor
    {"image": None},
    {"image": "!!!"},
    {"image": "AAAA"},
    {"image_size": 1},
  ],
)
def test_malformed(tmp_path, extra):
  with pytest.raises(ToolError):
    load_firmware(write_apj(tmp_path / "f.apj", make_image(), **extra))


@pytest.mark.parametrize("data", [b"", b"\x7fELF", b"[]"])
def test_not_apj(tmp_path, data):
  path = tmp_path / "f.apj"
  path.write_bytes(data)
  with pytest.raises(ToolError, match="not an .apj"):
    load_firmware(path)


def test_embedded_last_line_wins():
  parsed = parse_embedded("A 1 @READONLY\nA=2\n")
  assert parsed.values == {"A": 2} and not parsed.read_only

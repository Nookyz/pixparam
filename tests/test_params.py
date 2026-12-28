import pytest

from pixparam.errors import ToolError
from pixparam.params import format_value, load_file, parse_text, to_f32, values_equal, write_file

QGC = (
  "# Onboard parameters for Vehicle 1\n#\n"
  "# Vehicle-Id Component-Id Name Value Type\n"
  "1\t1\tATC_RAT_RLL_P\t0.135000005364418030\t9\n"
  "1\t1\tFRAME_CLASS\t1\t2\n"
)


def test_mission_planner():
  parsed = parse_text("#NOTE: 01.01.2026\r\nFRAME_CLASS,1\r\nATC_RAT_RLL_P,0.135\r\n")
  assert parsed.fmt == "Mission Planner"
  assert parsed.values == {"FRAME_CLASS": 1.0, "ATC_RAT_RLL_P": to_f32(0.135)}


def test_qgroundcontrol_equals_mission_planner():
  parsed = parse_text(QGC)
  assert parsed.fmt == "QGroundControl"
  assert values_equal(parsed.values["ATC_RAT_RLL_P"], 0.135)
  assert parsed.values["FRAME_CLASS"] == 1


@pytest.mark.parametrize("line", ["A 1", "A=1", "A\t1", "A   1  # comment", "A, 1"])
def test_other_separators(line):
  assert parse_text(line).values == {"A": 1.0}


def test_readonly_flag():
  assert parse_text("BRD_TYPE 3 @READONLY").read_only == {"BRD_TYPE"}


def test_bom(tmp_path):
  path = tmp_path / "a.param"
  path.write_bytes(b"\xef\xbb\xbfFRAME_CLASS,1\n")
  assert load_file(path).values == {"FRAME_CLASS": 1.0}


@pytest.mark.parametrize(
  "text",
  [
    "",
    "# only a comment",
    "A",
    "A,1,5",  # decimal comma
    "A,abc",
    "A,nan",
    "A,inf",
    "A,1e40",
    "lower,1",
    "A_NAME_LONGER_THAN_16,1",
    "A,1\nA,2",
    QGC + "2\t1\tFRAME_CLASS\t1\t2\n",  # second vehicle
    QGC + "FRAME_TYPE,1\n",  # mixed formats
  ],
)
def test_bad_input_is_error(text):
  with pytest.raises(ToolError):
    parse_text(text)


def test_error_names_line():
  with pytest.raises(ToolError, match="line 2"):
    parse_text("A,1\nB,x\n")


def test_float_tolerance():
  assert values_equal(0.135, 0.13500001)
  assert not values_equal(0.135, 0.1351)
  assert not values_equal(0.0, 0.0001)


def test_large_integers_compared_exactly():
  assert not values_equal(8388608, 8388609)


@pytest.mark.parametrize("value", [0, -1, 176126, 0.135, 1e-7, 3.1415927, -0.0025, 1e20, 16777217])
def test_format_roundtrip(value):
  assert to_f32(float(format_value(value))) == to_f32(value)


def test_format_is_short():
  assert format_value(to_f32(0.135)) == "0.135"


def test_write_does_not_overwrite(tmp_path):
  path = tmp_path / "a.param"
  write_file(path, {"B": 2, "A": 0.5})
  assert path.read_text() == "A,0.5\nB,2\n"
  with pytest.raises(ToolError, match="already exists"):
    write_file(path, {"A": 1})
  write_file(path, {"A": 1}, force=True)
  assert load_file(path).values == {"A": 1}


def test_write_refuses_firmware(tmp_path):
  with pytest.raises(ToolError):
    write_file(tmp_path / "a.apj", {"A": 1}, force=True)

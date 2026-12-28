import pytest

from pixparam.cli import main
from pixparam.diffing import compute_diff
from pixparam.exclude import load_rules
from pixparam.params import load_file


def test_compute_diff():
  base = {"SAME": 1, "NEAR": 0.135, "CHANGED": 1, "ONLY_BASE": 5, "INS_ACC_ID": 1}
  conf = {"SAME": 1, "NEAR": 0.13500001, "CHANGED": 2, "ONLY_CONF": 6, "INS_ACC_ID": 2}
  result = compute_diff(base, conf, load_rules())
  assert result.changed == {"CHANGED": (1, 2)}
  assert result.only_base == {"ONLY_BASE": 5}
  assert result.only_configured == {"ONLY_CONF": 6}
  assert list(result.excluded) == ["INS_ACC_ID"]
  assert result.to_apply() == {"CHANGED": 2, "ONLY_CONF": 6}


@pytest.fixture
def files(tmp_path):
  base = tmp_path / "base.param"
  base.write_text("INS_GYRO_FILTER,20\nINS_ACCOFFS_X,0\nRC1_MIN,1100\nOLD,1\nRNGFND1_TYPE,0\n")
  conf = tmp_path / "conf.params"
  conf.write_text(
    "1\t1\tINS_GYRO_FILTER\t40\t4\n1\t1\tINS_ACCOFFS_X\t0.12\t9\n1\t1\tRC1_MIN\t982\t4\n"
    "1\t1\tRNGFND1_TYPE\t1\t2\n1\t1\tRNGFND1_MAX_CM\t700\t4\n"
  )
  return base, conf, tmp_path / "diff.param"


def test_cli_mixed_formats_and_shows_excluded(files, capsys):
  base, conf, out = files
  assert main(["diff", str(base), str(conf), "-o", str(out)]) == 0
  assert load_file(out).values == {"INS_GYRO_FILTER": 40, "RNGFND1_TYPE": 1, "RNGFND1_MAX_CM": 700}
  text = capsys.readouterr().out
  assert "INS_ACCOFFS_X" in text and "RC1_MIN" in text and "RC transmitter calibration" in text
  assert "OLD = 1" in text


def test_cli_no_exclude(files):
  base, conf, out = files
  assert main(["diff", str(base), str(conf), "-o", str(out), "--no-exclude"]) == 0
  assert "RC1_MIN" in load_file(out).values


def test_cli_format_version_never_transferred(tmp_path):
  a, b, out = tmp_path / "a", tmp_path / "b", tmp_path / "o"
  a.write_text("FORMAT_VERSION,120\n")
  b.write_text("FORMAT_VERSION,0\n")
  assert main(["diff", str(a), str(b), "-o", str(out), "--no-exclude"]) == 2
  assert not out.exists()


def test_cli_identical(tmp_path):
  a = tmp_path / "a"
  a.write_text("A,1\n")
  assert main(["diff", str(a), str(a), "-o", str(tmp_path / "o")]) == 0
  assert not (tmp_path / "o").exists()


def test_cli_missing_file(tmp_path, capsys):
  assert main(["diff", "missing1", "missing2", "-o", str(tmp_path / "o")]) == 2
  assert "Error" in capsys.readouterr().err

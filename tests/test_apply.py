from datetime import datetime, timedelta

import pytest
from fake_vehicle import FakeVehicle

from pixparam import cli, mav
from pixparam.params import load_file

BASE = {"GAIN": 0.1, "RNGFND1_TYPE": 0, "AAA": 1, "SAME": 3}


class LaterClock(datetime):
  """A second run within the same second would get the same backup name."""

  @classmethod
  def now(cls, tz=None):
    return datetime.now(tz) + timedelta(seconds=5)


class Bench:
  def __init__(self, tmp_path, monkeypatch):
    self.dir, self.mp = tmp_path, monkeypatch
    self.answers, self.prompts = [], []
    monkeypatch.chdir(tmp_path)
    defaults = mav.ParamLink.__init__.__kwdefaults__
    monkeypatch.setattr(
      mav.ParamLink.__init__,
      "__kwdefaults__",
      {**defaults, "idle": 0.02, "reply_timeout": 0.02, "retries": 3},
    )

  def run(self, vehicle, diff, answers=("yes",), on_enter=None):
    (self.dir / "diff.param").write_text("".join(f"{k},{v}\n" for k, v in diff.items()))
    self.mp.setattr(mav, "open_connection", lambda port, baud: vehicle)
    answers = list(answers)

    def ask(prompt):
      self.prompts.append(prompt)
      if not answers:
        raise EOFError
      answer = answers.pop(0)
      if answer == "reboot":
        vehicle.reboot()
        return ""
      return answer

    self.mp.setattr("builtins.input", ask)
    return cli.main(["apply", "diff.param", "--port", "X"])

  def backups(self):
    return list((self.dir / "output/backups").glob("backup-*.param"))


@pytest.fixture
def bench(tmp_path, monkeypatch):
  return Bench(tmp_path, monkeypatch)


def test_apply_writes_and_backs_up_old_values(bench):
  v = FakeVehicle(BASE)
  assert bench.run(v, {"GAIN": 0.25, "SAME": 3}) == 0
  assert v.params["GAIN"] == 0.25
  assert v.set_order == ["GAIN"]  # SAME already matched and was not rewritten
  [backup] = bench.backups()
  assert load_file(backup).values["GAIN"] == pytest.approx(0.1)
  assert set(v.sent) == {"PARAM_REQUEST_LIST", "PARAM_REQUEST_READ", "PARAM_SET"}
  assert v.closed


@pytest.mark.parametrize("answers", [["no"], [""], []])
def test_no_confirmation_no_write(bench, answers):
  v = FakeVehicle(BASE)
  assert bench.run(v, {"GAIN": 0.25}, answers) == 1
  assert "PARAM_SET" not in v.sent
  assert len(bench.backups()) == 1


def test_armed_refused(bench):
  v = FakeVehicle(BASE, armed=True)
  assert bench.run(v, {"GAIN": 0.25}) == 2
  assert "PARAM_SET" not in v.sent


def test_armed_during_confirmation_stops(bench, monkeypatch):
  v = FakeVehicle(BASE)
  real = mav.ParamLink.write_param
  calls = []

  def arm_after_first(self, name, value):
    got = real(self, name, value)
    calls.append(name)
    v.armed = True
    v.heartbeat()
    self._recv(0.01)
    return got

  monkeypatch.setattr(mav.ParamLink, "write_param", arm_after_first)
  assert bench.run(v, {"GAIN": 0.25, "AAA": 2}) == 2
  assert len(calls) == 1


def test_params_visible_right_after_enable(bench):
  v = FakeVehicle(BASE, {("RNGFND1_TYPE", False): {"RNGFND1_MAX": 100}})
  assert bench.run(v, {"AAA": 2, "RNGFND1_MAX": 700, "RNGFND1_TYPE": 1}) == 0
  assert v.params["RNGFND1_MAX"] == 700
  assert v.set_order[0] == "RNGFND1_TYPE"
  assert len(bench.prompts) == 1  # no reboot was needed


def test_params_visible_after_reboot_in_two_levels(bench):
  v = FakeVehicle(
    BASE,
    {
      ("RNGFND1_TYPE", True): {"SUB_ENABLE": 0},
      ("SUB_ENABLE", True): {"SUB_GAIN": 1},
    },
  )
  diff = {"RNGFND1_TYPE": 1, "SUB_ENABLE": 1, "SUB_GAIN": 9}
  assert bench.run(v, diff, ["yes", "reboot", "reboot"]) == 0
  assert v.params["SUB_GAIN"] == 9


def test_unknown_param_reported_after_reboot(bench, capsys):
  v = FakeVehicle(BASE)
  assert bench.run(v, {"GAIN": 0.25, "NOPE": 1}, ["yes", "reboot"]) == 1
  out = capsys.readouterr().out
  assert "NOPE: expected 1, parameter not present" in out and "backup-" in out
  assert v.params["GAIN"] == 0.25


def test_reboot_declined(bench):
  assert bench.run(FakeVehicle(BASE), {"NOPE": 1}, ["yes", "stop"]) == 1


def test_closed_stdin_during_reboot_stops(bench):
  assert bench.run(FakeVehicle(BASE), {"NOPE": 1}, ["yes"]) == 1


def test_read_only_param_detected(bench):
  v = FakeVehicle(BASE)
  v.read_only = {"GAIN"}
  assert bench.run(v, {"GAIN": 0.25}, ["yes", "reboot"]) == 1


def test_lost_param_set_retried(bench):
  v = FakeVehicle(BASE)
  v.lose_sets = 2
  assert bench.run(v, {"GAIN": 0.25}) == 0


def test_undo_file_restores_old_values(bench):
  v = FakeVehicle({**BASE, "FORMAT_VERSION": 120, "STAT_RUNTIME": 5})
  old = dict(v.params)
  assert bench.run(v, {"GAIN": 0.25, "RNGFND1_TYPE": 1, "SAME": 3}) == 0
  [undo] = (bench.dir / "output/backups").glob("undo-*.param")
  values = load_file(undo).values
  assert values.keys() == {"GAIN", "RNGFND1_TYPE"}
  bench.mp.setattr(cli, "datetime", LaterClock)
  assert bench.run(v, values) == 0
  assert v.params == pytest.approx(old)


def test_nothing_to_do(bench):
  v = FakeVehicle(BASE)
  assert bench.run(v, {"SAME": 3}, []) == 0
  assert bench.prompts == []


def test_format_version_refused_before_connect(bench):
  v = FakeVehicle(BASE)
  assert bench.run(v, {"FORMAT_VERSION": 0}) == 2
  assert v.sent == []


def test_risky_params_flagged(bench, capsys):
  v = FakeVehicle({**BASE, "SERVO1_FUNCTION": 0})
  assert bench.run(v, {"SERVO1_FUNCTION": 33}, ["no"]) == 1
  assert "CAUTION" in capsys.readouterr().out

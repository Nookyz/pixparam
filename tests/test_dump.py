import threading
import time

import pytest
from fake_vehicle import FakeVehicle, mavlink

from pixparam import cli, mav
from pixparam.errors import ToolError
from pixparam.mav import ParamLink, mavutil
from pixparam.params import values_equal

PARAMS = {f"P{i:03}": i * 0.1 for i in range(100)}


def link_to(vehicle, **kw):
  kw = {"idle": 0.05, "reply_timeout": 0.05, "retries": 3, **kw}
  link = ParamLink(vehicle, **kw)
  link.wait_vehicle(1)
  return link


def same(a, b):
  return a.keys() == b.keys() and all(values_equal(a[k], b[k]) for k in a)


def test_full_dump_is_read_only():
  v = FakeVehicle(PARAMS)
  assert same(link_to(v).fetch_all(), PARAMS)
  assert set(v.sent) <= {"PARAM_REQUEST_LIST", "PARAM_REQUEST_READ"}


def test_lost_parameters_requested_again():
  v = FakeVehicle(PARAMS, drop=range(10, 75))
  assert same(link_to(v).fetch_all(), PARAMS)
  assert v.sent.count("PARAM_REQUEST_READ") == 65


def test_incomplete_dump_fails():
  v = FakeVehicle(PARAMS)
  v.dead = {99}
  with pytest.raises(ToolError, match="99 of 100 parameters"):
    link_to(v).fetch_all()


def test_count_change_restarts():
  v = FakeVehicle(PARAMS, drop={5})

  def grow():
    v.params["NEW"] = 1
    v.visible.add("NEW")

  v.after_list = grow
  assert "NEW" in link_to(v).fetch_all()


def test_async_update_does_not_break_index():
  v = FakeVehicle(PARAMS)
  v.after_list = lambda: v._value("P001")
  assert len(link_to(v).fetch_all()) == 100


def test_write_blocked_on_read_only_link():
  v = FakeVehicle(PARAMS)
  link = link_to(v)
  link.fetch_all()
  with pytest.raises(RuntimeError):
    link.write_param("P001", 5)
  assert "PARAM_SET" not in v.sent


@pytest.mark.parametrize("message", ["command_long", "rc_channels_override", "set_mode"])
def test_commands_blocked_even_when_writable(message):
  v = FakeVehicle(PARAMS)
  with pytest.raises(RuntimeError):
    link_to(v, writable=True)._send(message)
  assert v.sent == []


def test_not_ardupilot():
  with pytest.raises(ToolError, match="not ArduPilot"):
    link_to(FakeVehicle(PARAMS, autopilot=mavlink.MAV_AUTOPILOT_PX4))


def test_no_heartbeat():
  v = FakeVehicle(PARAMS)
  v.heartbeat = lambda component=1: None
  v.recv_match = lambda **kw: time.sleep(kw["timeout"])
  with pytest.raises(ToolError, match="HEARTBEAT"):
    ParamLink(v).wait_vehicle(0.05)


def test_disconnect_is_readable_error():
  v = FakeVehicle(PARAMS)
  link = link_to(v)

  def broken(**kw):
    raise OSError("device disconnected")

  v.recv_match = broken
  with pytest.raises(ToolError, match="Connection"):
    link.fetch_all()


def test_cli_does_not_save_incomplete(tmp_path, monkeypatch):
  v = FakeVehicle(PARAMS)
  v.dead = {1}
  monkeypatch.setattr(mav, "open_connection", lambda port, baud: v)
  monkeypatch.setattr(
    mav.ParamLink.__init__,
    "__kwdefaults__",
    {**mav.ParamLink.__init__.__kwdefaults__, "idle": 0.02},
  )
  out = tmp_path / "d.param"
  assert cli.main(["dump", "--port", "X", "-o", str(out)]) == 2
  assert not out.exists() and v.closed == 1


def test_dump_over_real_udp(tmp_path):
  """The same path through real mavutil and a socket."""
  vehicle = FakeVehicle(PARAMS, drop={3, 50})
  board = mavutil.mavlink_connection("udpin:127.0.0.1:0", source_system=1, source_component=1)
  port = board.port.getsockname()[1]
  stop = threading.Event()

  def pump():
    while not stop.is_set():
      data = board.recv(4096)
      if data:
        vehicle.write(data)
      while vehicle.queue:
        board.write(vehicle.queue.popleft().get_msgbuf())
        time.sleep(0.0005)
      time.sleep(0.001)
      if board.last_address or board.clients:
        vehicle.heartbeat()

  gcs = mavutil.mavlink_connection(f"udpout:127.0.0.1:{port}", source_system=255)
  gcs.write(b"\0")  # lets the "board" learn our address
  thread = threading.Thread(target=pump, daemon=True)
  thread.start()
  try:
    link = ParamLink(gcs, idle=0.5)
    link.wait_vehicle(5)
    assert same(link.fetch_all(), PARAMS)
  finally:
    stop.set()
    thread.join(2)
    gcs.close()
    board.close()

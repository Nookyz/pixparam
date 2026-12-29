import time

import pytest
from fake_vehicle import FakeVehicle, mavlink
from helpers import make_image, write_apj
from test_extract import add_romfs

from pixparam.errors import ToolError
from pixparam.params import load_file
from pixparam_qt import job as job_module
from pixparam_qt.job import BoardSetup, Cancelled
from pixparam_qt.link import BoardLink

EMBEDDED = {"A": 1, "B": 2.5, "C": 3}
SAVED = {"A": 9, "B": 2.5, "C": 3, "OTHER": 5}
GIT = "60ebf6fb"


class Board(FakeVehicle):
  """A board that erases its storage and loads embedded values on reboot."""

  def __init__(self, params=SAVED, git=GIT, **kwargs):
    super().__init__(params, **kwargs)
    self.git = git
    self.commands = []
    self.refuse = set()
    self.after_boot = {**EMBEDDED, "OTHER": 0}
    self.erased = False

  def _handle(self, msg):
    if msg.get_type() != "COMMAND_LONG":
      return super()._handle(msg)
    self.sent.append("COMMAND_LONG")
    self.commands.append((msg.command, msg.param1))
    refused = msg.command in self.refuse
    result = mavlink.MAV_RESULT_DENIED if refused else mavlink.MAV_RESULT_ACCEPTED
    self._emit(mavlink.MAVLink_command_ack_message(msg.command, result))
    if refused:
      return None
    if msg.command == mavlink.MAV_CMD_REQUEST_MESSAGE:
      zero = bytes(8)
      self._emit(
        mavlink.MAVLink_autopilot_version_message(
          0, 0, 0, 0, 0, self.git.encode().ljust(8, b"\0"), zero, zero, 0, 0, 0
        )
      )
    elif msg.command == mavlink.MAV_CMD_PREFLIGHT_STORAGE:
      self.erased = True
    elif msg.command == mavlink.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN and self.erased:
      self.params = dict(self.after_boot)
      self.visible = set(self.params)

  @property
  def was_reset(self):
    return (mavlink.MAV_CMD_PREFLIGHT_STORAGE, 2) in self.commands


@pytest.fixture
def setup(tmp_path, monkeypatch):
  defaults = {**BoardLink.__init__.__kwdefaults__, "idle": 0.02, "reply_timeout": 0.02}
  monkeypatch.setattr(BoardLink.__init__, "__kwdefaults__", defaults)
  monkeypatch.setattr(BoardLink, "command_timeout", 0.05)
  monkeypatch.setattr(BoardSetup, "settle", 0)
  monkeypatch.setattr(BoardSetup, "poll", 0.01)
  monkeypatch.setattr(BoardSetup, "boot_timeout", 0.2)
  monkeypatch.setattr(job_module, "list_ports", lambda: [])

  def setup(board, image=None, **kwargs):
    monkeypatch.setattr(job_module, "open_connection", lambda port, baud: board)
    if image is None:
      image = add_romfs(make_image(area=False, descriptor=False))
    path = write_apj(tmp_path / "f.apj", image)
    kwargs.setdefault("backup_dir", tmp_path / "backups")
    return BoardSetup("X", path, **kwargs)

  setup.backups = lambda: list((tmp_path / "backups").glob("*.param"))
  return setup


def test_embedded_values_become_active(setup):
  board, stages = Board(), []
  report = setup(board, on_stage=stages.append).run()
  assert report.ok and report.total == 3
  assert stages == [0, 1, 2, 3, 4, 5]
  assert board.commands[-2:] == [
    (mavlink.MAV_CMD_PREFLIGHT_STORAGE, 2),
    (mavlink.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN, 1),
  ]
  assert load_file(report.backup).values == SAVED
  assert "PARAM_SET" not in board.sent
  assert board.closed == 2


def test_without_backup(setup):
  board, stages = Board(), []
  report = setup(board, backup_dir=None, on_stage=stages.append).run()
  assert report.ok and report.backup is None and not setup.backups()
  assert stages == [0, 1, 2, 3, 4]
  assert board.sent.count("PARAM_REQUEST_LIST") == 1  # only the final check

  board = Board()
  board.refuse = {mavlink.MAV_CMD_PREFLIGHT_STORAGE}
  with pytest.raises(ToolError) as error:
    setup(board, backup_dir=None).run()
  assert "saved in" not in str(error.value)


def test_mismatches_are_reported(setup):
  board = Board()
  board.after_boot = {"A": 1, "B": 7}
  report = setup(board).run()
  assert report.problems == [("B", "2.5", "7"), ("C", "3", "missing")]


def test_parmdef_overrides_romfs(setup):
  board = Board()
  board.after_boot = {**EMBEDDED, "A": 7}
  image = add_romfs(make_image(b"A 7\n", descriptor=False))
  assert setup(board, image).run().ok


@pytest.mark.parametrize(
  "board, image, message",
  [
    (Board(git="ffffffff"), None, "Flash the file first"),
    (Board(armed=True), None, "armed"),
    (Board(), make_image(area=False, descriptor=False), "no embedded parameters"),
  ],
)
def test_no_reset_when_a_check_fails(setup, board, image, message):
  with pytest.raises(ToolError, match=message):
    setup(board, image).run()
  assert not board.was_reset


def test_no_reset_without_complete_backup(setup):
  board = Board()
  board.dead = {1}
  with pytest.raises(ToolError, match="no response"):
    setup(board).run()
  assert not board.was_reset and not setup.backups()


def test_refused_reset_is_not_followed_by_reboot(setup):
  board = Board()
  board.refuse = {mavlink.MAV_CMD_PREFLIGHT_STORAGE}
  with pytest.raises(ToolError, match="(?s)refused to reset.*saved in"):
    setup(board).run()
  assert board.commands[-1][0] == mavlink.MAV_CMD_PREFLIGHT_STORAGE


def test_cancel_before_reset(setup):
  board = Board()
  with pytest.raises(Cancelled):
    setup(board, cancelled=lambda: "PARAM_REQUEST_LIST" in board.sent).run()
  assert not board.was_reset and board.closed == 1


def test_cancel_after_reset_says_so(setup):
  board = Board()
  with pytest.raises(ToolError, match="already reset"):
    setup(board, cancelled=lambda: board.was_reset).run()
  assert board.commands[-1][0] == mavlink.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN


def test_port_number_may_change_after_reboot(setup, monkeypatch):
  class Port:
    def __init__(self, device, serial_number):
      self.device, self.serial_number = device, serial_number

  ports = [Port("X", "S1"), Port("OTHER", "S2")]
  monkeypatch.setattr(job_module, "list_ports", lambda: ports)
  board, opened, log = Board(), [], []
  task = setup(board, on_log=log.append)

  def connect(port, baud):
    opened.append(port)
    ports[0].device = "Y"
    return board

  monkeypatch.setattr(job_module, "open_connection", connect)
  assert task.run().ok
  assert opened == ["X", "Y"]


def test_board_does_not_return(setup, monkeypatch):
  board = Board()
  task = setup(board)
  links = [board]

  def connect(port, baud):
    if links:
      return links.pop()
    raise ToolError("no port")

  monkeypatch.setattr(job_module, "open_connection", connect)
  with pytest.raises(ToolError, match="(?s)did not come back.*saved in"):
    task.run()


# --- QML ---

QML = b"""
import QtQuick.Controls
import Pixparam
ApplicationWindow { width: 560; height: 620; visible: true
  BoardSetupPanel { anchors.fill: parent }
}
"""


@pytest.fixture
def panel(monkeypatch):
  monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
  pytest.importorskip("PySide6")
  from PySide6.QtGui import QGuiApplication
  from PySide6.QtQml import QQmlApplicationEngine

  import pixparam_qt

  app = QGuiApplication.instance() or QGuiApplication([])
  engine = QQmlApplicationEngine()
  warnings = []
  engine.warnings.connect(lambda items: warnings.extend(w.toString() for w in items))
  pixparam_qt.register(engine)
  engine.loadData(QML)
  assert engine.rootObjects(), warnings
  app.processEvents()
  window = engine.rootObjects()[0]
  yield app, window, warnings
  window.deleteLater()
  app.sendPostedEvents(window)
  engine.deleteLater()
  app.processEvents()


def test_panel_loads_without_warnings(panel):
  from PySide6.QtCore import QObject

  _, window, warnings = panel
  assert warnings == []
  assert window.findChild(QObject, "startButton").property("enabled") is False


@pytest.mark.parametrize("git, state", [(GIT, "success"), ("ffffffff", "failure")])
def test_controller_runs_in_background(panel, setup, tmp_path, git, state):
  from PySide6.QtCore import QUrl

  from pixparam_qt.controller import BoardSetupController

  app = panel[0]
  task = setup(Board(git=git))
  controller, results = BoardSetupController(), []
  controller.completed.connect(lambda ok, text: results.append((ok, text)))
  controller.start("X", QUrl.fromLocalFile(str(task.firmware)))
  assert controller.state == "running" and "Backup" not in controller.stages
  deadline = time.monotonic() + 10
  while not results and time.monotonic() < deadline:
    app.processEvents()
    time.sleep(0.005)
  assert results and controller.state == state
  assert not list(tmp_path.rglob("*.param"))
  assert results[0][0] == (state == "success")


def test_controller_may_be_destroyed_while_running(panel, setup, tmp_path):
  from PySide6.QtCore import QUrl

  from pixparam_qt import controller as module

  app, board = panel[0], Board()
  task = setup(board)
  controller = module.BoardSetupController()
  controller.start("X", QUrl.fromLocalFile(str(task.firmware)))
  worker = controller._worker
  controller.deleteLater()
  app.sendPostedEvents(controller)
  del controller
  assert worker.wait(10000)
  app.processEvents()
  assert board.was_reset and board.commands[-1][0] == mavlink.MAV_CMD_PREFLIGHT_REBOOT_SHUTDOWN

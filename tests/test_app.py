import time

import pytest
from helpers import make_image, write_apj
from test_extract import add_romfs
from test_qt_plugin import SAVED, Board

pytest.importorskip("PySide6")
from PySide6.QtCore import QObject, QUrl  # noqa: E402

from pixparam import mav  # noqa: E402
from pixparam.errors import ToolError  # noqa: E402
from pixparam.params import load_file  # noqa: E402
from pixparam_qt import app as app_module  # noqa: E402
from pixparam_qt import controllers  # noqa: E402
from pixparam_qt import job as job_module  # noqa: E402

PAGES = ["start", "board", "compare", "write", "check", "firmware", "embed", "activate"]


class App:
  def __init__(self, qt, window, objects, warnings, folder):
    self.qt, self.window, self.objects = qt, window, objects
    self.warnings, self.folder = warnings, folder

  def __getattr__(self, name):
    return self.objects[name]

  def wait(self, condition):
    deadline = time.monotonic() + 10
    while not condition():
      assert time.monotonic() < deadline, "timeout"
      self.qt.processEvents()
      time.sleep(0.002)

  def url(self, name, text=None):
    path = self.folder / name
    if text is not None:
      path.write_text(text)
    return QUrl.fromLocalFile(str(path))

  def item(self, name):
    return self.window.findChild(QObject, name)

  def connect(self, monkeypatch, board):
    monkeypatch.setattr(job_module, "open_connection", lambda port, baud: board)
    self.ports.setProperty("current", "X")


@pytest.fixture
def app(monkeypatch, tmp_path):
  monkeypatch.setenv("QT_QPA_PLATFORM", "offscreen")
  from PySide6.QtGui import QGuiApplication
  from PySide6.QtQml import QQmlApplicationEngine

  defaults = {**mav.ParamLink.__init__.__kwdefaults__, "idle": 0.02, "reply_timeout": 0.02}
  monkeypatch.setattr(mav.ParamLink.__init__, "__kwdefaults__", defaults)
  monkeypatch.setattr(job_module, "list_ports", lambda: [])
  monkeypatch.setattr(controllers.board, "list_ports", lambda: [])
  monkeypatch.setattr(controllers, "BACKUP_DIR", tmp_path / "backups")

  qt = QGuiApplication.instance() or QGuiApplication([])
  owner, warnings = QObject(), []
  objects = app_module.create_controllers(owner)
  engine = QQmlApplicationEngine()
  engine.warnings.connect(lambda items: warnings.extend(w.toString() for w in items))
  assert app_module.load(engine, objects), warnings
  window = engine.rootObjects()[0]
  yield App(qt, window, objects, warnings, tmp_path)
  assert warnings == []
  window.deleteLater()
  qt.sendPostedEvents(window)
  engine.deleteLater()
  qt.sendPostedEvents(engine)


def names(controller, group=None):
  return [r.name for r in controller._model.rows if group is None or r.group == group]


def test_every_page_opens(app):
  for page in PAGES:
    app.window.setProperty("page", page)
    app.qt.processEvents()


# --- write ---


def review(app, monkeypatch, board, text):
  app.connect(monkeypatch, board)
  app.writer.start(app.url("diff.param", text), "X")
  app.wait(lambda: app.writer.state not in ("idle", "reading"))


def test_write_waits_for_review(app, monkeypatch):
  board = Board()
  review(app, monkeypatch, board, "A,1\nB,2.5\n")
  assert app.writer.state == "review" and names(app.writer) == ["A"]
  assert "PARAM_SET" not in board.sent
  assert app.item("confirmWrite").property("enabled") is False  # propellers not confirmed
  app.writer.answer(True)
  app.wait(lambda: app.writer.state == "done")
  assert board.params["A"] == 1 and board.closed
  assert load_file(app.writer.undoFile.toLocalFile()).values == {"A": 9}
  assert app.writer.summary == "1 parameter written and read back."


def test_write_declined(app, monkeypatch):
  board = Board()
  review(app, monkeypatch, board, "A,1\n")
  app.writer.answer(False)
  app.wait(lambda: not app.writer.busy)
  assert app.writer.state == "idle" and "PARAM_SET" not in board.sent


def test_nothing_to_write(app, monkeypatch):
  review(app, monkeypatch, Board(), "B,2.5\n")
  app.wait(lambda: app.writer.state == "done")
  assert "Nothing was written" in app.writer.summary


def test_armed_board_is_refused(app, monkeypatch):
  board = Board(armed=True)
  review(app, monkeypatch, board, "A,1\n")
  assert app.writer.state == "failed" and "armed" in app.writer.summary
  assert "PARAM_SET" not in board.sent


def test_write_continues_after_reboot(app, monkeypatch):
  board = Board({**SAVED, "X_TYPE": 0}, gated={("X_TYPE", True): {"X_MAX": 1}})
  review(app, monkeypatch, board, "X_TYPE,1\nX_MAX,7\n")
  app.writer.answer(True)
  app.wait(lambda: app.writer.state == "reboot")

  def fail(port, baud):
    raise ToolError("port is gone")

  monkeypatch.setattr(job_module, "open_connection", fail)
  app.writer.answer(True)
  app.wait(lambda: app.writer.state == "reboot" and app.writer.hint)
  assert "port is gone" in app.writer.hint

  board.reboot()
  app.connect(monkeypatch, board)
  app.writer.answer(True)
  app.wait(lambda: app.writer.state == "done")
  assert board.params["X_MAX"] == 7


def test_reboot_declined(app, monkeypatch):
  review(app, monkeypatch, Board(), "NOPE,1\n")
  app.writer.answer(True)
  app.wait(lambda: app.writer.state == "reboot")
  app.writer.answer(False)
  app.wait(lambda: app.writer.state == "failed")
  assert "1 parameter not applied" in app.writer.summary and names(app.writer) == ["NOPE"]


# --- compare ---


def compare(app):
  app.compare.setProperty("source", app.url("a", "A,1\nNEW,5\nRC1_MIN,1000\nFORMAT_VERSION,1\n"))
  app.compare.setProperty("target", app.url("b", "A,2\nOLD,3\nRC1_MIN,1100\nFORMAT_VERSION,2\n"))


def test_compare_groups_and_saves_selection(app):
  compare(app)
  assert app.compare.counts == {"changed": 1, "added": 1, "excluded": 2, "removed": 1}
  app.compare.save(app.url("diff.param"))
  assert load_file(app.folder / "diff.param").values == {"A": 1, "NEW": 5}
  assert not app.compare.savedFile.isEmpty()

  assert app.compare._model.rowCount() == 1  # the first tab
  app.compare._model.setSelected(0, False)
  assert app.compare.savedFile.isEmpty()  # the old file must not be offered any more
  app.compare.save(app.url("diff.param"))
  assert load_file(app.folder / "diff.param").values == {"NEW": 5}


def test_internal_parameters_stay_out_without_rules(app):
  compare(app)
  app.compare.setProperty("useRules", False)
  assert names(app.compare, "excluded") == ["FORMAT_VERSION"]
  assert set(names(app.compare, "changed")) == {"A", "RC1_MIN"}


def test_compare_error_is_shown(app):
  app.compare.setProperty("source", app.url("a", "garbage\n"))
  app.compare.setProperty("target", app.url("b", "A,1\n"))
  assert "a, line 1" in app.compare.error and not app.compare.compared


def test_search(app):
  compare(app)
  model = app.compare._model
  model.setProperty("group", "")
  model.setProperty("query", "rc1")
  assert model.rowCount() == 1
  app.compare.setProperty("useRules", False)
  assert model.property("query") == ""


# --- other pages ---


def test_guided_copy(app, monkeypatch):
  app.window.setProperty("copyStep", 1)
  for name, params in (("a.param", {"A": 1}), ("b.param", {"A": 2})):
    app.connect(monkeypatch, Board(params))
    app.board.read("X")
    app.wait(lambda: not app.board.busy)
    app.board.save(app.url(name))
  assert app.window.property("page") == "compare" and app.window.property("copyStep") == 0
  assert app.compare.source.fileName() == "a.param" and app.compare.target.fileName() == "b.param"
  assert names(app.compare, "changed") == ["A"]


def test_firmware_page(app):
  write_apj(app.folder / "f.apj", add_romfs(make_image(b"A 7\n", descriptor=False)))
  app.firmware.open(app.url("f.apj"))
  app.wait(lambda: not app.firmware.busy)
  assert app.firmware.sources == "ROMFS + PARMDEF" and app.firmware.editable
  app.firmware.save(app.url("out.param"))
  assert load_file(app.folder / "out.param").values == {"A": 7, "B": 2.5, "C": 3}


def test_bad_firmware_is_an_error(app):
  app.firmware.open(app.url("f.apj", "garbage"))
  app.wait(lambda: not app.firmware.busy)
  assert "not an .apj" in app.firmware.error


def test_embed(app):
  write_apj(app.folder / "f.apj", make_image(b"A 7\n"))
  before = (app.folder / "f.apj").read_bytes()
  firmware = app.url("f.apj")
  app.embed.inspect(firmware)
  app.wait(lambda: not app.embed.busy)
  assert app.embed.problem == ""
  params = app.url("p", "A,1\nN,2\n")
  app.embed.build(firmware, params, app.url("new.apj"), False)
  app.wait(lambda: not app.embed.busy)
  assert app.embed.error == "" and "1 replaced, 1 added" in app.embed.summary
  app.embed.build(firmware, params, firmware, False)
  app.wait(lambda: not app.embed.busy)
  assert "source firmware itself" in app.embed.error
  assert (app.folder / "f.apj").read_bytes() == before


def test_embed_without_area(app):
  write_apj(app.folder / "f.apj", make_image(area=False))
  app.embed.inspect(app.url("f.apj"))
  app.wait(lambda: not app.embed.busy)
  assert app.embed.problem == "no-area"


def test_check(app, monkeypatch):
  expected = app.url("e", "A,9\nB,1\nZ,1\n")
  app.connect(monkeypatch, Board())
  app.check.checkBoard(expected, "X")
  app.wait(lambda: not app.check.busy)
  assert app.check.summary == "2 of 3 parameters do not match." and not app.check.ok
  app.check.checkFile(expected, expected)
  app.wait(lambda: not app.check.busy)
  assert app.check.ok


def test_cancel_reading(app, monkeypatch):
  board = Board()
  board.after_list = app.board.cancel
  app.connect(monkeypatch, board)
  app.board.read("X")
  app.wait(lambda: not app.board.busy)
  assert app.board.error == "Cancelled." and board.closed


def test_window_does_not_close_while_writing(app, monkeypatch):
  review(app, monkeypatch, Board(), "A,1\n")
  assert app.window.close() is False
  app.writer.answer(False)
  app.wait(lambda: not app.writer.busy)


def test_finish_flashing_page_keeps_the_backup(app):
  assert "Backup" in app.setup.stages
  assert app.setup._backup_dir == app.folder / "backups"

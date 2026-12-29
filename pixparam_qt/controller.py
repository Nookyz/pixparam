"""QObject that runs BoardSetup in a thread and exposes its state to QML."""

from __future__ import annotations

import threading
from pathlib import Path

from PySide6.QtCore import Property, QCoreApplication, QObject, QThread, QUrl, Signal, Slot

from pixparam.errors import ToolError

from .job import BoardSetup, Cancelled, list_ports
from .job import stages as _stage_names

# A running QThread must outlive the QML item that started it.
_running: set[QThread] = set()


class _Worker(QThread):
  stage = Signal(int)
  progress = Signal(int, int)
  log = Signal(str)
  done = Signal(bool, str, list)  # ok, summary, problems

  def __init__(self, port: str, firmware: str, backup_dir: Path | None):
    super().__init__()
    self.stop = threading.Event()
    self.job = BoardSetup(
      port,
      firmware,
      backup_dir=backup_dir,
      on_stage=self.stage.emit,
      on_progress=self.progress.emit,
      on_log=self.log.emit,
      cancelled=self.stop.is_set,
    )

  def run(self) -> None:
    try:
      report = self.job.run()
    except Cancelled:
      self.done.emit(False, "Cancelled", [])
    except ToolError as exc:
      self.done.emit(False, str(exc), [])
    except Exception as exc:  # an exception must not leave the panel "running" forever
      self.done.emit(False, f"Unexpected error: {type(exc).__name__}: {exc}", [])
    else:
      problems = [{"name": n, "expected": e, "actual": a} for n, e, a in report.problems]
      matched = report.total - len(problems)
      summary = f"{matched} of {report.total} embedded parameters are active"
      self.done.emit(report.ok, summary, problems)


def start_worker(worker: QThread) -> None:
  # Finished workers are dropped here, in the GUI thread: a slot of `finished` could
  # run in the worker itself and delete the thread from within.
  for old in [w for w in _running if w.isFinished()]:
    _running.discard(old)
  _running.add(worker)
  worker.start()


def stop_all(timeout_ms: int = 10000) -> None:
  """Called when the application quits."""
  workers = list(_running)
  for worker in workers:
    worker.stop.set()
  for worker in workers:
    worker.wait(timeout_ms)


class BoardSetupController(QObject):
  changed = Signal()
  portsChanged = Signal()
  logged = Signal(str)
  completed = Signal(bool, str)

  def __init__(self, parent: QObject | None = None, backup_dir: Path | None = None):
    """Without backup_dir, as when created from QML, nothing is saved before the reset."""
    super().__init__(parent)
    self._worker: _Worker | None = None
    self._stage = -1
    self._progress = 0.0
    self._state = "idle"
    self._summary = ""
    self._backup_dir = backup_dir
    self._problems: list[dict] = []
    self._ports: list[dict] = []
    self.refreshPorts()

  # state: idle, running, success, failure
  state = Property(str, lambda self: self._state, notify=changed)
  stage = Property(int, lambda self: self._stage, notify=changed)
  stages = Property(
    list, lambda self: _stage_names(backup=self._backup_dir is not None), constant=True
  )
  progress = Property(float, lambda self: self._progress, notify=changed)
  summary = Property(str, lambda self: self._summary, notify=changed)
  problems = Property(list, lambda self: self._problems, notify=changed)
  ports = Property(list, lambda self: self._ports, notify=portsChanged)

  @Slot()
  def refreshPorts(self) -> None:
    ports = [
      {"device": p.device, "text": f"{p.device} - {p.description}"}
      for p in list_ports()
      if p.vid is not None
    ]
    if ports != self._ports:
      self._ports = ports
      self.portsChanged.emit()

  @Slot(str, QUrl)
  def start(self, port: str, firmware: QUrl) -> None:
    if self._worker is not None:
      return
    self._stage, self._progress, self._state = -1, 0.0, "running"
    self._summary, self._problems = "", []
    worker = self._worker = _Worker(port, firmware.toLocalFile(), self._backup_dir)
    worker.stage.connect(self._on_stage)
    worker.progress.connect(self._on_progress)
    worker.log.connect(self.logged)
    worker.done.connect(self._on_done)
    self.changed.emit()
    start_worker(worker)

  @Slot()
  def cancel(self) -> None:
    if self._worker is not None:
      self._worker.stop.set()

  @Slot(int)
  def _on_stage(self, index: int) -> None:
    self._stage, self._progress = index, 0.0
    self.changed.emit()

  @Slot(int, int)
  def _on_progress(self, done: int, total: int) -> None:
    if done % 20 == 0 or done == total:
      self._progress = done / total if total else 0.0
      self.changed.emit()

  @Slot(bool, str, list)
  def _on_done(self, ok: bool, summary: str, problems: list) -> None:
    self._worker = None
    self._state = "success" if ok else "failure"
    self._summary, self._problems = summary, problems
    self.changed.emit()
    self.completed.emit(ok, summary)


def connect_quit() -> None:
  app = QCoreApplication.instance()
  if app is not None:
    app.aboutToQuit.connect(stop_all)

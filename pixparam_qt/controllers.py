"""Objects behind the application pages. Slow work runs in a thread."""

from __future__ import annotations

import queue
import threading
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Property, QObject, QThread, QUrl, Signal, Slot

from pixparam import apj, romfs
from pixparam.applier import risk
from pixparam.builder import build
from pixparam.diffing import VerifyResult, compare_expected, compute_diff
from pixparam.errors import ToolError
from pixparam.exclude import Excluder, load_rules
from pixparam.mav import ParamLink
from pixparam.params import FORBIDDEN, ParamFile, format_value, load_file, write_file

from . import job as board
from .controller import start_worker
from .models import ParameterModel, Row
from .writer import ParameterWriter, WriteReport

BACKUP_DIR = Path.home() / "pixparam-backups"


def _count(number: int, noun: str) -> str:
  return f"{number} {noun}" if number == 1 else f"{number} {noun}s"


class Job(QThread):
  """Runs a function in a thread; the function gets the job to talk to the user."""

  logged = Signal(str)
  progressed = Signal(int, int)
  asked = Signal(str, object)
  succeeded = Signal(object)
  failed = Signal(str)

  def __init__(self, function: Callable[[Job], object]):
    super().__init__()
    self.function = function
    self.stop = threading.Event()
    self.answers: queue.SimpleQueue[bool] = queue.SimpleQueue()

  def check_cancel(self) -> None:
    if self.stop.is_set():
      raise board.Cancelled

  def progress(self, done: int, total: int) -> None:
    self.check_cancel()
    if done % 20 == 0 or done == total:
      self.progressed.emit(done, total)

  def ask(self, question: str, data: object) -> bool:
    self.asked.emit(question, data)
    while True:
      self.check_cancel()
      try:
        return self.answers.get(timeout=0.1)
      except queue.Empty:
        continue

  def run(self) -> None:
    try:
      result = self.function(self)
    except board.Cancelled:
      self.failed.emit("Cancelled.")
    except ToolError as exc:
      self.failed.emit(str(exc))
    except Exception as exc:  # the page must not stay busy forever
      self.failed.emit(f"Unexpected error: {type(exc).__name__}: {exc}")
    else:
      self.succeeded.emit(result)


class PageController(QObject):
  """Subclasses declare their own signal `updated` for their properties: in PySide 6.12
  the QML engine crashes when they use an inherited notify signal.
  """

  changed = Signal()

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._job: Job | None = None
    self._error = ""
    self._progress = 0.0
    self._then: Callable[[object], None] = lambda result: None
    self._model = ParameterModel(self)
    self.changed.connect(self.updated)

  busy = Property(bool, lambda self: self._job is not None, notify=changed)
  error = Property(str, lambda self: self._error, notify=changed)
  progress = Property(float, lambda self: self._progress, notify=changed)
  parameters = Property(QObject, lambda self: self._model, constant=True)

  def _start(self, function: Callable[[Job], object], then: Callable[[object], None]) -> bool:
    if self._job is not None:
      return False
    self._error, self._progress, self._then = "", 0.0, then
    self._job = Job(function)
    self._job.progressed.connect(self._on_progress)
    self._job.logged.connect(self._on_log)
    self._job.asked.connect(self._on_asked)
    self._job.succeeded.connect(self._on_success)
    self._job.failed.connect(self._on_failure)
    start_worker(self._job)
    self.changed.emit()
    return True

  @Slot()
  def cancel(self) -> None:
    if self._job is not None:
      self._job.stop.set()

  @Slot(int, int)
  def _on_progress(self, done: int, total: int) -> None:
    self._progress = done / total if total else 0.0
    self.changed.emit()

  @Slot(str)
  def _on_log(self, text: str) -> None:
    pass

  @Slot(str, object)
  def _on_asked(self, question: str, data: object) -> None:
    pass

  @Slot(object)
  def _on_success(self, result: object) -> None:
    self._job = None
    try:
      self._then(result)
    except ToolError as exc:
      self._error = str(exc)
    self.changed.emit()

  @Slot(str)
  def _on_failure(self, text: str) -> None:
    self._job, self._error = None, text
    self.changed.emit()

  def _save(self, url: QUrl, values: dict[str, float], comments: list[str]) -> bool:
    """The save dialog has already asked about overwriting."""
    self._error = ""
    try:
      write_file(url.toLocalFile(), values, comments, force=True)
    except ToolError as exc:
      self._error = str(exc)
    self.changed.emit()
    return not self._error


class Ports(QObject):
  changed = Signal()

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._items: list[dict] = []
    self._current = ""

  def _set_current(self, value: str) -> None:
    if value != self._current:
      self._current = value
      self.changed.emit()

  items = Property(list, lambda self: self._items, notify=changed)
  current = Property(str, lambda self: self._current, _set_current, notify=changed)

  @Slot()
  def refresh(self) -> None:
    items = [
      {"device": p.device, "text": p.description or p.device}
      for p in board.list_ports()
      if p.vid is not None
    ]
    if items == self._items:
      return
    gone = {i["device"] for i in self._items} - {i["device"] for i in items}
    self._items = items
    if self._current in gone:
      self._current = ""
    if not self._current and len(items) == 1:
      self._current = items[0]["device"]
    self.changed.emit()


class FirmwareController(PageController):
  updated = Signal()

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._file = QUrl()
    self._facts: list[dict] = []
    self._values: dict[str, float] = {}
    self._sources = ""
    self._editable = False
    self._saved = QUrl()

  file = Property(QUrl, lambda self: self._file, notify=updated)
  facts = Property(list, lambda self: self._facts, notify=updated)
  sources = Property(str, lambda self: self._sources, notify=updated)
  editable = Property(bool, lambda self: self._editable, notify=updated)
  savedFile = Property(QUrl, lambda self: self._saved, notify=updated)

  @Slot(QUrl)
  def open(self, url: QUrl) -> None:
    path = Path(url.toLocalFile())

    def load(_job: Job):
      fw = apj.load_firmware(path)
      parts = []
      text = romfs.read_defaults(fw)
      if text is not None:
        parts.append(("ROMFS", apj.parse_embedded(text)))
      area = apj.read_embedded(apj.load_apj_tool(), fw.path)
      if area is not None:
        parts.append(("PARMDEF", apj.parse_embedded(area.text)))
      return fw, parts, area

    if self._start(load, self._loaded):
      self._file, self._saved = url, QUrl()
      self._facts, self._values, self._sources, self._editable = [], {}, "", False
      self._model.set_rows([])
      self.changed.emit()

  def _loaded(self, result) -> None:
    fw, parts, area = result
    read_only: set[str] = set()
    for _, params in parts:
      self._values.update(params.values)
      read_only = (read_only - params.values.keys()) | params.read_only
    self._sources = " + ".join(name for name, params in parts if params.values)
    self._editable = area is not None and not fw.signed
    crc = "not used" if fw.descriptor is None else "OK" if fw.descriptor.crc_ok else "mismatch"
    self._facts = [
      {"label": "Version", "value": ", ".join(fw.versions) or "unknown"},
      {"label": "Board", "value": str(fw.meta.get("summary") or f"ID {fw.meta['board_id']}")},
      {"label": "Commit", "value": str(fw.meta.get("git_identity") or "unknown")},
      {"label": "Size", "value": f"{len(fw.image) / 1024:.0f} KB"},
      {"label": "Signature", "value": "signed" if fw.signed else "none"},
      {"label": "CRC", "value": crc},
    ]
    self._model.set_rows(
      [
        Row(name, after=format_value(value), note="read-only" if name in read_only else "")
        for name, value in sorted(self._values.items())
      ]
    )

  @Slot(QUrl)
  def save(self, url: QUrl) -> None:
    source = f"Embedded defaults from {self._file.fileName()}, source: {self._sources}"
    if self._save(url, self._values, [source]):
      self._saved = url
      self.changed.emit()


class BoardController(PageController):
  updated = Signal()
  savedTo = Signal(QUrl)

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._values: dict[str, float] = {}
    self._title = ""
    self._saved = QUrl()

  title = Property(str, lambda self: self._title, notify=updated)
  savedFile = Property(QUrl, lambda self: self._saved, notify=updated)

  @Slot(str)
  def read(self, port: str) -> None:
    def load(job: Job):
      link = board.open_link(ParamLink, port, 15.0, progress=job.progress)
      try:
        return link.fetch_all(), f"{link.vehicle_name}, system ID {link.sysid}"
      finally:
        link.close()

    if self._start(load, self._loaded):
      self._values, self._title, self._saved = {}, "", QUrl()
      self._model.set_rows([])
      self.changed.emit()

  def _loaded(self, result) -> None:
    self._values, vehicle = result
    self._title = vehicle.removeprefix("MAV_TYPE_").capitalize()
    self._model.set_rows([Row(n, after=format_value(v)) for n, v in sorted(self._values.items())])

  @Slot(QUrl)
  def save(self, url: QUrl) -> None:
    now = datetime.now().astimezone().isoformat(timespec="seconds")
    if self._save(url, self._values, [f"Taken {now}, {self._title}"]):
      self._saved = url
      self.changed.emit()
      self.savedTo.emit(url)


class CompareController(PageController):
  """What to change on the target board to make it like the source board."""

  updated = Signal()

  GROUPS = ("changed", "added", "excluded", "removed")

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._source, self._target = QUrl(), QUrl()
    self._use_rules = True
    self._new: dict[str, float] = {}
    self._saved = QUrl()
    self._model.changed.connect(self.changed)
    self._model.selectionChanged.connect(self._forget_saved)

  def _forget_saved(self) -> None:
    """The saved file no longer matches the selection on the screen."""
    self._saved = QUrl()

  def _set(self, attribute: str, value) -> None:
    if getattr(self, attribute) != value:
      setattr(self, attribute, value)
      self._compare()

  source = Property(
    QUrl,
    lambda self: self._source,
    lambda self, value: self._set("_source", value),
    notify=updated,
  )
  target = Property(
    QUrl,
    lambda self: self._target,
    lambda self, value: self._set("_target", value),
    notify=updated,
  )
  useRules = Property(
    bool,
    lambda self: self._use_rules,
    lambda self, value: self._set("_use_rules", value),
    notify=updated,
  )
  savedFile = Property(QUrl, lambda self: self._saved, notify=updated)

  def _get_counts(self) -> dict[str, int]:
    counts = dict.fromkeys(self.GROUPS, 0)
    for row in self._model.rows:
      counts[row.group] += 1
    return counts

  def _chosen(self) -> dict[str, float]:
    return {
      row.name: self._new[row.name]
      for row in self._model.rows
      if row.selected and row.group in ("changed", "added")
    }

  counts = Property(dict, _get_counts, notify=updated)
  selected = Property(int, lambda self: len(self._chosen()), notify=updated)
  compared = Property(bool, lambda self: bool(self._new), notify=updated)

  def _compare(self) -> None:
    """Files are small, so this does not need a thread."""
    self._error, self._new, self._saved = "", {}, QUrl()
    rows: list[Row] = []
    if not self._source.isEmpty() and not self._target.isEmpty():
      try:
        rows = self._rows()
      except ToolError as exc:
        self._error, self._new = str(exc), {}
    self._model.set_rows(rows)
    self.changed.emit()

  def _rows(self) -> list[Row]:
    old = load_file(self._target.toLocalFile()).values
    self._new = load_file(self._source.toLocalFile()).values
    result = compute_diff(old, self._new, load_rules() if self._use_rules else Excluder([]))
    excluded = {n: (a, b, why) for n, (a, b, why) in result.excluded.items()}
    changed = dict(result.changed)
    added = {n: (None, v) for n, v in result.only_configured.items()}
    for group in (changed, added):
      for name in FORBIDDEN & group.keys():
        excluded[name] = (*group.pop(name), "internal, never transferred")

    def text(value: float | None) -> str:
      return "" if value is None else format_value(value)

    def row(name: str, a: float | None, b: float | None, group: str, note: str = "") -> Row:
      why = risk(name) if group in ("changed", "added") else None
      return Row(name, text(a), text(b), note or why or "", group, warning=bool(why))

    rows = [row(n, a, b, "changed") for n, (a, b) in changed.items()]
    rows += [row(n, a, b, "added") for n, (a, b) in added.items()]
    rows += [row(n, a, b, "excluded", why) for n, (a, b, why) in sorted(excluded.items())]
    rows += [row(n, v, None, "removed") for n, v in result.only_base.items()]
    return rows

  @Slot(QUrl)
  def save(self, url: QUrl) -> None:
    values = self._chosen()
    comment = f"Difference {self._target.fileName()} -> {self._source.fileName()}"
    if values and self._save(url, values, [comment]):
      self._saved = url
      self.changed.emit()


class WriteController(PageController):
  """state: idle, reading, review, writing, reboot, done, failed"""

  updated = Signal()

  logged = Signal(str)

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._state = "idle"
    self._summary = ""
    self._hint = ""
    self._undo = QUrl()

  state = Property(str, lambda self: self._state, notify=updated)
  summary = Property(str, lambda self: self._summary, notify=updated)
  hint = Property(str, lambda self: self._hint, notify=updated)
  undoFile = Property(QUrl, lambda self: self._undo, notify=updated)
  backupFolder = Property(QUrl, lambda self: QUrl.fromLocalFile(str(BACKUP_DIR)), constant=True)

  @Slot(QUrl, str)
  def start(self, file: QUrl, port: str) -> None:
    path = file.toLocalFile()

    def write(job: Job) -> WriteReport:
      return ParameterWriter(
        port,
        path,
        BACKUP_DIR,
        ask=job.ask,
        on_log=job.logged.emit,
        on_progress=job.progress,
        check_cancel=job.check_cancel,
      ).run()

    if self._start(write, self._finished):
      self._state, self._summary, self._hint, self._undo = "reading", "", "", QUrl()
      self._model.set_rows([])
      self.changed.emit()

  @Slot(bool)
  def answer(self, value: bool) -> None:
    if self._job is not None and self._state in ("review", "reboot"):
      if value:
        self._state = "writing"
      self._hint, self._progress = "", 0.0
      self._job.answers.put(value)
      self.changed.emit()

  @Slot()
  def reset(self) -> None:
    if self._job is None:
      self._state, self._error = "idle", ""
      self._model.set_rows([])
      self.changed.emit()

  def _on_log(self, text: str) -> None:
    self.logged.emit(text)

  def _on_asked(self, question: str, data: object) -> None:
    self._state = question
    if question == "review":
      self._model.set_rows(self._plan(data))
    else:
      self._hint = data
    self.changed.emit()

  @staticmethod
  def _plan(plan: VerifyResult) -> list[Row]:
    rules = load_rules()

    def row(name: str, before: str, want: float) -> Row:
      reason = rules.reason(name)
      note = risk(name) or (f"board-specific: {reason}" if reason else "")
      return Row(name, before, format_value(want), note, warning=bool(note))

    rows = [row(n, format_value(got), want) for n, (want, got) in plan.mismatched.items()]
    rows += [row(n, "not on the board yet", want) for n, want in plan.missing.items()]
    return sorted(rows, key=lambda r: (not r.warning, r.name))

  def _finished(self, report: WriteReport) -> None:
    if report.outcome == "declined":
      self._state = "idle"
      self._model.set_rows([])
      return
    self._undo = QUrl.fromLocalFile(str(report.undo)) if report.undo else QUrl()
    self._model.set_rows(_problem_rows(report.result))
    self._state = "failed" if report.outcome == "incomplete" else "done"
    if report.outcome == "unchanged":
      self._summary = "The board already has all these values. Nothing was written."
    elif report.outcome == "done":
      self._summary = f"{_count(report.written, 'parameter')} written and read back."
    else:
      bad = _count(self._model.total, "parameter")
      self._summary = f"{bad} not applied: {report.reason or 'the values differ'}."

  def _on_failure(self, text: str) -> None:
    self._state, self._summary = "failed", text
    self._model.set_rows([])
    super()._on_failure(text)


def _problem_rows(result: VerifyResult) -> list[Row]:
  rows = [
    Row(n, format_value(want), format_value(got), group="mismatched")
    for n, (want, got) in result.mismatched.items()
  ]
  rows += [
    Row(n, format_value(want), "missing", group="missing") for n, want in result.missing.items()
  ]
  return rows


class CheckController(PageController):
  updated = Signal()

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._summary = ""
    self._ok = False

  summary = Property(str, lambda self: self._summary, notify=updated)
  ok = Property(bool, lambda self: self._ok, notify=updated)

  @Slot(QUrl, QUrl)
  def checkFile(self, expected: QUrl, actual: QUrl) -> None:
    self._check(expected, lambda job: load_file(actual.toLocalFile()).values)

  @Slot(QUrl, str)
  def checkBoard(self, expected: QUrl, port: str) -> None:
    def read(job: Job) -> dict[str, float]:
      link = board.open_link(ParamLink, port, 15.0, progress=job.progress)
      try:
        return link.fetch_all()
      finally:
        link.close()

    self._check(expected, read)

  def _check(self, expected: QUrl, read_actual: Callable[[Job], dict[str, float]]) -> None:
    def run(job: Job):
      wanted: ParamFile = load_file(expected.toLocalFile())
      return len(wanted.values), compare_expected(wanted.values, read_actual(job))

    if self._start(run, self._checked):
      self._summary = ""
      self._model.set_rows([])
      self.changed.emit()

  @Slot()
  def clear(self) -> None:
    if self._job is None:
      self._summary, self._error = "", ""
      self._model.set_rows([])
      self.changed.emit()

  def _checked(self, result) -> None:
    total, comparison = result
    rows = _problem_rows(comparison)
    self._ok = not rows
    self._model.set_rows(rows)
    if self._ok:
      self._summary = f"All {_count(total, 'parameter')} match."
    else:
      self._summary = f"{len(rows)} of {_count(total, 'parameter')} do not match."


class EmbedController(PageController):
  updated = Signal()

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._summary = ""
    self._problem = ""
    self._output = QUrl()

  summary = Property(str, lambda self: self._summary, notify=updated)
  # "", no-area, crc
  problem = Property(str, lambda self: self._problem, notify=updated)
  output = Property(QUrl, lambda self: self._output, notify=updated)

  @Slot(QUrl)
  def inspect(self, firmware: QUrl) -> None:
    """Find out at once, before the other fields are filled in, if building is possible."""
    path = Path(firmware.toLocalFile())

    def look(_job: Job) -> str:
      fw = apj.load_firmware(path)
      apj.require_unsigned(fw)
      if apj.read_embedded(apj.load_apj_tool(), path) is None:
        return "no-area"
      return "crc" if fw.descriptor and not fw.descriptor.crc_ok else ""

    if self._start(look, self._inspected):
      self._summary, self._problem, self._output = "", "", QUrl()
      self._model.set_rows([])
      self.changed.emit()

  def _inspected(self, problem: str) -> None:
    self._problem = problem

  @Slot(QUrl, QUrl, QUrl, bool)
  def build(self, firmware: QUrl, file: QUrl, output: QUrl, allow_bad_crc: bool) -> None:
    target = Path(output.toLocalFile())

    def run(_job: Job):
      return build(
        Path(firmware.toLocalFile()),
        load_file(file.toLocalFile()).values,
        target,
        apj.load_apj_tool(),
        target.parent,
        force=True,
        allow_bad_crc=allow_bad_crc,
      )

    def done(result) -> None:
      self._output = output
      rows = [Row(n, format_value(a), format_value(b)) for n, (a, b) in result.replaced.items()]
      rows += [Row(n, "", format_value(v)) for n, v in result.added.items()]
      self._model.set_rows(rows)
      self._summary = (
        f"{len(result.replaced)} replaced, {len(result.added)} added. "
        f"{result.used} of {result.max_len} bytes used."
      )

    if self._start(run, done):
      self._summary, self._output = "", QUrl()
      self._model.set_rows([])
      self.changed.emit()

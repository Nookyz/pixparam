"""Table of parameters for QML, with search, groups and selection."""

from __future__ import annotations

from dataclasses import dataclass

from PySide6.QtCore import (
  Property,
  QAbstractListModel,
  QByteArray,
  QModelIndex,
  QObject,
  Qt,
  Signal,
  Slot,
)


@dataclass
class Row:
  name: str
  before: str = ""
  after: str = ""
  note: str = ""
  group: str = ""
  warning: bool = False
  selected: bool = True


class ParameterModel(QAbstractListModel):
  ROLES = ("name", "before", "after", "note", "group", "warning", "selected")
  changed = Signal()
  selectionChanged = Signal()

  def __init__(self, parent: QObject | None = None):
    super().__init__(parent)
    self._rows: list[Row] = []
    self._visible: list[Row] = []
    self._query = ""
    self._group = ""

  # --- Qt model ---

  def roleNames(self) -> dict[int, QByteArray]:
    first = Qt.ItemDataRole.UserRole + 1
    # "name" and similar words may clash with item properties, hence the prefix.
    return {first + i: QByteArray(f"p_{role}".encode()) for i, role in enumerate(self.ROLES)}

  def rowCount(self, parent: QModelIndex | None = None) -> int:
    return 0 if parent is not None and parent.isValid() else len(self._visible)

  def data(self, index: QModelIndex, role: int = Qt.ItemDataRole.DisplayRole):
    i = role - Qt.ItemDataRole.UserRole - 1
    if not index.isValid() or not 0 <= i < len(self.ROLES):
      return None
    return getattr(self._visible[index.row()], self.ROLES[i])

  # --- content ---

  @property
  def rows(self) -> list[Row]:
    return self._rows

  def set_rows(self, rows: list[Row]) -> None:
    self._rows = rows
    self._query = ""  # a forgotten search must not hide new rows
    self._refresh()

  def _refresh(self) -> None:
    query = self._query.strip().upper()
    self.beginResetModel()
    self._visible = [
      row
      for row in self._rows
      if (not self._group or row.group == self._group)
      and (query in row.name or query in row.note.upper())
    ]
    self.endResetModel()
    self.changed.emit()

  def _set_query(self, value: str) -> None:
    if value != self._query:
      self._query = value
      self._refresh()

  def _set_group(self, value: str) -> None:
    if value != self._group:
      self._group = value
      self._refresh()

  query = Property(str, lambda self: self._query, _set_query, notify=changed)
  group = Property(str, lambda self: self._group, _set_group, notify=changed)
  count = Property(int, lambda self: len(self._visible), notify=changed)
  total = Property(int, lambda self: len(self._rows), notify=changed)

  allSelected = Property(
    bool, lambda self: all(row.selected for row in self._visible), notify=changed
  )

  @Slot(int, bool)
  def setSelected(self, index: int, value: bool) -> None:
    self._visible[index].selected = value
    self._emit_selection(index, index)

  @Slot(bool)
  def selectVisible(self, value: bool) -> None:
    for row in self._visible:
      row.selected = value
    if self._visible:
      self._emit_selection(0, len(self._visible) - 1)

  def _emit_selection(self, first: int, last: int) -> None:
    role = Qt.ItemDataRole.UserRole + 1 + self.ROLES.index("selected")
    self.dataChanged.emit(self.index(first), self.index(last), [role])
    self.selectionChanged.emit()
    self.changed.emit()

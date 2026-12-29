"""The pixparam desktop application."""

from __future__ import annotations

import sys
from pathlib import Path

from PySide6.QtCore import QObject
from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

from . import controllers
from .controller import BoardSetupController, stop_all


def create_controllers(parent: QObject) -> dict[str, QObject]:
  """Owned by Python, so that they outlive the QML items bound to them."""
  return {
    "ports": controllers.Ports(parent),
    "board": controllers.BoardController(parent),
    "compare": controllers.CompareController(parent),
    "writer": controllers.WriteController(parent),
    "check": controllers.CheckController(parent),
    "firmware": controllers.FirmwareController(parent),
    "embed": controllers.EmbedController(parent),
    "setup": BoardSetupController(parent, controllers.BACKUP_DIR),
  }


def load(engine: QQmlApplicationEngine, objects: dict[str, QObject]) -> bool:
  engine.addImportPath(str(Path(__file__).resolve().parent))
  engine.setInitialProperties(objects)
  engine.loadFromModule("PixparamApp", "Main")
  return bool(engine.rootObjects())


def main() -> int:
  app = QGuiApplication(sys.argv)
  app.setApplicationName("pixparam")
  app.aboutToQuit.connect(stop_all)
  objects = create_controllers(app)
  engine = QQmlApplicationEngine()
  code = app.exec() if load(engine, objects) else 1
  del engine  # before the controllers
  return code

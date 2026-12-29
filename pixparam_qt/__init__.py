"""PySide6 / QML extension: apply the parameters embedded in a flashed firmware.

import pixparam_qt
pixparam_qt.register(engine)   # before loading QML that says "import Pixparam"
"""

from pathlib import Path

_registered = False


def register(engine) -> None:
  """Make the QML module Pixparam available in a QQmlEngine."""
  global _registered
  from PySide6.QtQml import qmlRegisterType

  from .controller import BoardSetupController, connect_quit

  if not _registered:
    qmlRegisterType(BoardSetupController, "Pixparam.Backend", 1, 0, "BoardSetup")
    connect_quit()
    _registered = True
  engine.addImportPath(str(Path(__file__).resolve().parent))

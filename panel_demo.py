"""Shows BoardSetupPanel in a window of its own: python panel_demo.py"""

import sys

from PySide6.QtGui import QGuiApplication
from PySide6.QtQml import QQmlApplicationEngine

import pixparam_qt

QML = b"""
import QtQuick.Controls
import Pixparam

ApplicationWindow {
  width: 560
  height: 620
  visible: true
  title: "BoardSetupPanel"

  BoardSetupPanel {
    anchors.fill: parent
    onCompleted: (ok, summary) => console.log(ok, summary)
  }
}
"""


def main() -> int:
  app = QGuiApplication(sys.argv)
  engine = QQmlApplicationEngine()
  pixparam_qt.register(engine)  # before loading QML
  engine.loadData(QML)
  return app.exec() if engine.rootObjects() else 1


if __name__ == "__main__":
  sys.exit(main())

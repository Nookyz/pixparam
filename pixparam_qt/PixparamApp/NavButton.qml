import QtQuick
import QtQuick.Layouts
import QtQuick.Controls.Basic

AbstractButton {
  id: control

  property bool current: false

  Layout.fillWidth: true
  implicitHeight: 36
  leftPadding: 12

  contentItem: Text {
    text: control.text
    font.pixelSize: 14
    font.weight: control.current ? Font.DemiBold : Font.Normal
    color: control.current ? Theme.accent : Theme.text
    verticalAlignment: Text.AlignVCenter
    elide: Text.ElideRight
  }

  background: Rectangle {
    radius: Theme.radius
    color: control.current ? Theme.selected : control.hovered ? Theme.hover : "transparent"
    border.width: control.visualFocus ? 2 : 0
    border.color: Theme.accent
  }

  HoverHandler {
    cursorShape: Qt.PointingHandCursor
  }
}
